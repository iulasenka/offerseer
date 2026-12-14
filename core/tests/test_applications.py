from datetime import date, timedelta

import pytest

from offerseer_core import applications as apps
from offerseer_core import db
from offerseer_core.schemas import ApplicationCreate, ApplicationFields, GhostingSettings

TODAY = date.today()


def days_ago(n):
    return TODAY - timedelta(days=n)


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.sqlite3")
    db.migrate(c)
    return c


def new(conn, **kw):
    data = {"company": "Acme", "role_title": "Product Analyst", "channel": "job_board", **kw}
    return apps.create_application(conn, ApplicationCreate(**data))


def row(conn, app_id):
    return apps.get_application(conn, app_id)


def test_create_defaults(conn):
    a = row(conn, new(conn))
    assert a["current_stage"] == "Applied" and a["furthest_stage"] == "Applied"
    assert a["applied_on"] == TODAY.isoformat()
    assert [t["to_stage"] for t in a["timeline"]] == ["Applied"]
    assert a["timeline"][0]["source"] == "you"


def test_company_names_are_deduplicated(conn):
    new(conn, company="Acme  Inc")
    new(conn, company="acme inc")
    assert apps.suggestions(conn)["companies"] == ["Acme Inc"]  # spaces tidied, one company


def test_saved_has_no_applied_date_until_you_apply(conn):
    a = new(conn, stage="Saved", stage_on=days_ago(5))
    assert row(conn, a)["applied_on"] is None
    apps.move(conn, a, "Applied", occurred_on=days_ago(2))
    assert row(conn, a)["applied_on"] == days_ago(2).isoformat()


def test_move_forward_and_refuse_backward(conn):
    a = new(conn)
    apps.move(conn, a, "Screening")
    assert row(conn, a)["current_stage"] == "Screening"
    with pytest.raises(apps.InvalidMove):
        apps.move(conn, a, "Applied")


def test_move_date_rules(conn):
    a = new(conn, applied_on=days_ago(10))
    with pytest.raises(apps.InvalidMove, match="before the previous"):
        apps.move(conn, a, "Acknowledged", occurred_on=days_ago(11))
    with pytest.raises(apps.InvalidMove, match="future"):
        apps.move(conn, a, "Acknowledged", occurred_on=TODAY + timedelta(days=1))


def test_correction_replaces_latest_move(conn):
    a = new(conn)
    apps.move(conn, a, "Interviewing")  # oops, meant Screening
    apps.move(conn, a, "Screening", correction=True)
    r = row(conn, a)
    assert r["current_stage"] == "Screening"
    assert r["furthest_stage"] == "Screening"  # the mistaken Interviewing no longer counts
    assert [t["to_stage"] for t in r["timeline"]] == ["Screening", "Applied"]
    assert r["timeline"][0]["is_correction"] is True


def test_correction_can_go_backwards_anywhere(conn):
    a = new(conn, stage="Rejected")
    apps.move(conn, a, "Saved", correction=True)
    assert row(conn, a)["current_stage"] == "Saved"


def test_withdraw_from_offer_remembers_offer(conn):
    a = new(conn, stage="Offer")
    apps.move(conn, a, "Withdrawn", note="Took another offer")
    r = row(conn, a)
    assert (r["current_stage"], r["closed_from_stage"]) == ("Withdrawn", "Offer")
    assert r["timeline"][0]["note"] == "Took another offer"


def test_reopen_and_history_kept(conn):
    a = new(conn)
    apps.move(conn, a, "Screening")
    apps.move(conn, a, "Rejected")
    apps.move(conn, a, "Interviewing")  # employer came back
    r = row(conn, a)
    assert r["current_stage"] == "Interviewing" and r["closed_from_stage"] is None
    assert [t["to_stage"] for t in r["timeline"]] == ["Interviewing", "Rejected", "Screening", "Applied"]


def test_on_hold_resumes_at_same_stage(conn):
    a = new(conn, stage="Interviewing")
    apps.move(conn, a, "On hold")
    assert {m["to"] for m in row(conn, a)["allowed_moves"]} == {"Interviewing", "Final round", "Offer", "Withdrawn"}
    apps.move(conn, a, "Interviewing")
    assert row(conn, a)["current_stage"] == "Interviewing"


def test_create_directly_in_closed_stage_can_reopen(conn):
    a = new(conn, stage="Rejected")
    r = row(conn, a)
    assert r["closed_from_stage"] == "Applied"
    assert {m["to"] for m in r["allowed_moves"]} == {
        "Approached", "Applied", "Acknowledged", "Screening", "Interviewing", "Final round", "Offer",
    }  # fmt: skip


