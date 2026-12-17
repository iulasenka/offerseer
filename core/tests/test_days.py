"""A stage change or email belongs to the day it was on this computer, whatever the timezone."""

import os
import time
from datetime import UTC, date, datetime, timedelta

import pytest

from offerseer_core import applications as apps
from offerseer_core.schemas import ApplicationCreate
from offerseer_core.triage import ReviewDecision
from tests.test_triage import World

pytestmark = pytest.mark.skipif(not hasattr(time, "tzset"), reason="can't change the timezone on Windows")

DAY = date(2026, 3, 10)
NEXT_DAY = DAY + timedelta(days=1)
# POSIX strings (their sign is reversed): UTC, -8, -12, +9, +14
ZONES = ["UTC0", "PST8", "AAA12", "JST-9", "AAA-14"]


@pytest.fixture(params=ZONES)
def zone(request):
    before = os.environ.get("TZ")
    os.environ["TZ"] = request.param
    time.tzset()
    yield request.param
    if before is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = before
    time.tzset()


@pytest.fixture(params=["00:30", "11:00", "12:30", "23:30"])
def at(request):
    return request.param


@pytest.fixture
def clock(zone, monkeypatch):
    def set_to(day: date, hhmm: str) -> str:
        """Make it hhmm on day here. Returns that moment in UTC, as Gmail's sent_at stores it."""
        local = datetime.fromisoformat(f"{day}T{hhmm}:00").astimezone().astimezone(UTC)
        stamp = local.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        monkeypatch.setattr(apps, "utcnow", lambda: stamp)

        class Today(date):
            @classmethod
            def today(cls):
                return day

        monkeypatch.setattr(apps, "date", Today)
        return stamp.replace(".000Z", "Z")

    return set_to


@pytest.fixture
def w(paths, zone):
    world = World(paths)
    yield world
    world.triage.close()


def create(w, today, stage_on=None):
    data = ApplicationCreate(company="Brightloom", role_title="Analyst", channel="company_site", stage_on=stage_on)
    return apps.create_application(w.conn, data, today=today)


def invite(w, sent_at):
    sid = w.email("Interview invitation", "We'd like to invite you to an interview. Could you share your availability?",
                  "Brightloom Talent <talent@brightloom.com>")  # fmt: skip
    w.conn.execute("UPDATE email SET sent_at = ? WHERE source_item_id = ?", (sent_at, sid))
    return sid


def stage_days(w, app_id):
    return [(e["to_stage"], e["occurred_at"][:10]) for e in apps._events(w.conn, app_id)]


def test_create_then_move_straight_away(w, clock, at):
    clock(DAY, at)
    app_id = create(w, DAY)
    apps.move(w.conn, app_id, "Screening", today=DAY)
    assert w.app(app_id)["current_stage"] == "Screening"
    assert stage_days(w, app_id) == [("Applied", str(DAY)), ("Screening", str(DAY))]


def test_move_backdated_to_the_day_of_the_last_change(w, clock, at):
    clock(DAY, at)
    app_id = create(w, DAY)
    clock(NEXT_DAY, "15:00")
    apps.move(w.conn, app_id, "Screening", occurred_on=DAY, today=NEXT_DAY)
    assert w.app(app_id)["current_stage"] == "Screening"
    assert stage_days(w, app_id) == [("Applied", str(DAY)), ("Screening", str(DAY))]


def test_correction_backdated_to_the_day_of_the_change_before(w, clock, at):
    clock(DAY, at)
    app_id = create(w, DAY)
    clock(NEXT_DAY, "15:00")
    apps.move(w.conn, app_id, "Screening", today=NEXT_DAY)
    apps.move(w.conn, app_id, "Interviewing", occurred_on=DAY, correction=True, today=NEXT_DAY)
    assert w.app(app_id)["current_stage"] == "Interviewing"


def test_move_today_after_a_backdated_one(w, clock, at):
    clock(NEXT_DAY, at)
    app_id = create(w, NEXT_DAY, stage_on=DAY)
    apps.move(w.conn, app_id, "Screening", today=NEXT_DAY)
    assert w.app(app_id)["current_stage"] == "Screening"
    assert stage_days(w, app_id) == [("Applied", str(DAY)), ("Screening", str(NEXT_DAY))]


