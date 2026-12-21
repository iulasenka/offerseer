import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage

import pytest
from fastapi.testclient import TestClient

from offerseer_core import applications as apps
from offerseer_core.app import create_app
from offerseer_core.blobs import BlobStore
from offerseer_core.classify import LABEL_TEXT, classify_rules, subject_key
from offerseer_core.db import connect, migrate, utcnow
from offerseer_core.device import detect_hardware, local_device_id, register_local_device, set_profile_override
from offerseer_core.email_parse import html_to_text, parse, strip_quoted
from offerseer_core.ids import new_ulid
from offerseer_core.llm import LocalAISettings, LocalAIUnavailable, parse_answer
from offerseer_core.schemas import ApplicationCreate
from offerseer_core.triage import ReviewDecision, Triage, set_local_ai
from tests.conftest import TOKEN

TODAY = date.today()


def ago(days: int) -> str:
    local = datetime.fromisoformat(f"{TODAY - timedelta(days=days)}T09:00:00").astimezone()
    return local.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def eml(subject: str, body: str, sender: str, html: bool = False, calendar: bool = False, bulk: bool = False) -> bytes:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, "your.name@gmail.com", subject
    if bulk:
        m["List-Unsubscribe"] = "<mailto:unsub@example.com>"
    if html:
        m.set_content(body, subtype="html")
    else:
        m.set_content(body)
    if calendar:
        m.add_attachment(
            b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", maintype="text", subtype="calendar", filename="invite.ics"
        )
    return m.as_bytes()


class FakeOllama:
    answers: dict[str, dict] = {}
    up = True
    calls = 0

    def __init__(self, settings):
        self.settings = settings

    def check(self):
        return {
            "available": self.up,
            "models": ["llama3.1:8b"],
            "model_installed": True,
            "error": None if self.up else "Ollama isn't reachable",
        }

    def classify(self, subject, sender, body):
        type(self).calls += 1
        if not self.up:
            raise LocalAIUnavailable("down")
        return parse_answer(
            json.dumps(
                self.answers.get(
                    subject,
                    {"label": "other", "confidence": 0.4, "company": None, "role_title": None, "reason": "unclear"},
                )
            )
        )


@pytest.fixture(autouse=True)
def reset_fake():
    FakeOllama.answers, FakeOllama.up, FakeOllama.calls = {}, True, 0


class World:
    def __init__(self, paths, profile="compute"):
        self.paths = paths.ensure()
        self.conn = connect(paths.db_path)
        migrate(self.conn)
        self.device_id = local_device_id(paths.data_dir)
        register_local_device(self.conn, self.device_id, detect_hardware())
        set_profile_override(self.conn, self.device_id, profile)
        self.blobs = BlobStore(paths.blobs_dir)
        self.triage = Triage(paths, self.device_id, FakeOllama)
        self.n = 0

    def email(self, subject, body, sender="Brightloom <no-reply@us.greenhouse-mail.io>", days=10, thread=None, **kw):
        self.n += 1
        raw = eml(subject, body, sender, **kw)
        digest = self.blobs.put(raw)
        sid = new_ulid()
        name, _, addr = sender.rpartition(" <")
        self.conn.execute(
            "INSERT INTO source_item (id, kind, external_id, blob_hash, fetched_at) VALUES (?, 'email', ?, ?, ?)",
            (sid, str(1000 + self.n), digest, utcnow()),
        )
        self.conn.execute(
            "INSERT INTO email (source_item_id, gm_msgid, gm_thrid, account, subject, from_name, from_addr, sent_at) "
            "VALUES (?, ?, ?, 'your.name@gmail.com', ?, ?, ?, ?)",
            (
                sid,
                str(1000 + self.n),
                thread or str(5000 + self.n),
                subject,
                name or None,
                addr.rstrip(">").lower(),
                ago(days),
            ),
        )
        return sid

    def run(self):
        return self.triage.run(today=TODAY)

    def t(self, sid):
        return self.conn.execute("SELECT * FROM email_triage WHERE source_item_id = ?", (sid,)).fetchone()

    def apps(self):
        return apps.list_applications(self.conn)

    def app(self, app_id):
        return apps.get_application(self.conn, app_id)


@pytest.fixture
def w(paths):
    world = World(paths)
    yield world
    world.triage.close()


RECEIPT = (
    "Thank you for applying to Brightloom",
    "Hi,\nThank you for your application for the Senior Product Analyst position at Brightloom.",
)
REJECTION = ("Update on your application", "Unfortunately, we have decided to move forward with other candidates.")


# ---------- parsing ----------


def test_parse_html_and_quotes():
    raw = eml(
        "Hi",
        "<html><style>p{}</style><p>Thanks for applying!</p><blockquote>old stuff</blockquote>"
        "<script>x()</script></html>",
        "a <a@b.com>",
        html=True,
    )
    assert parse(raw).text == "Thanks for applying!"
    text = "Sounds good, Tuesday works.\n\nOn Mon, 1 Dec 2026 at 10:00, Dana <d@x.com> wrote:\n> Can you do Tuesday?"
    assert strip_quoted(text).strip() == "Sounds good, Tuesday works."
    assert html_to_text("<div>a</div><div>b</div>").split() == ["a", "b"]


def test_parse_calendar_and_bulk():
    p = parse(eml("Invitation: Interview", "You are invited", "x <x@y.com>", calendar=True, bulk=True))
    assert p.has_calendar and p.bulk


# ---------- rules ----------


