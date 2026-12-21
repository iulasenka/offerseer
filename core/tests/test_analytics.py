from datetime import date, timedelta

import pytest

from offerseer_core import analytics, db, seed
from offerseer_core import applications as apps
from offerseer_core.schemas import ApplicationCreate

TODAY = date(2026, 12, 17)  # a Thursday


def ago(days):
    return TODAY - timedelta(days=days)


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "a.sqlite3")
    db.migrate(c)
    yield c
    c.close()


@pytest.fixture
def add(conn):
    n = iter(range(10_000))

    def _add(*path, channel="job_board", applied=None):
        """add(("Applied", 20), ("Rejected", 5)): stages with the days ago they happened."""
        stage, days = path[0]
        before = stage in ("Saved", "Approached", "Not pursued")
        data = ApplicationCreate(
            company=f"Company {next(n)}", role_title="Analyst", channel=channel, stage=stage, stage_on=ago(days),
            applied_on=None if before else ago(days if applied is None else applied),
        )  # fmt: skip
        app_id = apps.create_application(conn, data, today=TODAY)
        for stage, days in path[1:]:
            apps.move(conn, app_id, stage, occurred_on=ago(days), today=TODAY)
        return app_id

    return _add


@pytest.fixture
def result(conn):
    return lambda: analytics.dashboard(conn, TODAY)


def k_n(r):
    return r["count"], r["total"]


# ---------------------------------------------------------------- statistics


@pytest.mark.parametrize(
    ("count", "total", "low", "high"),
    # Published Wilson score intervals (no continuity correction), to 4 places
    [(0, 10, 0, 0.2775), (10, 10, 0.7225, 1), (5, 10, 0.2366, 0.7634), (81, 263, 0.2553, 0.3662), (1, 1, 0.2065, 1)],
)
def test_wilson(count, total, low, high):
    assert analytics.wilson(count, total) == pytest.approx((low, high), abs=0.00006)


def test_no_range_without_applications():
    assert analytics.rate(0, 0) == {"count": 0, "total": 0, "low": None, "high": None, "confidence": "low"}


@pytest.mark.parametrize("n", range(1, 201, 7))
def test_wilson_always_holds_the_rate_and_stays_in_bounds(n):
    for k in range(n + 1):
        low, high = analytics.wilson(k, n)
        assert 0 <= low <= k / n + 1e-12 and k / n - 1e-12 <= high <= 1


@pytest.mark.parametrize(
    ("a", "an", "b", "bn", "expected"),
    # By hand: equal evidence = 1/2; Beta(2,1) vs uniform = E[p] = 2/3; Beta(2,1) vs Beta(1,2) = 5/6
    [(0, 0, 0, 0, 1 / 2), (7, 20, 7, 20, 1 / 2), (1, 1, 0, 0, 2 / 3), (0, 1, 0, 0, 1 / 3), (1, 1, 0, 1, 5 / 6)],
)
def test_probability_higher(a, an, b, bn, expected):
    assert analytics.probability_higher(a, an, b, bn) == pytest.approx(expected)


def test_probability_higher_agrees_with_numerical_integration():
    from math import exp, lgamma, log

    def pdf(x, a, b):
        return exp(lgamma(a + b) - lgamma(a) - lgamma(b) + (a - 1) * log(x) + (b - 1) * log(1 - x))

    for a, an, b, bn in [(6, 9, 7, 44), (0, 30, 2, 8), (30, 90, 25, 95), (199, 200, 180, 200)]:
        steps, below, total = 20_000, 0.0, 0.0
        for i in range(steps):
            x = (i + 0.5) / steps
            here = pdf(x, b + 1, bn - b + 1) / steps
            total += pdf(x, a + 1, an - a + 1) / steps * (below + here / 2)
            below += here
        assert analytics.probability_higher(a, an, b, bn) == pytest.approx(total, abs=1e-4)


@pytest.mark.parametrize(("n", "expected"), [(0, "low"), (4, "low"), (5, "small"), (9, "small"), (10, "ok")])
def test_confidence_thresholds(n, expected):
    assert analytics.confidence(n) == expected