def test_cannot_move_to_before_the_last_change(w, clock, at):
    clock(NEXT_DAY, at)
    app_id = create(w, NEXT_DAY)
    with pytest.raises(apps.InvalidMove, match=f"previous stage change .{NEXT_DAY}"):
        apps.move(w.conn, app_id, "Screening", occurred_on=DAY, today=NEXT_DAY)


def test_note_is_on_the_local_day(w, clock, at):
    clock(DAY, at)
    app_id = create(w, DAY)
    apps.add_note(w.conn, app_id, "Called them")
    [note] = [t for t in w.app(app_id)["timeline"] if t["kind"] == "note"]
    assert note["occurred_at"][:10] == str(DAY)


@pytest.mark.parametrize("processed", [DAY, NEXT_DAY], ids=["same-day", "next-day"])
def test_email_on_the_day_of_the_last_change_moves_it(w, clock, at, processed):
    sent_at = clock(DAY, at)
    app_id = create(w, DAY)
    sid = invite(w, sent_at)
    if processed != DAY:
        clock(processed, "15:00")
    w.triage.run(today=processed)
    assert w.t(sid)["status"] == "auto"
    assert w.app(app_id)["current_stage"] == "Screening"
    assert stage_days(w, app_id) == [("Applied", str(DAY)), ("Screening", str(DAY))]

    w.triage.send_to_review(sid)  # its change is the latest, so it can be undone
    assert w.app(app_id)["current_stage"] == "Applied"


def test_confirming_an_email_uses_its_local_day(w, clock, at):
    sent_at = clock(DAY, at)
    app_id = create(w, DAY)
    sid = invite(w, sent_at)
    w.triage.run(today=DAY)
    w.triage.send_to_review(sid)
    clock(NEXT_DAY, "15:00")
    decision = ReviewDecision(label="interview_invite", application_id=app_id, to_stage="Screening")
    w.triage.confirm(sid, decision, today=NEXT_DAY)
    assert stage_days(w, app_id) == [("Applied", str(DAY)), ("Screening", str(DAY))]


def test_silence_counts_from_the_emails_local_day(w, clock, at):
    sent_at = clock(DAY, at)
    app_id = create(w, DAY, stage_on=DAY - timedelta(days=5))
    sid = w.email("Reminder", "Just a reminder.")
    w.conn.execute("UPDATE email SET sent_at = ? WHERE source_item_id = ?", (sent_at, sid))
    w.conn.execute(
        "INSERT INTO email_triage (source_item_id, status, label, application_id, processed_at, updated_at) "
        "VALUES (?, 'confirmed', 'follow_up', ?, 'x', 'x')",
        (sid, app_id),
    )
    due = DAY + timedelta(days=apps.get_ghosting(w.conn).after_apply_days)
    assert apps.run_ghost_timer(w.conn, due - timedelta(days=1)) == 0
    assert apps.run_ghost_timer(w.conn, due) == 1


def test_timeline_is_newest_first(w, clock, at):
    clock(DAY, at)
    app_id = create(w, DAY)
    apps.add_note(w.conn, app_id, "Called them")
    apps.move(w.conn, app_id, "Screening", today=DAY)
    assert [t["kind"] for t in w.app(app_id)["timeline"]] == ["stage", "note", "stage"]
    assert w.app(app_id)["timeline"][0]["to_stage"] == "Screening"


def test_timeline_puts_an_email_on_its_local_day(w, clock, at):
    sent_at = clock(DAY, at)
    app_id = create(w, DAY, stage_on=DAY - timedelta(days=1))
    sid = w.email("Reminder", "Just a reminder.")
    w.conn.execute("UPDATE email SET sent_at = ? WHERE source_item_id = ?", (sent_at, sid))
    w.conn.execute(
        "INSERT INTO email_triage (source_item_id, status, label, application_id, processed_at, updated_at) "
        "VALUES (?, 'confirmed', 'follow_up', ?, 'x', 'x')",
        (sid, app_id),
    )
    assert [t["kind"] for t in w.app(app_id)["timeline"]] == ["email", "stage"]


def test_list_puts_the_last_one_changed_first(w, clock, at):
    clock(DAY, at)
    first = create(w, DAY)
    create(w, DAY)
    later = datetime.fromisoformat(apps.utcnow()) + timedelta(seconds=1)
    apps.utcnow = lambda: later.strftime("%Y-%m-%dT%H:%M:%S.000Z")  # clock() restores it
    apps.move(w.conn, first, "Screening", today=DAY)
    assert apps.list_applications(w.conn)[0]["id"] == first