def test_agency_recruiter_without_employer(conn):
    a = new(conn, company=None, channel="recruiter", recruiter_type="agency", client_disclosed=False,
            recruiter_name="Sam Lee", recruiter_organisation="Northbridge Talent", stage="Approached")  # fmt: skip
    r = row(conn, a)
    assert r["company"] == "Undisclosed (via Northbridge Talent)"
    assert r["via"] == "Sam Lee (agency recruiter, Northbridge Talent)"
    # Later the employer is named: same application, now with the company.
    f = ApplicationFields(**{**r["fields"], "company": "Halden Labs", "client_disclosed": True})
    apps.update_application(conn, a, f)
    assert row(conn, a)["company"] == "Halden Labs"


def test_one_recruiter_many_roles(conn):
    for role in ("Data Analyst", "BI Analyst"):
        new(conn, role_title=role, channel="recruiter", recruiter_type="in_house", recruiter_name="Ana Ruiz",
            recruiter_organisation="Acme")  # fmt: skip
    assert len(apps.suggestions(conn)["recruiters"]) == 1


def test_validation():
    with pytest.raises(ValueError, match="company is required"):
        ApplicationCreate(role_title="X", channel="job_board")
    with pytest.raises(ValueError, match="http"):
        ApplicationCreate(company="A", role_title="X", channel="job_board", job_url="javascript:alert(1)")
    with pytest.raises(ValueError, match="salary"):
        ApplicationCreate(company="A", role_title="X", channel="job_board", salary_min=10, salary_max=5)
    with pytest.raises(ValueError, match="future"):
        ApplicationCreate(company="A", role_title="X", channel="job_board", applied_on=TODAY + timedelta(days=1))
    with pytest.raises(ValueError, match="unknown stage"):
        ApplicationCreate(company="A", role_title="X", channel="job_board", stage="Declined")


# ------------------------------------------------------------------ ghosting


def test_backdated_application_is_ghosted_after_30_days(conn):
    a = new(conn, applied_on=days_ago(40))
    assert apps.run_ghost_timer(conn) == 1
    r = row(conn, a)
    assert (r["current_stage"], r["closed_from_stage"]) == ("Ghosted", "Applied")
    ghost = r["timeline"][0]
    assert ghost["source"] == "timer" and ghost["occurred_at"].startswith(days_ago(10).isoformat())
    assert apps.run_ghost_timer(conn) == 0  # only once


def test_recent_application_not_ghosted(conn):
    new(conn, applied_on=days_ago(29))
    assert apps.run_ghost_timer(conn) == 0


def test_interview_stages_use_14_days(conn):
    a = new(conn, stage="Interviewing", applied_on=days_ago(20), stage_on=days_ago(14))
    b = new(conn, stage="Interviewing", applied_on=days_ago(20), stage_on=days_ago(13))
    apps.run_ghost_timer(conn)
    assert row(conn, a)["current_stage"] == "Ghosted"
    assert row(conn, b)["current_stage"] == "Interviewing"


def test_offer_saved_and_closed_are_never_ghosted(conn):
    for stage in ("Offer", "Saved", "Rejected", "On hold"):
        new(conn, stage=stage, applied_on=days_ago(100), stage_on=days_ago(100))
    assert apps.run_ghost_timer(conn) == 0


def test_notes_do_not_reset_the_timer(conn):
    a = new(conn, applied_on=days_ago(40))
    apps.add_note(conn, a, "Sent a follow-up")
    apps.run_ghost_timer(conn)
    assert row(conn, a)["current_stage"] == "Ghosted"


def test_reply_revives_ghosted(conn):
    a = new(conn, applied_on=days_ago(40))
    apps.run_ghost_timer(conn)
    apps.move(conn, a, "Screening")
    assert row(conn, a)["current_stage"] == "Screening"
    assert apps.run_ghost_timer(conn) == 0  # the move is fresh evidence


def test_ghosting_settings(conn):
    assert apps.get_ghosting(conn) == GhostingSettings(after_apply_days=30, after_interview_days=14)
    apps.set_ghosting(conn, GhostingSettings(after_apply_days=10, after_interview_days=7))
    new(conn, applied_on=days_ago(11))
    assert apps.run_ghost_timer(conn) == 1


# ------------------------------------------------------------------ notes, delete, export


def test_notes_and_delete(conn):
    a = new(conn)
    apps.add_note(conn, a, "Talked to Dana")
    r = row(conn, a)
    note = next(t for t in r["timeline"] if t["kind"] == "note")
    apps.delete_note(conn, a, note["id"])
    assert all(t["kind"] == "stage" for t in row(conn, a)["timeline"])
    apps.delete_application(conn, a)
    with pytest.raises(apps.NotFound):
        row(conn, a)
    assert conn.execute("SELECT COUNT(*) FROM stage_event").fetchone()[0] == 0  # cascade


def test_export_csv_neutralises_formulas(conn):
    new(conn, company='=HYPERLINK("http://evil")', role_title="Analyst")
    text = apps.export_csv(conn)
    assert text.splitlines()[0].startswith("id,company,role_title")
    assert "'=HYPERLINK" in text
