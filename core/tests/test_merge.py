from datetime import date, timedelta

import pytest

from offerseer_core import applications as apps
from offerseer_core.schemas import ApplicationCreate
from tests.test_triage import World

TODAY = date.today()


def make(conn, company, role, stage="Applied", days=30, **extra):
    data = ApplicationCreate(company=company, role_title=role, channel=extra.pop("channel", "company_site"),
                             stage=stage, stage_on=TODAY - timedelta(days=days), **extra)  # fmt: skip
    return apps.create_application(conn, data)


@pytest.fixture
def w(paths):
    world = World(paths)
    yield world
    world.triage.close()


def test_suggests_same_company_with_other_spelling_or_unknown_role(w):
    a = make(w.conn, "Quarry Health", "Analytics Lead", days=40)
    b = make(w.conn, "Quarryhealth", "Unknown role", stage="Acknowledged", days=35)
    c = make(w.conn, "Quarry Health", "Data Engineer", days=20)  # same company, different job: not a duplicate
    make(w.conn, "Brightloom", "Analyst")
    groups = apps.find_duplicates(w.conn)
    # The unknown-role entry could be either Quarry Health job: suggested with each, never all three together.
    assert sorted(sorted(g["ids"]) for g in groups) == sorted([sorted([a, b]), sorted([b, c])])
    g = next(g for g in groups if a in g["ids"])
    assert g["keep"] == a  # entered by you, more history
    assert g["reasons"] == ["same company, one role unknown"]
    apps.merge_applications(w.conn, a, [b])
    assert apps.find_duplicates(w.conn) == []  # merging resolves the other suggestion too


def test_suggests_apps_sharing_a_gmail_thread(w):
    w.email("Thank you for applying to Brightloom", "Thank you for your application for the Analyst position "
            "at Brightloom.", days=20, thread="t1")  # fmt: skip
    w.run()
    [first] = w.apps()
    other = make(w.conn, "Lumen Partners", "Analyst", days=25)  # e.g. the agency's name on a manual entry
    w.conn.execute(
        "UPDATE email_triage SET application_id = ? WHERE source_item_id = "
        "(SELECT source_item_id FROM email_triage LIMIT 1)",
        (other,),
    )
    w.email("Update on your application", "Unfortunately we will not be moving forward.", days=5, thread="t1")
    w.conn.execute(
        "INSERT INTO email_triage (source_item_id, status, label, application_id, processed_at, updated_at) "
        "SELECT source_item_id, 'auto', 'rejection', ?, 'x', 'x' FROM email "
        "WHERE subject = 'Update on your application'",
        (first["id"],),
    )
    [g] = apps.find_duplicates(w.conn)
    assert set(g["ids"]) == {first["id"], other} and "emails in the same Gmail thread" in g["reasons"]


def test_not_duplicates_are_never_suggested_again(w):
    a = make(w.conn, "Quarry Health", "Analyst")
    b = make(w.conn, "Quarry Health", "Analyst", days=10)
    assert len(apps.find_duplicates(w.conn)) == 1
    apps.not_duplicates(w.conn, [b, a])
    assert apps.find_duplicates(w.conn) == []


def test_merge_combines_history_fields_notes_and_emails(w):
    keep = make(w.conn, "Quarry Health", "Analytics Lead", days=40, job_url="https://quarry.example/jobs/1")
    apps.move(w.conn, keep, "Screening", occurred_on=TODAY - timedelta(days=15))
    apps.add_note(w.conn, keep, "Recruiter call went well")
    sid = w.email("Thank you for applying", "Thanks for applying for the Analytics Lead role. We have received "
                  "your application.", "Quarryhealth Talent <talent@quarryhealth.com>", days=38)  # fmt: skip
    dup = make(w.conn, "Quarryhealth", "Unknown role", stage="Acknowledged", days=38, location="Berlin")
    w.conn.execute(
        "INSERT INTO email_triage (source_item_id, status, label, application_id, processed_at, updated_at) "
        "VALUES (?, 'auto', 'application_received', ?, 'x', 'x')",
        (sid, dup),
    )
    apps.move(w.conn, dup, "Rejected", occurred_on=TODAY - timedelta(days=3))
    apps.add_note(w.conn, dup, "Asked for salary expectations")

    result = apps.merge_applications(w.conn, keep, [dup])
    assert result == {"hidden_events": 0}
    d = w.app(keep)
    stages = [t["to_stage"] for t in sorted(d["timeline"], key=lambda t: t["occurred_at"]) if t["kind"] == "stage"]
    assert stages == ["Applied", "Acknowledged", "Screening", "Rejected"]
    assert (d["current_stage"], d["closed_from_stage"], d["furthest_stage"]) == ("Rejected", "Screening", "Screening")
    assert d["fields"]["location"] == "Berlin" and d["fields"]["job_url"] == "https://quarry.example/jobs/1"
    assert d["role_title"] == "Analytics Lead" and d["company"] == "Quarry Health"
    texts = [t["text"] for t in d["timeline"] if t["kind"] == "note"]
    assert sorted(texts) == ["Asked for salary expectations", "Recruiter call went well"]
    assert [t["id"] for t in d["timeline"] if t["kind"] == "email"] == [sid]

    with pytest.raises(apps.NotFound):
        w.app(dup)
    snap = w.conn.execute("SELECT * FROM application_merge").fetchone()
    assert (snap["kept_id"], snap["merged_id"]) == (keep, dup) and "Berlin" in snap["snapshot_json"]
    assert apps.find_duplicates(w.conn) == []