@pytest.mark.parametrize(
    "subject,body,sender,label,company,role",
    [
        (
            *RECEIPT,
            "Brightloom <no-reply@us.greenhouse-mail.io>",
            "application_received",
            "Brightloom",
            "Senior Product Analyst",
        ),
        (
            "Update on Data Analyst II",
            "Thank you for your interest in Ostra Logistics. Unfortunately, we have decided to move "
            "forward with other candidates.",
            "Ostra Logistics <ostra@myworkday.com>",
            "rejection",
            "Ostra Logistics",
            "Data Analyst II",
        ),
        (
            "Offer letter - Fernway",
            "We are delighted to offer you the position.",
            "Fernway People <people@fernway.io>",
            "offer",
            "Fernway",
            None,
        ),
        (
            "Invitation: Interview with Halden Labs @ Tue",
            "Join with Google Meet",
            "Ana <ana@haldenlabs.com>",
            "scheduling",
            "Halden Labs",
            None,
        ),
        (
            "Your weekly job alerts",
            "New jobs matching Data Analyst.",
            "LinkedIn <jobalerts-noreply@linkedin.com>",
            "other",
            None,
            None,
        ),
    ],
)
def test_rules(subject, body, sender, label, company, role):
    name, _, addr = sender.rpartition(" <")
    c = classify_rules(subject, body, name, addr.rstrip(">"))
    assert (c.label, c.company, c.role_title) == (label, company, role)
    assert c.confidence >= 0.8


def test_rejection_beats_receipt():
    c = classify_rules(
        "Thank you for applying",
        "Thank you for applying. Unfortunately we will not be moving forward.",
        "Acme",
        "jobs@acme.com",
    )
    assert c.label == "rejection"


def test_subject_key():
    assert subject_key("Re: Interview with Ana (#123)") == "interview with ana"
    assert subject_key("RE: Fwd: Your application 42") == "your application"


# ---------- automatic handling ----------


def test_receipt_creates_application_then_rejection_closes_it(w):
    r = w.email(*RECEIPT, days=20, thread="t1")
    assert w.run() == {"auto": 1, "review": 0, "ignored": 0}
    [a] = w.apps()
    assert (a["company"], a["role_title"], a["current_stage"]) == (
        "Brightloom",
        "Senior Product Analyst",
        "Acknowledged",
    )
    assert a["applied_on"] == (TODAY - timedelta(days=20)).isoformat()
    ev = w.conn.execute("SELECT * FROM stage_event WHERE application_id = ?", (a["id"],)).fetchone()
    assert ev["source"] == "email" and ev["source_item_id"] == r and ev["user_verified"] == 0

    w.email(*REJECTION, days=5, thread="t1")  # same thread: no company needed
    w.run()
    detail = w.app(a["id"])
    assert detail["current_stage"] == "Rejected" and detail["closed_from_stage"] == "Acknowledged"
    kinds = [t["kind"] for t in detail["timeline"]]
    assert kinds.count("email") == 2 and kinds.count("stage") == 2
    email_item = next(t for t in detail["timeline"] if t["kind"] == "email")
    assert email_item["gmail_url"].startswith("https://mail.google.com/mail/")


def test_invites_move_forward_one_step_at_a_time(w):
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Quarry Health",
            role_title="Analytics Lead",
            channel="company_site",
            stage_on=TODAY - timedelta(days=30),
        ),
    )
    w.email(
        "Interview invitation",
        "We'd like to invite you to an interview. Please share your availability.",
        "Quarry Health Talent <talent@quarryhealth.com>",
        days=20,
    )
    w.run()
    assert w.app(app_id)["current_stage"] == "Screening"
    w.email(
        "Next round",
        "We'd like to invite you to an interview with the team. Please share your availability.",
        "Quarry Health Talent <talent@quarryhealth.com>",
        days=10,
    )
    w.run()
    assert w.app(app_id)["current_stage"] == "Interviewing"


def test_job_alerts_are_ignored(w):
    sid = w.email(
        "Your weekly job alerts", "New jobs matching Data Analyst.", "LinkedIn <jobalerts@linkedin.com>", bulk=True
    )
    assert w.run()["ignored"] == 1
    assert w.t(sid)["status"] == "ignored" and w.apps() == []


def test_emails_processed_oldest_first(w):
    w.email(*REJECTION, days=2, thread="t9")
    w.email(*RECEIPT, days=30, thread="t9")
    w.run()
    [a] = w.apps()
    assert a["current_stage"] == "Rejected"


def test_never_moves_backwards(w):
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Brightloom",
            role_title="Senior Product Analyst",
            channel="referral",
            stage="Interviewing",
            stage_on=TODAY - timedelta(days=15),
        ),
    )
    sid = w.email(*RECEIPT, days=3)
    w.run()
    assert w.app(app_id)["current_stage"] == "Interviewing"
    assert w.t(sid)["status"] == "auto" and w.t(sid)["stage_event_id"] is None  # linked, no move


def test_reopening_goes_to_review(w):
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Brightloom",
            role_title="Analyst",
            channel="referral",
            stage="Rejected",
            stage_on=TODAY - timedelta(days=40),
        ),
    )
    sid = w.email(
        "Interview invitation",
        "We'd like to invite you to an interview. Share your availability.",
        "Brightloom Recruiting <jobs@brightloom.com>",
        days=5,
    )
    w.run()
    t = w.t(sid)
    assert t["status"] == "review" and "reopen" in t["reason"] and t["application_id"] == app_id
    assert w.app(app_id)["current_stage"] == "Rejected"


def test_two_matching_applications_go_to_review(w):
    for role in ("Data Analyst", "Analytics Engineer"):
        apps.create_application(
            w.conn,
            ApplicationCreate(
                company="Brightloom", role_title=role, channel="referral", stage_on=TODAY - timedelta(days=30)
            ),
        )
    sid = w.email(*REJECTION, "Brightloom Recruiting <jobs@brightloom.com>", days=3)
    w.run()
    t = w.t(sid)
    assert t["status"] == "review" and "2 applications match" in t["reason"]
    item = w.triage.review_item(sid)
    assert len(item["candidates"]) == 2