# ---------------------------------------------------------------- what counts as sent, replied, ghosted


def test_empty(result):
    r = result()
    assert r["outbound"]["total"] == r["inbound"]["total"] == r["sample_count"] == 0
    assert r["outbound"]["biggest_drop"] is None and r["first_applied_on"] is None
    assert r["channels"] == [] and r["weeks"] == {"items": [], "earlier": 0, "undated": 0}
    assert r["referral"]["probability_referral_better"] is None
    assert r["outbound"]["first_reply"]["median_days"] is None


@pytest.mark.parametrize(
    ("path", "replied"),
    [
        ([("Applied", 9)], 0),
        ([("Applied", 9), ("Acknowledged", 8)], 0),
        ([("Applied", 9), ("Ghosted", 2)], 0),
        ([("Applied", 9), ("Withdrawn", 2)], 0),
        ([("Applied", 9), ("Screening", 2)], 1),
        ([("Applied", 9), ("Rejected", 2)], 1),
        ([("Applied", 9), ("On hold", 2)], 1),
        ([("Applied", 9), ("Position closed", 2)], 1),
        ([("Applied", 9), ("Screening", 5), ("Ghosted", 1)], 1),
        ([("Applied", 9), ("Rejected", 5), ("Applied", 1)], 1),  # reopened: the rejection still happened
        ([("Applied", 9), ("Ghosted", 5), ("Rejected", 1)], 1),  # late rejection
    ],
)
def test_what_a_reply_is(add, result, path, replied):
    add(*path)
    assert k_n(result()["outbound"]["replied"]) == (replied, 1)


def test_a_mistake_that_was_fixed_is_not_a_reply(conn, add, result):
    app_id = add(("Applied", 9), ("Rejected", 3))
    apps.move(conn, app_id, "Acknowledged", occurred_on=ago(3), correction=True, today=TODAY)
    out = result()["outbound"]
    assert k_n(out["replied"]) == k_n(out["rejected"]) == (0, 1)


def test_before_applying_is_not_sent(add, result):
    add(("Saved", 5))
    add(("Saved", 5), ("Not pursued", 1))
    add(("Not pursued", 1))
    r = result()
    assert r["outbound"]["total"] == r["inbound"]["total"] == 0


@pytest.mark.parametrize("stage", ["Rejected", "Ghosted", "On hold", "Withdrawn", "Position closed"])
def test_created_straight_into_an_outcome_was_still_applied_for(add, result, stage):
    add((stage, 3))
    out = result()["outbound"]
    assert out["total"] == 1
    assert out["funnel"][0]["count"] == 1 and out["funnel"][1]["count"] == 0


def test_an_accepted_offer_withdrawn_still_reached_accepted(add, result):
    add(("Applied", 30), ("Offer", 10), ("Accepted", 8), ("Rejected", 1))
    out = result()["outbound"]
    assert [row["count"] for row in out["funnel"]] == [1] * 7
    assert k_n(out["rejected"]) == (1, 1)


def test_ghosted_means_ghosted_now(add, result):
    add(("Applied", 60), ("Ghosted", 30))
    add(("Applied", 60), ("Ghosted", 30), ("Rejected", 2))
    add(("Applied", 60), ("Ghosted", 30), ("Screening", 2))
    assert k_n(result()["outbound"]["ghosted"]) == (1, 3)


def test_rejection_rate_leaves_out_withdrawn_and_closed_positions(add, result):
    add(("Applied", 20), ("Rejected", 2))
    add(("Applied", 20))
    add(("Applied", 20), ("Ghosted", 2))
    add(("Applied", 20), ("Withdrawn", 2))
    add(("Applied", 20), ("Position closed", 2))
    assert k_n(result()["outbound"]["rejected"]) == (1, 3)


def test_waiting_is_active_without_a_reply(add, result):
    add(("Applied", 5))
    add(("Applied", 5), ("Acknowledged", 4))
    add(("Applied", 5), ("Screening", 4))
    add(("Applied", 40), ("Ghosted", 10))
    assert result()["outbound"]["waiting"] == 2