def test_merge_hides_repeats_and_backward_steps(w):
    keep = make(w.conn, "Brightloom", "Analyst", days=30)
    apps.move(w.conn, keep, "Interviewing", occurred_on=TODAY - timedelta(days=10))
    dup = make(w.conn, "Brightloom", "Analyst", stage="Applied", days=29)  # repeat of Applied
    apps.move(w.conn, dup, "Screening", occurred_on=TODAY - timedelta(days=5))  # after Interviewing: backwards
    result = apps.merge_applications(w.conn, keep, [dup])
    assert result["hidden_events"] == 2
    assert w.app(keep)["current_stage"] == "Interviewing"
    hidden = w.conn.execute("SELECT count(*) FROM stage_event WHERE application_id = ? AND superseded = 1", (keep,))
    assert hidden.fetchone()[0] == 2  # kept, just hidden


def test_merge_rechecks_ghosting(w):
    keep = make(w.conn, "Brightloom", "Analyst", days=60)
    assert apps.run_ghost_timer(w.conn) == 1
    dup = make(w.conn, "Brightloom", "Analyst", stage="Screening", days=10)  # they did reply
    apps.merge_applications(w.conn, keep, [dup])
    assert w.app(keep)["current_stage"] == "Screening"


def test_choose_names_and_learn_alias(w):
    keep = make(w.conn, "Quarry Health", "Analyst", days=40)
    dup = make(w.conn, "QH Group", "Senior Analyst", days=35)
    apps.merge_applications(w.conn, keep, [dup], role_title="Senior Analyst")
    d = w.app(keep)
    assert (d["company"], d["role_title"]) == ("Quarry Health", "Senior Analyst")
    # A later email under the other name finds the kept application instead of creating a new one.
    w.email("Update", "Unfortunately we will not be moving forward with your application.",
            "QH Group Recruiting <jobs@qhgroup.com>", days=2)  # fmt: skip
    w.run()
    assert [a["id"] for a in w.apps()] == [keep]
    assert w.app(keep)["current_stage"] == "Rejected"
    # New applications under the alias use the real company too.
    assert apps.get_or_create_company(w.conn, "QH Group") == apps.get_or_create_company(w.conn, "Quarry Health")


def test_merge_validation(w):
    a = make(w.conn, "Brightloom", "Analyst")
    with pytest.raises(apps.InvalidMove):
        apps.merge_applications(w.conn, a, [a])
    with pytest.raises(apps.NotFound):
        apps.merge_applications(w.conn, a, ["nope"])


def test_api(client):
    base = {"company": "Brightloom", "role_title": "Analyst", "channel": "referral", "referrer_name": "Dana K."}
    a = client.post("/api/applications", json=base).json()["id"]
    b = client.post("/api/applications", json={**base, "role_title": "Unknown role"}).json()["id"]
    [g] = client.get("/api/applications/duplicates").json()["groups"]
    assert set(g["ids"]) == {a, b} and len(g["applications"]) == 2
    assert client.post(f"/api/applications/{a}/merge", json={"merge_ids": []}).status_code == 422
    assert client.post(f"/api/applications/{a}/merge", json={"merge_ids": ["nope"]}).status_code == 404
    r = client.post(f"/api/applications/{a}/merge", json={"merge_ids": [b]})
    assert r.status_code == 200 and r.json()["id"] == a and r.json()["hidden_events"] == 1
    assert [x["id"] for x in client.get("/api/applications").json()["applications"]] == [a]
    c = client.post("/api/applications", json=base).json()["id"]
    assert client.post("/api/applications/not-duplicates", json={"ids": [a, c]}).json() == {"groups": []}