def test_old_email_overrides_ghosting_timer(w):
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Brightloom",
            role_title="Senior Product Analyst",
            channel="referral",
            stage_on=TODAY - timedelta(days=60),
        ),
    )
    assert apps.run_ghost_timer(w.conn) == 1  # 30 days of silence
    w.email(*REJECTION, "Brightloom Recruiting <jobs@brightloom.com>", days=45)  # but they had replied
    w.run()
    d = w.app(app_id)
    assert d["current_stage"] == "Rejected"
    assert not any(t.get("source") == "timer" for t in d["timeline"])


def test_linked_email_resets_ghost_silence(w):
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Brightloom",
            role_title="Senior Product Analyst",
            channel="referral",
            stage="Screening",
            stage_on=TODAY - timedelta(days=20),
        ),
    )
    w.email(
        "Invitation: Call with Brightloom",
        "Join Google Meet",
        "Brightloom <no-reply@us.greenhouse-mail.io>",
        days=5,
        calendar=True,
    )
    w.run()
    assert apps.run_ghost_timer(w.conn) == 0  # 20 days since the stage change, but 5 since their email
    assert w.app(app_id)["current_stage"] == "Screening"


# ---------- local AI ----------

UNCLEAR = ("Quick question", "Hi, are you free to talk this week about the analyst position?")


def test_unclear_email_goes_to_local_ai(w):
    FakeOllama.answers["Quick question"] = {
        "label": "interview_invite",
        "confidence": 0.95,
        "company": "Pinecrest",
        "role_title": "Analyst",
        "reason": "asks for a call",
    }
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Pinecrest Media", role_title="Analyst", channel="company_site", stage_on=TODAY - timedelta(days=30)
        ),
    )
    sid = w.email(*UNCLEAR, "Sam Lee <sam@pinecrest.com>", days=3)
    w.run()
    t = w.t(sid)
    assert t["method"] == "llm" and t["confidence"] <= 0.9 and t["status"] == "auto"
    assert w.app(app_id)["current_stage"] == "Screening"


def test_light_device_never_calls_ai(paths):
    w = World(paths, profile="light")
    try:
        sid = w.email(*UNCLEAR, "Sam Lee <sam@pinecrest.com>")
        w.run()
        assert FakeOllama.calls == 0
        assert w.t(sid)["status"] == "review" and "light device" in w.t(sid)["reason"]
    finally:
        w.triage.close()


def test_ai_turned_off_or_down(w):
    set_local_ai(w.conn, LocalAISettings(enabled=False))
    s1 = w.email(*UNCLEAR, "Sam Lee <sam@pinecrest.com>")
    w.run()
    assert FakeOllama.calls == 0 and "turned off" in w.t(s1)["reason"]
    set_local_ai(w.conn, LocalAISettings(enabled=True))
    FakeOllama.up = False
    s2 = w.email("Another one", "Hello there", "Sam Lee <sam@pinecrest.com>")
    w.run()
    assert w.t(s2)["status"] == "review" and "unavailable" in w.t(s2)["reason"]


def test_ai_answers_are_validated():
    assert parse_answer("not json").confidence == 0.0
    assert parse_answer('{"label": "hire me", "confidence": 1}').confidence == 0.0
    c = parse_answer('{"label": "offer", "confidence": 3, "company": "null", "role_title": " PM ", "reason": "x"}')
    assert (c.label, c.confidence, c.company, c.role_title) == ("offer", 0.9, None, "PM")


def test_ai_only_on_this_computer():
    with pytest.raises(ValueError):
        LocalAISettings(url="http://ollama.example.com:11434")
    with pytest.raises(ValueError):
        LocalAISettings(url="https://127.0.0.1:11434")
    assert LocalAISettings(url="http://localhost:11434/").url == "http://localhost:11434"


# ---------- offers ----------

OFFER = ("Your offer", "We are delighted to offer you the position.", "Brightloom Talent <talent@brightloom.com>")


def brightloom(w, role="Analyst", stage="Applied"):
    return apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Brightloom", role_title=role, channel="company_site", stage=stage,
            stage_on=TODAY - timedelta(days=10),
        ),
    )  # fmt: skip


@pytest.mark.parametrize(
    "stage", ["Saved", "Approached", "Applied", "Acknowledged", "Screening", "Interviewing", "Final round"]
)
def test_offer_moves_a_live_application_to_offer(w, stage):
    app_id = brightloom(w, stage=stage)
    sid = w.email(*OFFER, days=2)
    w.run()
    t, a = w.t(sid), w.app(app_id)
    assert (t["status"], t["label"], t["application_id"]) == ("auto", "offer", app_id)
    assert (a["current_stage"], a["furthest_stage"]) == ("Offer", "Offer")
    assert t["stage_event_id"] is not None


def test_second_offer_email_adds_no_stage_change(w):
    app_id = brightloom(w, stage="Offer")
    sid = w.email(*OFFER, days=2)
    w.run()
    t = w.t(sid)
    assert (t["status"], t["application_id"], t["stage_event_id"]) == ("auto", app_id, None)
    assert w.app(app_id)["current_stage"] == "Offer"


@pytest.mark.parametrize(
    "stage", ["On hold", "Ghosted", "Accepted", "Rejected", "Withdrawn", "Position closed", "Not pursued"]
)
def test_offer_on_an_inactive_application_asks_you(w, stage):
    app_id = brightloom(w, stage=stage)
    sid = w.email(*OFFER, days=2)
    w.run()
    t = w.t(sid)
    assert (t["status"], t["application_id"], t["proposed_stage"]) == ("review", app_id, "Offer")
    assert t["reason"] == f"it would reopen an application that is {stage}"
    assert w.app(app_id)["current_stage"] == stage