# ---------------------------------------------------------------- inbound


def test_recruiter_approaches_never_inflate_what_you_sent(add, result):
    add(("Applied", 10))
    add(("Approached", 9), ("Screening", 5), ("Interviewing", 1), channel="recruiter")
    add(("Approached", 9), channel="recruiter")
    add(("Approached", 9), ("Withdrawn", 5), channel="recruiter")
    add(("Applied", 9), ("Acknowledged", 8), channel="recruiter")
    r = result()
    assert r["outbound"]["total"] == 1 and k_n(r["outbound"]["replied"]) == (0, 1)
    assert [c["key"] for c in r["channels"]] == ["job_board"]
    assert sum(w["replied"]["total"] for w in r["weeks"]["items"]) == 1
    inbound = r["inbound"]
    assert inbound["total"] == 4 and k_n(inbound["taken_up"]) == (2, 4)
    assert [(x["stage"], x["count"]) for x in inbound["funnel"]] == [
        ("Approached", 4), ("Screening", 1), ("Interviewing", 1), ("Final round", 0), ("Offer", 0), ("Accepted", 0),
    ]  # fmt: skip


def test_an_approach_is_inbound_whatever_its_channel(add, result):
    add(("Approached", 9), ("Screening", 2), channel="network")
    r = result()
    assert (r["outbound"]["total"], r["inbound"]["total"]) == (0, 1)


@pytest.mark.parametrize("first", ["Applied", "Rejected"])
def test_one_you_sent_stays_sent_when_reopened_into_approached(add, result, first):
    path = [("Applied", 20), ("Rejected", 9)] if first == "Applied" else [("Rejected", 9)]
    add(*path, ("Approached", 2))
    r = result()
    assert (r["outbound"]["total"], r["inbound"]["total"]) == (1, 0)
    assert k_n(r["outbound"]["replied"]) == (1, 1)


def test_corrected_from_saved_to_an_outcome_was_applied_for(conn, add, result):
    app_id = add(("Saved", 9), ("Applied", 5))
    apps.move(conn, app_id, "Rejected", occurred_on=ago(2), correction=True, today=TODAY)
    assert result()["outbound"]["total"] == 1


def test_a_saved_job_with_a_recruiter_is_not_an_approach(add, result):
    add(("Saved", 3), channel="recruiter")
    assert result()["inbound"]["total"] == 0


# ---------------------------------------------------------------- funnel


def test_skipped_stages_count_as_reached(add, result):
    add(("Applied", 10), ("Interviewing", 1))
    assert [x["count"] for x in result()["outbound"]["funnel"]] == [1, 1, 1, 1, 0, 0, 0]


def rows(*counts):
    out = [{"stage": analytics.st.FUNNEL[0], "count": counts[0], "conversion": None}]
    for i in range(1, len(counts)):
        out.append({"stage": analytics.st.FUNNEL[i], "count": counts[i],
                    "conversion": analytics.rate(counts[i], counts[i - 1])})  # fmt: skip
    return out


@pytest.mark.parametrize(
    ("counts", "to_stage"),
    [
        ((64, 41, 13, 9, 3, 1, 0), "Screening"),  # the mockup: 32%, just below 33%
        ((10, 8, 6, 4, 0, 0, 0), "Interviewing"),  # 67%; the 0% after it is from 4, too few to judge
        ((20, 10, 5, 5, 5, 5, 0), "Acknowledged"),  # a 50% tie: 10 lost beats 5 lost; your decision is left out
        ((20, 20, 20, 20, 20, 5, 5), "Offer"),
        ((5, 0, 0, 0, 0, 0, 0), "Acknowledged"),
        ((4, 0, 0, 0, 0, 0, 0), None),
        ((9, 9, 9, 9, 9, 9, 0), None),
    ],
)
def test_biggest_drop(counts, to_stage):
    drop = analytics.biggest_drop(rows(*counts))
    assert (drop and drop["to_stage"]) == to_stage


# ---------------------------------------------------------------- time to first reply


def test_median_days_to_first_reply_and_to_rejection(add, result):
    add(("Applied", 30), ("Acknowledged", 30), ("Screening", 26), ("Rejected", 10))  # 4 and 20
    add(("Applied", 30), ("Rejected", 20))  # 10 and 10
    add(("Applied", 30), ("Acknowledged", 29))  # no reply
    out = result()["outbound"]
    assert (out["first_reply"]["count"], out["first_reply"]["median_days"]) == (2, 7)
    assert (out["rejection"]["count"], out["rejection"]["median_days"]) == (2, 15)


def test_a_date_copied_from_the_reply_gives_no_timing(add, result):
    add(("Rejected", 3))  # a rejection email was the first sign of it
    add(("Saved", 9), ("Screening", 2))
    out = result()["outbound"]
    assert k_n(out["replied"]) == (2, 2) and out["first_reply"]["count"] == 0


def test_a_known_date_applied_gives_timing_even_without_an_applied_event(add, result):
    add(("Rejected", 3), applied=15)
    assert result()["outbound"]["first_reply"]["median_days"] == 12


def test_a_same_day_reply_is_zero_days(add, result):
    add(("Applied", 3), ("Screening", 3))
    assert result()["outbound"]["first_reply"]["median_days"] == 0


def test_a_date_applied_edited_to_after_the_reply_gives_no_timing(conn, add, result):
    app_id = add(("Applied", 9), ("Screening", 5))
    conn.execute("UPDATE application SET applied_on = ? WHERE id = ?", (ago(1).isoformat(), app_id))
    assert result()["outbound"]["first_reply"]["count"] == 0


# ---------------------------------------------------------------- segments and weeks


def test_channels_and_referral_comparison(add, result):
    for i in range(6):
        add(*([("Applied", 20), ("Screening", 5)] if i < 5 else [("Applied", 20)]), channel="referral")
    for i in range(12):
        add(*([("Applied", 20), ("Rejected", 5)] if i < 1 else [("Applied", 20)]),
            channel="job_board" if i < 9 else "company_site")  # fmt: skip
    add(("Applied", 3), channel="network")
    r = result()
    assert [(c["key"], c["total"], c["confidence"]) for c in r["channels"]] == [
        ("job_board", 9, "small"), ("company_site", 3, "low"), ("referral", 6, "small"), ("network", 1, "low"),
    ]  # fmt: skip
    referred, cold = r["referral"]["segments"]
    assert (k_n(referred["replied"]), k_n(cold["replied"])) == ((5, 6), (1, 12))
    assert r["referral"]["probability_referral_better"] > 0.99


def test_no_comparison_below_five(add, result):
    for _ in range(4):
        add(("Applied", 20), ("Screening", 5), channel="referral")
    for _ in range(20):
        add(("Applied", 20))
    assert result()["referral"]["probability_referral_better"] is None


def test_weeks_start_on_monday_and_include_empty_ones(add, result):
    add(("Applied", 18))  # Sun 29 Nov: week of 23 Nov
    add(("Applied", 17), ("Screening", 2))  # Mon 30 Nov
    add(("Applied", 3))  # Mon 14 Dec
    add(("Applied", 0))
    r = result()
    assert [(w["start"], *k_n(w["replied"])) for w in r["weeks"]["items"]] == [
        ("2026-11-23", 0, 1), ("2026-11-30", 1, 1), ("2026-12-07", 0, 0), ("2026-12-14", 0, 2),
    ]  # fmt: skip
    assert r["outbound"]["this_week"] == 2 and r["first_applied_on"] == "2026-11-29"


def test_weeks_that_do_not_fit_and_missing_dates_are_reported(conn, add, result):
    add(("Applied", 3 + 7 * 25))  # the oldest Monday shown
    add(("Applied", 4 + 7 * 25))
    app_id = add(("Applied", 2))
    conn.execute("UPDATE application SET applied_on = NULL WHERE id = ?", (app_id,))
    weeks = result()["weeks"]
    assert len(weeks["items"]) == 26 and weeks["items"][0]["replied"]["total"] == 1
    assert (weeks["earlier"], weeks["undated"]) == (1, 1)