def test_offer_without_an_application_asks_you(w):
    sid = w.email(*OFFER, days=2)
    w.run()
    assert (w.t(sid)["status"], w.t(sid)["proposed_stage"]) == ("review", "Offer")
    assert w.apps() == []


# ---------- withdrawn offers ----------

WITHDRAWN = [
    "We regret to inform you that we are withdrawing your offer.",
    "We are writing to let you know that we are rescinding your offer.",
    "We have made the difficult decision to withdraw your offer of employment.",
    "We have decided to withdraw the offer.",
    "We've decided to retract your job offer.",
    "We\u2019re withdrawing the offer.",
    "Due to a hiring freeze we must rescind our offer.",
    "Your offer has been withdrawn.",
    "Your offer of employment has now been revoked.",
    "The offer we extended to you has been rescinded.",
    "Unfortunately we have to withdraw the offer we made.",
    "We regret that we need to withdraw your employment offer.",
    "Unfortunately, we are no longer able to offer you the position.",
    "We are no longer able to proceed with your offer.",
    "We are no longer in a position to honour your offer.",
    "We are revoking the job offer.",
    "We will not be moving forward with your employment.",
    "We have decided to withdraw\nthe offer.",
]
NOT_WITHDRAWN = [
    "The offer will be withdrawn if you do not sign by Friday.",
    "We reserve the right to withdraw the offer if references are unsatisfactory.",
    "We may withdraw the offer if the background check fails.",
    "We must withdraw the offer if we don't hear from you by Friday.",
    "We will have to withdraw the offer unless you sign by Friday.",
    "We are not withdrawing your offer.",
    "If you need to withdraw your acceptance of the offer, let us know.",
    "Your application has been withdrawn as you requested.",
    "We are no longer able to offer you parking.",
    "We are delighted to offer you the position.",
]


@pytest.mark.parametrize("subject", ["Update", "Your offer"])
@pytest.mark.parametrize("body", WITHDRAWN)
def test_withdrawn_offer_reads_as_a_rejection(subject, body):
    assert classify_rules(subject, body, "Brightloom Talent", "talent@brightloom.com").label == "rejection"


@pytest.mark.parametrize("subject", ["Update", "Your offer"])
@pytest.mark.parametrize("body", NOT_WITHDRAWN)
def test_offer_conditions_are_not_a_rejection(subject, body):
    assert classify_rules(subject, body, "Brightloom Talent", "talent@brightloom.com").label != "rejection"


def test_withdrawn_offer_in_the_subject():
    assert classify_rules("Offer withdrawn", "Please see attached.", None, "a@b.com").label == "rejection"


@pytest.mark.parametrize("days", [10, 2], ids=["same-day", "later"])
@pytest.mark.parametrize("body", [REJECTION[1], WITHDRAWN[1], WITHDRAWN[7]])
def test_rejection_after_accepting_asks_you_then_can_be_confirmed(w, days, body):
    app_id = brightloom(w, stage="Offer")
    apps.move(w.conn, app_id, "Accepted", occurred_on=TODAY - timedelta(days=10))
    sid = w.email("Your offer", body, "Brightloom Talent <talent@brightloom.com>", days=days)
    w.run()
    t = w.t(sid)
    assert (t["status"], t["label"], t["proposed_stage"]) == ("review", "rejection", "Rejected")
    assert "you accepted" in t["reason"]
    assert w.app(app_id)["current_stage"] == "Accepted"
    [candidate] = w.triage.review_item(sid)["candidates"]
    assert {"to": "Rejected", "kind": "close"} in candidate["allowed_moves"]  # so Review can preselect it

    w.triage.confirm(sid, ReviewDecision(label="rejection", application_id=app_id, to_stage="Rejected"))
    a = w.app(app_id)
    assert (a["current_stage"], a["closed_from_stage"], a["furthest_stage"]) == ("Rejected", "Offer", "Accepted")

    w.triage.send_to_review(sid)  # it was a mistake
    assert w.app(app_id)["current_stage"] == "Accepted"


def test_rejection_after_accepting_asks_you_even_when_the_ai_is_sure(w):
    app_id = brightloom(w, stage="Accepted")
    ai_says("rejection", 0.9)
    sid = w.email("Hello", WITHDRAWN[1], "Brightloom Talent <talent@brightloom.com>", days=2)
    w.run()
    assert (w.t(sid)["status"], w.t(sid)["proposed_stage"]) == ("review", "Rejected")
    assert w.app(app_id)["current_stage"] == "Accepted"


def test_withdrawn_offer_wording_alone_never_rejects_without_asking(w):
    set_local_ai(w.conn, LocalAISettings(enabled=False))
    app_id = brightloom(w, stage="Offer")
    sid = w.email("Update", WITHDRAWN[7], "Brightloom <no-reply@us.greenhouse-mail.io>", days=2)  # ATS adds confidence
    w.run()
    assert (w.t(sid)["status"], w.t(sid)["proposed_stage"]) == ("review", "Rejected")
    assert w.app(app_id)["current_stage"] == "Offer"


@pytest.mark.parametrize("stage", ["Rejected", "Withdrawn", "Position closed", "Not pursued"])
def test_rejection_on_other_closed_stages_is_still_just_filed(w, stage):
    app_id = brightloom(w, stage=stage)
    sid = w.email(*REJECTION, "Brightloom Talent <talent@brightloom.com>", days=2)
    w.run()
    assert (w.t(sid)["status"], w.t(sid)["proposed_stage"]) == ("auto", None)
    assert w.app(app_id)["current_stage"] == stage