# ---------------------------------------------------------------- whole thing


def test_sample_data_both_funnels_add_up_to_the_applications_funnel(conn, result):
    seed.seed(conn, TODAY)
    r = result()
    out = {x["stage"]: x["count"] for x in r["outbound"]["funnel"]}
    inbound = {x["stage"]: x["count"] for x in r["inbound"]["funnel"]}
    for stage in ("Screening", "Interviewing", "Final round", "Offer", "Accepted"):
        assert out[stage] + inbound[stage] == seed.EXPECTED_REACHED[stage]
    assert out["Applied"] + r["inbound"]["taken_up"]["count"] == seed.EXPECTED_REACHED["Applied"]
    assert r["sample_count"] == 70


def test_api_runs_the_ghost_timer_first(client):
    long_ago = (date.today() - timedelta(days=45)).isoformat()
    created = client.post(
        "/api/applications",
        json={"company": "Acme", "role_title": "Analyst", "channel": "job_board", "applied_on": long_ago},
    )
    assert created.status_code == 201
    r = client.get("/api/analytics")
    assert r.status_code == 200
    assert k_n(r.json()["outbound"]["ghosted"]) == (1, 1)


def test_api_runs_the_ghost_timer_when_it_is_the_first_request(client):
    recent = (date.today() - timedelta(days=5)).isoformat()
    client.post(
        "/api/applications",
        json={"company": "Acme", "role_title": "Analyst", "channel": "job_board", "applied_on": recent},
    )
    client.put("/api/settings/ghosting", json={"after_apply_days": 2, "after_interview_days": 2})
    assert k_n(client.get("/api/analytics").json()["outbound"]["ghosted"]) == (1, 1)


# ---------------------------------------------------------------- dates copied from a reply


def from_email(conn, stage, days, applied=None):
    """What Review creates when an email is the first sign of an application."""
    data = ApplicationCreate(
        company=f"Mail {stage} {days}", role_title="Analyst", channel="company_site", stage=stage, stage_on=ago(days),
        applied_on=ago(days if applied is None else applied),
    )  # fmt: skip
    return apps.create_application(conn, data, source="email", today=TODAY)


@pytest.mark.parametrize("stage", ["Rejected", "Screening", "Interviewing", "Offer", "On hold", "Position closed"])
def test_a_reply_seen_first_says_nothing_about_when_you_applied(conn, result, stage):
    from_email(conn, stage, 0)
    r = result()
    assert (r["outbound"]["total"], r["outbound"]["replied"]["count"]) == (1, 1)
    assert r["outbound"]["this_week"] == 0 and r["first_applied_on"] is None
    assert r["weeks"] == {"items": [], "earlier": 0, "undated": 1}


def test_a_later_rejection_is_not_timed_from_a_copied_date(conn, result):
    app_id = from_email(conn, "Screening", 20)
    apps.move(conn, app_id, "Rejected", occurred_on=ago(5), source="email", today=TODAY)
    assert result()["outbound"]["rejection"]["count"] == 0


@pytest.mark.parametrize("source", ["you", "email"])
def test_a_saved_job_that_jumps_to_a_reply_has_no_date_applied(conn, add, result, source):
    app_id = add(("Saved", 20))
    apps.move(conn, app_id, "Screening", occurred_on=ago(2), source=source, today=TODAY)
    assert result()["weeks"]["undated"] == 1


def test_a_receipt_seen_first_does_date_the_application(conn, result):
    from_email(conn, "Acknowledged", 2)
    r = result()
    assert (r["outbound"]["this_week"], r["weeks"]["undated"]) == (1, 0)


def test_a_date_applied_you_entered_is_kept(conn, add, result):
    add(("Screening", 2))  # typed into the form
    from_email(conn, "Rejected", 1, applied=3)  # corrected afterwards
    assert (result()["outbound"]["this_week"], result()["weeks"]["undated"]) == (2, 0)