def test_rejection_from_another_company_after_accepting_is_automatic(w):
    accepted = brightloom(w, stage="Accepted")
    other = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Fernway", role_title="Analyst", channel="company_site", stage_on=TODAY - timedelta(days=10)
        ),
    )
    sid = w.email(*REJECTION, "Fernway People <people@fernway.io>", days=2)
    w.run()
    assert w.t(sid)["status"] == "auto" and w.app(other)["current_stage"] == "Rejected"
    assert w.app(accepted)["current_stage"] == "Accepted"


# ---------- offers with bad news in them ----------

SALARY = "We are pleased to offer you the role. Unfortunately we are not able to match the salary you asked for."
OFFER_WITH_BAD_NEWS = [
    SALARY,
    "Unfortunately we are not able to match the salary, but we are pleased to offer you the role.",
    "We would like to offer you the position. Unfortunately, we will not be able to pay for relocation.",
    "We\u2019d love to offer you the job.\n\nUnfortunately we are unable to move the start date.",
    "We are delighted to extend an offer. We regret to inform you that the bonus is fixed.",
    "I'm happy to confirm our offer. Unfortunately the team is not able to go fully remote.",
    "Please find attached your offer. Unfortunately we could not include equity.",
    "Our offer still stands. Unfortunately we are unable to go higher.",
    "Attached is the offer of employment. Unfortunately, visa costs are not covered.",
    "We are pleased to\noffer you the role. Unfortunately we are not able to match the salary.",
    "We can't wait and are thrilled to offer you the role. Unfortunately parking is not included.",
    "The role is yours. Unfortunately we are not able to move on holidays.",
    "Welcome aboard! Unfortunately your laptop will not be ready on day one.",
    "We want to hire you. Unfortunately we are unable to do four days a week.",
    "Your starting salary will be 58k. Unfortunately we are not able to go higher.",
    "We are offering a salary of 70k. Unfortunately we will not go higher.",
]
BAD_NEWS_AT_OFFER = [
    "Unfortunately we are not able to match the salary you asked for.",
    "Unfortunately, the start date will not move.",
    "We regret to inform you that the signing bonus is not negotiable.",
]
PLAIN_REJECTIONS = [
    REJECTION[1],
    "Unfortunately, we are not able to offer you the position.",
    "Unfortunately we will not be making you an offer of employment.",
    "Unfortunately we are unable to make a verbal offer at this time.",
    "Unfortunately we have decided not to offer you the role.",
    "Unfortunately, we do not feel we can offer you the role.",
    "We regret to inform you that we cannot offer you the position.",
    "Unfortunately you have not been selected. We would be happy to offer you feedback.",
    "Unfortunately we went with other candidates. We'd like to offer you some detailed feedback on your interview.",
]
TALENT = "Brightloom Talent <talent@brightloom.com>"
GREENHOUSE = "Brightloom <no-reply@us.greenhouse-mail.io>"  # adds confidence


@pytest.mark.parametrize("sender", [TALENT, GREENHOUSE], ids=["person", "ats"])
@pytest.mark.parametrize("stage,proposed", [("Applied", "Offer"), ("Interviewing", "Offer"), ("Offer", None)])
@pytest.mark.parametrize("body", OFFER_WITH_BAD_NEWS)
def test_offer_with_bad_news_asks_you(w, body, stage, proposed, sender):
    app_id = brightloom(w, stage=stage)
    sid = w.email("Update", body, sender, days=2)
    w.run()
    t = w.t(sid)
    assert (t["status"], t["label"], t["proposed_stage"]) == ("review", "offer", proposed)
    assert "both an offer and a refusal" in t["reason"]
    assert w.app(app_id)["current_stage"] == stage


@pytest.mark.parametrize("subject", ["Your offer", "Offer letter", "Re: Job offer"])
def test_offer_in_the_subject_with_bad_news_asks_you(w, subject):
    app_id = brightloom(w, stage="Interviewing")
    sid = w.email(subject, BAD_NEWS_AT_OFFER[0], TALENT, days=2)
    w.run()
    assert (w.t(sid)["status"], w.t(sid)["proposed_stage"]) == ("review", "Offer")
    assert w.app(app_id)["current_stage"] == "Interviewing"


@pytest.mark.parametrize("stage", ["Applied", "Interviewing"])
@pytest.mark.parametrize("body", BAD_NEWS_AT_OFFER)
@pytest.mark.parametrize("ai", [None, "rejection"])
def test_refusal_about_terms_asks_you_even_before_an_offer_is_recorded(w, body, stage, ai):
    app_id = brightloom(w, stage=stage)  # say, the offer was made by phone
    if ai:
        ai_says(ai, 0.9)
    sid = w.email("Hello", body, TALENT, days=2)
    w.run()
    assert w.t(sid)["status"] == "review"
    assert "about terms" in w.t(sid)["reason"]
    assert w.app(app_id)["current_stage"] == stage


@pytest.mark.parametrize("paused", [None, "On hold", "Ghosted"])
@pytest.mark.parametrize("body", [*BAD_NEWS_AT_OFFER, REJECTION[1]])
def test_rejection_wording_once_you_have_an_offer_asks_you(w, body, paused):
    app_id = brightloom(w, stage="Offer")
    if paused:
        apps.move(w.conn, app_id, paused, occurred_on=TODAY - timedelta(days=5))
    sid = w.email("Re: next steps", body, TALENT, days=2)
    w.run()
    t = w.t(sid)
    assert (t["status"], t["proposed_stage"]) == ("review", "Rejected")
    assert "you have an offer" in t["reason"]
    assert w.app(app_id)["current_stage"] == (paused or "Offer")


@pytest.mark.parametrize("label", ["offer", "rejection"])
@pytest.mark.parametrize(
    "body",
    [
        SALARY,  # the rules see both
        "We would like to offer you the position, but the salary is fixed.",  # only the AI could call it a rejection
    ],
)
def test_the_ai_cannot_turn_an_offer_into_a_rejection(w, body, label):
    app_id = brightloom(w, stage="Interviewing")
    ai_says(label, 0.9)
    sid = w.email("Hello", body, TALENT, days=2)
    w.run()
    assert w.app(app_id)["current_stage"] != "Rejected"
    if label == "rejection" or body == SALARY:
        assert w.t(sid)["status"] == "review"


@pytest.mark.parametrize("label", ["offer", "rejection"])
def test_a_learned_rule_does_not_settle_an_offer_with_bad_news(w, label):
    app_id = brightloom(w, stage="Interviewing")
    w.triage._remember("talent@brightloom.com", "Update", label, True)
    sid = w.email("Update", SALARY, TALENT, days=2)
    w.run()
    assert w.t(sid)["status"] == "review"
    assert w.app(app_id)["current_stage"] == "Interviewing"


def test_a_learned_rule_does_not_settle_a_refusal_about_terms(w):
    app_id = brightloom(w, stage="Interviewing")
    w.triage._remember("talent@brightloom.com", "Update", "rejection", True)
    sid = w.email("Update", BAD_NEWS_AT_OFFER[0], TALENT, days=2)
    w.run()
    assert (w.t(sid)["status"], w.app(app_id)["current_stage"]) == ("review", "Interviewing")


def test_withdrawn_offer_that_also_recalls_the_offer_still_proposes_rejected(w):
    app_id = brightloom(w, stage="Interviewing")
    body = (
        "We were delighted to offer you the role. Unfortunately we are not able to continue: "
        "your offer has been withdrawn."
    )
    sid = w.email("Update", body, TALENT, days=2)
    w.run()
    assert (w.t(sid)["status"], w.t(sid)["proposed_stage"]) == ("review", "Rejected")
    assert w.app(app_id)["current_stage"] == "Interviewing"


@pytest.mark.parametrize("stage", ["Applied", "Interviewing", "Final round"])
@pytest.mark.parametrize("body", PLAIN_REJECTIONS)
def test_plain_rejection_before_an_offer_is_still_automatic(w, body, stage):
    app_id = brightloom(w, stage=stage)
    sid = w.email("Your application", body, TALENT, days=2)
    w.run()
    assert w.t(sid)["status"] == "auto"
    assert w.app(app_id)["current_stage"] == "Rejected"


def test_offer_with_bad_news_can_be_confirmed_as_the_offer(w):
    app_id = brightloom(w, stage="Interviewing")
    sid = w.email("Update", SALARY, TALENT, days=2)
    w.run()
    [candidate] = w.triage.review_item(sid)["candidates"]
    assert {"to": "Offer", "kind": "forward"} in candidate["allowed_moves"]  # so Review can preselect it
    w.triage.confirm(sid, ReviewDecision(label="offer", application_id=app_id, to_stage="Offer"))
    assert w.app(app_id)["current_stage"] == "Offer"


# ---------- several jobs at one company ----------


@pytest.mark.parametrize("target", [0, 1])
def test_role_picks_between_jobs_at_one_company(w, target):
    roles = ["Data Engineer", "Product Designer"]
    ids = [brightloom(w, role=r) for r in roles]
    sid = w.email(
        "Thank you for applying to Brightloom",
        f"Thank you for your application for the {roles[target]} position at Brightloom.",
        days=2,
    )
    w.run()
    assert (w.t(sid)["status"], w.t(sid)["application_id"]) == ("auto", ids[target])
    assert w.app(ids[target])["current_stage"] == "Acknowledged"
    assert w.app(ids[1 - target])["current_stage"] == "Applied"


def test_role_narrows_the_choice_when_still_ambiguous(w):
    same = {brightloom(w, role="Data Engineer"), brightloom(w, role="Data Engineer")}
    brightloom(w, role="Product Designer")
    sid = w.email(
        "Thank you for applying to Brightloom",
        "Thank you for your application for the Data Engineer position at Brightloom.",
        days=2,
    )
    w.run()
    assert w.t(sid)["status"] == "review"
    assert set(json.loads(w.t(sid)["candidates_json"])) == same


@pytest.mark.parametrize("role_text", ["", " for the Office Manager position at Brightloom"])
def test_no_matching_role_offers_every_job_at_the_company(w, role_text):
    ids = {brightloom(w, role="Data Engineer"), brightloom(w, role="Product Designer")}
    sid = w.email("Thank you for applying to Brightloom", f"Thank you for your application{role_text}.", days=2)
    w.run()
    assert w.t(sid)["status"] == "review"
    assert set(json.loads(w.t(sid)["candidates_json"])) == ids


# ---------- rules vs. local AI ----------

# The rules alone read this as an interview invite at 0.78: just short of filing it without asking.
LIKELY_INVITE = ("Hello", "Could you share your availability?", "Brightloom Talent <talent@brightloom.com>")


def ai_says(label, confidence):
    FakeOllama.answers["Hello"] = {
        "label": label, "confidence": confidence, "company": None, "role_title": None, "reason": "test",
    }  # fmt: skip


@pytest.mark.parametrize(
    "label,confidence,kept_label,kept_confidence",
    [
        ("rejection", 0.9, "rejection", 0.79),  # the AI is surer, but must not reject on its own
        ("rejection", 0.6, "interview_invite", 0.78),  # the rules are surer
        ("other", 0.9, "other", 0.79),  # must not be silently ignored either
    ],
)
def test_rules_and_ai_disagree_asks_you(w, label, confidence, kept_label, kept_confidence):
    app_id = brightloom(w)
    ai_says(label, confidence)
    sid = w.email(*LIKELY_INVITE, days=2)
    w.run()
    t = w.t(sid)
    assert (t["status"], t["label"]) == ("review", kept_label)
    assert t["confidence"] == pytest.approx(kept_confidence)
    assert "the rules read it as interview invite (78%)" in t["reason"]
    assert f"the local AI as {LABEL_TEXT[label].lower()} ({round(confidence * 100)}%)" in t["reason"]
    assert w.app(app_id)["current_stage"] == "Applied"


@pytest.mark.parametrize("confidence,combined", [(0.6, 0.88), (0.9, 0.95)])  # +0.1, capped at 0.95
def test_rules_and_ai_agree_files_it(w, confidence, combined):
    app_id = brightloom(w)
    ai_says("interview_invite", confidence)
    sid = w.email(*LIKELY_INVITE, days=2)
    w.run()
    t = w.t(sid)
    assert t["status"] == "auto" and "the rules agree" in t["reason"]
    assert t["confidence"] == pytest.approx(combined)
    assert w.app(app_id)["current_stage"] == "Screening"


def test_weak_agreement_still_asks_you(w):
    brightloom(w)
    ai_says("feedback", 0.55)
    sid = w.email("Hello", "Some interview feedback for you.", "Brightloom Talent <talent@brightloom.com>", days=2)
    w.run()
    assert w.t(sid)["status"] == "review"
    assert w.t(sid)["confidence"] == pytest.approx(0.7)


def test_confident_rules_never_ask_the_ai(w):
    brightloom(w)
    w.email(*OFFER, days=2)
    w.run()
    assert FakeOllama.calls == 0


# ---------- review queue ----------


def test_confirm_and_learn(w):
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Pinecrest Media", role_title="Analyst", channel="company_site", stage_on=TODAY - timedelta(days=30)
        ),
    )
    FakeOllama.up = False
    sid = w.email("A question", "Hi! Can we find 30 minutes next week?", "Sam Lee <sam@pinecrest.com>", days=6)
    w.run()
    assert w.t(sid)["status"] == "review"
    w.triage.confirm(
        sid,
        ReviewDecision(
            label="interview_invite",
            application_id=app_id,
            to_stage="Screening",
            remember=True,
        ),
        today=TODAY,
    )
    t = w.t(sid)
    assert (t["status"], t["method"], t["application_id"]) == ("confirmed", "you", app_id)
    assert w.app(app_id)["current_stage"] == "Screening"
    ev = w.conn.execute("SELECT * FROM stage_event WHERE source_item_id = ?", (sid,)).fetchone()
    assert ev["user_verified"] == 1 and ev["source"] == "email"

    # A similar email from the same sender later is handled without asking.
    later = w.email("A question again", "Can we find another 30 minutes?", "Sam Lee <sam@pinecrest.com>", days=2)
    w.run()
    t = w.t(later)
    assert t["method"] == "learned" and t["status"] == "auto"
    assert w.app(app_id)["current_stage"] == "Interviewing"


def test_confirm_new_application_and_not_job_related(w):
    FakeOllama.up = False
    sid = w.email("Hello from Northbridge", "Let's talk", "Mark Jensen <mark@northbridgetalent.com>", days=4)
    junk = w.email("Lunch?", "Pizza on Friday?", "Mark Jensen <mark@northbridgetalent.com>", days=3)
    w.run()
    w.triage.confirm(
        sid,
        ReviewDecision(
            label="recruiter_outreach",
            to_stage="Approached",
            new_application=ApplicationCreate(
                company=None,
                client_disclosed=False,
                role_title="Analytics Lead",
                channel="recruiter",
                recruiter_name="Mark Jensen",
                recruiter_type="agency",
                recruiter_organisation="Northbridge",
            ),
        ),
        today=TODAY,
    )
    [a] = w.apps()
    assert a["current_stage"] == "Approached" and a["company_disclosed"] is False
    w.triage.confirm(junk, ReviewDecision(label="other"), today=TODAY)
    assert w.t(junk)["status"] == "ignored"
    assert [i["id"] for i in w.triage.review_items()] == []


def test_send_to_review_undoes_automatic_move(w):
    w.email(*RECEIPT, days=20, thread="t1")
    rej = w.email(*REJECTION, days=5, thread="t1")
    w.run()
    [a] = w.apps()
    assert a["current_stage"] == "Rejected"
    item = w.triage.send_to_review(rej)
    assert item["status"] == "review" and "undone" in item["reason"]
    assert w.app(a["id"])["current_stage"] == "Acknowledged"


def test_teaching_a_rule_reprocesses_queue(w):
    FakeOllama.up = False
    a = w.email("Ping", "hello", "Recruiter Bot <bot@agency.com>", days=5)
    b = w.email("Ping 2", "hello again", "Recruiter Bot <bot@agency.com>", days=4)
    w.run()
    w.triage.confirm(a, ReviewDecision(label="other", remember=True, remember_whole_sender=True), today=TODAY)
    w.run()
    assert w.t(b)["status"] == "ignored" and w.t(b)["method"] == "learned"


# ---------- API ----------


@pytest.fixture
def api(paths, memory_keyring):
    app = create_app(paths, TOKEN, background_sync=False, ollama_factory=FakeOllama)
    with TestClient(app) as c:
        c.headers["Authorization"] = f"Bearer {TOKEN}"
        c.core = app.state.core
        yield c


def test_api_review_flow(api, paths):
    w = World(paths)
    FakeOllama.up = False
    sid = w.email("A question", "Hi! Can we find 30 minutes next week?", "Sam Lee <sam@pinecrest.com>", days=6)
    w.triage.close()
    api.core.triage.run()
    s = api.get("/api/triage/status").json()
    assert s["counts"]["review"] == 1 and s["unprocessed"] == 0
    [item] = api.get("/api/review").json()["items"]
    assert item["id"] == sid and item["subject"] == "A question"
    detail = api.get(f"/api/review/{sid}").json()
    assert "30 minutes" in detail["body_text"] and detail["candidates"] == []
    bad = api.post(f"/api/review/{sid}/confirm", json={"label": "interview_invite"})
    assert bad.status_code == 422
    ok = api.post(
        f"/api/review/{sid}/confirm",
        json={
            "label": "interview_invite",
            "to_stage": "Screening",
            "new_application": {"company": "Pinecrest Media", "role_title": "Analyst", "channel": "company_site"},
        },
    )
    assert ok.status_code == 200 and ok.json()["counts"]["confirmed"] == 1
    [a] = api.get("/api/applications").json()["applications"]
    assert a["current_stage"] == "Screening"
    assert api.post(f"/api/emails/{sid}/send-to-review").json()["status"] == "review"
    assert api.get("/api/review/nope").status_code == 404


def test_api_local_ai_settings(api):
    assert api.get("/api/settings/local-ai").json()["model"] == "llama3.1:8b"
    assert (
        api.put(
            "/api/settings/local-ai", json={"enabled": True, "model": "qwen2.5:7b", "url": "http://evil.example:11434"}
        ).status_code
        == 422
    )
    r = api.put(
        "/api/settings/local-ai", json={"enabled": False, "model": "qwen2.5:7b", "url": "http://127.0.0.1:11434"}
    )
    assert r.status_code == 200 and api.get("/api/settings/local-ai").json()["enabled"] is False
    assert api.post("/api/settings/local-ai/test").json()["available"] is True


def test_gmail_sync_triggers_processing(paths, memory_keyring):
    from offerseer_core.gmail_sync import GmailService
    from tests.test_gmail import PASSWORD, FakeGmail

    gmail = FakeGmail()
    gmail.add(1, "Thank you for applying")
    called = []
    w = World(paths)
    svc = GmailService(paths, w.device_id, gmail.client, on_new_emails=lambda: called.append(1))
    try:
        svc.connect("your.name@gmail.com", PASSWORD)
        svc.start_import()
        assert svc.sync() == {"new": 1} and called == [1]
        assert svc.sync() == {"new": 0} and called == [1]  # nothing new: no processing
    finally:
        svc.close()
        w.triage.close()


def test_sqlite_schema_has_triage(paths):
    conn = sqlite3.connect(paths.ensure().db_path)
    migrate(connect(paths.db_path))
    cols = [r[1] for r in conn.execute("PRAGMA table_info(email)")]
    assert "body_text" in cols


# ---------- follow-ups ----------


@pytest.mark.parametrize(
    "subject,body",
    [
        (
            "Reminder: complete your assessment",
            "Just a friendly reminder to complete your online assessment by Friday.",
        ),
        ("Action required", "Could you please send us a copy of your right to work documents?"),
        ("Following up", "I'm following up on my previous email - are you still interested in the role?"),
        ("References", "Please provide two references at your earliest convenience."),
    ],
)
def test_follow_up_rules(subject, body):
    c = classify_rules(subject, body, "Brightloom Recruiting", "jobs@brightloom.com")
    assert c.label == "follow_up" and c.confidence >= 0.8


def test_follow_up_does_not_beat_invites_or_rejections():
    invite = "We'd like to invite you to an interview. Please share your availability."
    assert classify_rules("Next steps", invite, "Talent", "t@acme.com").label == "interview_invite"
    rejection = "Unfortunately we will not be moving forward. Please let us know if you have questions."
    assert classify_rules("Update", rejection, "Talent", "t@acme.com").label == "rejection"


def test_follow_up_attaches_without_moving_and_resets_ghosting(w):
    app_id = apps.create_application(
        w.conn,
        ApplicationCreate(
            company="Brightloom", role_title="Analyst", channel="referral", stage_on=TODAY - timedelta(days=25)
        ),
    )
    sid = w.email(
        "Reminder: complete your assessment",
        "Just a friendly reminder to complete your online assessment.",
        "Brightloom Recruiting <jobs@brightloom.com>",
        days=3,
    )
    w.run()
    t = w.t(sid)
    assert (t["status"], t["label"], t["application_id"], t["stage_event_id"]) == ("auto", "follow_up", app_id, None)
    assert w.app(app_id)["current_stage"] == "Applied"
    assert apps.run_ghost_timer(w.conn) == 0  # they wrote 3 days ago


def test_upgrade_resorts_review_queue_keeps_your_decisions(paths):
    """Migration 0005: undecided review items are sorted again; confirmed ones stay."""
    from offerseer_core.db import available_migrations

    conn = connect(paths.ensure().db_path)
    conn.execute(
        "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    for version, name, sql in available_migrations():
        if version == 5:
            break
        conn.executescript(sql)
        conn.execute("INSERT INTO schema_migrations VALUES (?, ?, ?)", (version, name, utcnow()))
    world_ids = []
    for i, (status, method) in enumerate([("review", "rule"), ("confirmed", "you"), ("review", "you")]):
        sid = f"s{i}"
        conn.execute("INSERT INTO source_item VALUES (?, 'email', ?, ?, ?)", (sid, sid, "0" * 64, utcnow()))
        conn.execute(
            "INSERT INTO email_triage (source_item_id, status, method, label, processed_at, updated_at) "
            "VALUES (?, ?, ?, 'other', ?, ?)",
            (sid, status, method, utcnow(), utcnow()),
        )
        world_ids.append(sid)
    assert migrate(conn)[0] == "0005_follow_up.sql"
    left = [r[0] for r in conn.execute("SELECT source_item_id FROM email_triage ORDER BY 1")]
    assert left == ["s1", "s2"]
    conn.execute(
        "INSERT INTO email_triage (source_item_id, status, label, processed_at, updated_at) "
        "VALUES ('s0', 'auto', 'follow_up', 'x', 'x')"
    )
