"""Emails -> applications (DESIGN.md 3.3: parse, classify, resolve).

For each new email, oldest first:
1. Parse the original into readable text.
2. Classify: rules you taught (learned_rule) -> built-in rules -> local AI (compute device only).
3. Resolve the application: same Gmail thread -> company (and role) match -> create a new one
   (a receipt creates it in Acknowledged, recruiter outreach in Approached).
4. Apply: stages only ever move forward automatically. Anything uncertain — low confidence, several
   matching applications, reopening a closed or paused application, a rejection after you accepted —
   goes to the review queue.

Every automatic decision can be sent back to the review queue; your decisions there can become rules.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, field_validator

from . import applications as apps
from . import stages as st
from .applications import tx
from .blobs import BlobStore
from .classify import LABEL_TEXT, LABELS, Classification, classify_rules, subject_key
from .config import Paths
from .db import connect, utcnow
from .device import get_device
from .email_parse import parse
from .ids import new_ulid
from .llm import SETTINGS_KEY, LocalAISettings, LocalAIUnavailable, Ollama
from .schemas import ApplicationCreate

log = logging.getLogger(__name__)

AUTO_THRESHOLD = 0.8  # below this, ask you
LEARNED_CONFIDENCE = 0.97
EMAIL_DECIDED = ("auto", "confirmed")


class TriageError(ValueError):
    pass


# ------------------------------------------------------------------ settings


def get_local_ai(conn: sqlite3.Connection) -> LocalAISettings:
    row = conn.execute("SELECT value FROM setting WHERE key = ?", (SETTINGS_KEY,)).fetchone()
    return LocalAISettings.model_validate_json(row[0]) if row else LocalAISettings()


def set_local_ai(conn: sqlite3.Connection, settings: LocalAISettings) -> None:
    conn.execute(
        "INSERT INTO setting (key, value, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (SETTINGS_KEY, settings.model_dump_json(), utcnow()),
    )


# ------------------------------------------------------------------ decisions


def target_stage(label: str, current: str, closed_from: str | None) -> tuple[str | None, str | None]:
    """(stage the email moves the application to, or None; reason it needs you, or None)."""
    rank = st.RANK.get(current)
    active = current in st.ACTIVE or current in st.START
    if label == "application_received":
        if current in ("Saved", "Approached", "Applied"):
            return "Acknowledged", None
        return None, None
    if label == "interview_invite":
        if not active:
            return (
                "Screening" if (st.RANK.get(closed_from or "", 0) < st.RANK["Screening"]) else "Interviewing",
                f"it would reopen an application that is {current}",
            )
        if rank is not None and rank < st.RANK["Screening"]:
            return "Screening", None
        if current == "Screening":
            return "Interviewing", None
        return None, None  # another round: stays where it is
    if label == "offer":
        if not active:
            return "Offer", f"it would reopen an application that is {current}"
        return ("Offer", None) if rank is not None and rank < st.RANK["Offer"] else (None, None)
    if label == "rejection":
        if current == "Accepted":
            return "Rejected", "it's a rejection of an application you accepted (offer withdrawn?)"
        if current == "Offer" or (current in st.PAUSED and closed_from == "Offer"):
            return "Rejected", "it reads as a rejection, but you have an offer (withdrawn, or just about its terms?)"
        if current == "Rejected" or (current in st.CLOSED):
            return None, None
        if st.is_allowed(current, closed_from, "Rejected"):
            return "Rejected", None
        return "Rejected", f"the application is {current}"
    return None, None


def _company_matches(conn: sqlite3.Connection, company: str | None) -> list[sqlite3.Row]:
    """Applications at this company, including other spellings you merged (company_alias)."""
    if not company:
        return []
    rows = conn.execute(
        "SELECT a.id, a.role_title, a.current_stage, a.closed_from_stage, a.created_at, a.company_id, "
        "c.name AS company FROM application a JOIN company c ON c.id = a.company_id"
    ).fetchall()
    aliases = apps._aliases(conn)
    return [r for r in rows if apps.companies_match(conn, r["company_id"], r["company"], company, aliases)]


def candidates_for(conn: sqlite3.Connection, c: Classification, thread_id: str | None) -> tuple[list[str], str]:
    """Applications this email could belong to, best first, and how they were found."""
    if thread_id:
        row = conn.execute(
            "SELECT t.application_id FROM email_triage t JOIN email m ON m.source_item_id = t.source_item_id "
            "WHERE m.gm_thrid = ? AND t.application_id IS NOT NULL AND t.status IN ('auto', 'confirmed') "
            "ORDER BY m.sent_at DESC LIMIT 1",
            (thread_id,),
        ).fetchone()
        if row:
            return [row[0]], "same Gmail thread"
    matches = _company_matches(conn, c.company)
    if c.role_title and len(matches) > 1:
        by_role = [r for r in matches if apps.similar(r["role_title"], c.role_title) >= apps.SAME_ROLE]
        if by_role:
            matches = by_role
    # Prefer live applications over closed ones.
    matches.sort(key=lambda r: (r["current_stage"] in st.CLOSED, r["created_at"]), reverse=False)
    return [r["id"] for r in matches], "company" + (" and role" if c.role_title else "")


@dataclass
class Plan:
    status: str  # auto | review | ignored
    reason: str
    application_id: str | None = None
    candidates: list[str] = field(default_factory=list)
    proposed_stage: str | None = None
    create: ApplicationCreate | None = None


def plan_for(conn: sqlite3.Connection, c: Classification, thread_id: str | None, sender: str | None) -> Plan:
    """What to do with an email, without doing it."""
    if c.label == "other":
        if c.confidence >= AUTO_THRESHOLD:
            return Plan("ignored", c.reason)
        return Plan("review", f"{c.reason}; it may still be job-related")

    ids, how = candidates_for(conn, c, thread_id)
    sure = c.confidence >= AUTO_THRESHOLD
    unsure_why = None if sure else f"{c.reason} ({round(c.confidence * 100)}% sure)"

    if len(ids) > 1:
        return Plan(
            "review",
            f"{len(ids)} applications match the {how}" + (f"; {unsure_why}" if unsure_why else ""),
            candidates=ids,
        )

    if not ids:
        if c.label in ("application_received", "recruiter_outreach"):
            if not c.company and c.label == "application_received":
                return Plan("review", "couldn't tell which company it's from")
            stage = "Acknowledged" if c.label == "application_received" else "Approached"
            data = ApplicationCreate(
                company=c.company,
                role_title=c.role_title or "Unknown role",
                channel="recruiter"
                if c.label == "recruiter_outreach"
                else ("job_board" if c.job_board else "company_site"),
                job_board=c.job_board,
                recruiter_name=sender if c.label == "recruiter_outreach" else None,
                client_disclosed=bool(c.company),
                stage=stage,
            )
            if unsure_why:
                return Plan("review", unsure_why, proposed_stage=stage, create=data)
            return Plan("auto", f"{c.reason}; new application", proposed_stage=stage, create=data)
        if c.label in ("scheduling", "follow_up", "feedback"):
            return Plan(
                "review",
                f"{LABEL_TEXT[c.label]} email, but no matching application"
                + (f" for {c.company}" if c.company else ""),
            )
        return Plan(
            "review",
            f"no matching application{f' for {c.company}' if c.company else ''}",
            proposed_stage=_first_stage(c.label),
        )

    app_id = ids[0]
    app = conn.execute("SELECT current_stage, closed_from_stage FROM application WHERE id = ?", (app_id,)).fetchone()
    stage, needs_you = target_stage(c.label, app["current_stage"], app["closed_from_stage"])
    if needs_you:
        return Plan("review", needs_you, application_id=app_id, candidates=ids, proposed_stage=stage)
    if c.mixed_offer:
        why = f"it has both an offer and a refusal; {c.reason}"
        return Plan("review", why, application_id=app_id, candidates=ids, proposed_stage=stage)
    if c.label == "rejection" and c.terms_refusal:
        why = f"the refusal may be about terms (salary, dates), not about you; {c.reason}"
        return Plan("review", why, application_id=app_id, candidates=ids, proposed_stage=stage)
    if unsure_why:
        return Plan("review", unsure_why, application_id=app_id, candidates=ids, proposed_stage=stage)
    return Plan("auto", f"{c.reason}; matched by {how}", application_id=app_id, candidates=ids, proposed_stage=stage)


def _first_stage(label: str) -> str | None:
    return {
        "application_received": "Acknowledged",
        "interview_invite": "Screening",
        "offer": "Offer",
        "rejection": "Rejected",
        "recruiter_outreach": "Approached",
    }.get(label)


def _day_of(sent_at: str | None, today: date) -> date:
    return min(apps.local_day(sent_at) or today, today)


def apply_move(
    conn: sqlite3.Connection,
    app_id: str,
    stage: str,
    day: date,
    sid: str,
    confidence: float | None,
    *,
    verified: bool,
    allow_any: bool = False,
    today: date | None = None,
) -> str | None:
    """Move for an email. An email older than the latest stage change doesn't move anything, except that
    it overrides the ghosting timer (a reply means they didn't ghost you)."""
    today = today or date.today()
    events = apps._events(conn, app_id)
    last = events[-1]
    if day < apps._day(last["occurred_at"]):
        if last["source"] == "timer":
            with tx(conn):
                conn.execute("UPDATE stage_event SET superseded = 1 WHERE id = ?", (last["id"],))
                apps._recompute(conn, app_id)
            return apply_move(
                conn, app_id, stage, day, sid, confidence, verified=verified, allow_any=allow_any, today=today
            )
        return None
    current = conn.execute("SELECT current_stage FROM application WHERE id = ?", (app_id,)).fetchone()[0]
    if current == stage:
        return None
    return apps.move(
        conn,
        app_id,
        stage,
        occurred_on=day,
        source="email",
        source_item_id=sid,
        confidence=confidence,
        user_verified=verified,
        allow_any=allow_any,
        today=today,
    )


def _save(conn: sqlite3.Connection, sid: str, c: Classification | None, status: str, reason: str, **extra) -> None:
    now = utcnow()
    values = {
        "source_item_id": sid,
        "status": status,
        "reason": reason,
        "processed_at": now,
        "updated_at": now,
        **(
            {
                "label": c.label,
                "confidence": c.confidence,
                "method": c.method,
                "company": c.company,
                "role_title": c.role_title,
                "ats": c.ats,
            }
            if c
            else {}
        ),
        **extra,
    }
    cols = ", ".join(values)
    updates = ", ".join(f"{k} = excluded.{k}" for k in values if k not in ("source_item_id", "processed_at"))
    conn.execute(
        f"INSERT INTO email_triage ({cols}) VALUES ({', '.join('?' * len(values))}) "  # noqa: S608 - fixed columns
        f"ON CONFLICT (source_item_id) DO UPDATE SET {updates}",
        tuple(values.values()),
    )


# ------------------------------------------------------------------ the processor


class Triage:
    def __init__(self, paths: Paths, device_id: str, ollama_factory=Ollama):
        self.device_id = device_id
        self.blobs = BlobStore(paths.blobs_dir)
        self.conn = connect(paths.db_path)
        self.lock = threading.Lock()  # guards self.conn
        self.run_lock = threading.Lock()
        self.ollama_factory = ollama_factory
        self.progress = {"running": False, "total": 0, "done": 0}
        self.generation = 0  # bumps whenever applications may have changed (the UI reloads)
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---- classification

    def _learned(self, sender: str | None, subject: str | None) -> Classification | None:
        """A rule you taught for this sender: for any subject, or for subjects containing the rule's words."""
        if not sender:
            return None
        words = set(subject_key(subject).split())
        with self.lock:
            rules = self.conn.execute(
                "SELECT id, label, subject_key FROM learned_rule WHERE sender = ? ORDER BY length(subject_key) DESC",
                (sender.lower(),),
            ).fetchall()
            row = next((r for r in rules if set(r["subject_key"].split()) <= words), None)
            if row:
                self.conn.execute("UPDATE learned_rule SET hits = hits + 1 WHERE id = ?", (row["id"],))
        if not row:
            return None
        scope = f'"{row["subject_key"]}" emails' if row["subject_key"] else "emails"
        return Classification(
            row["label"],
            LEARNED_CONFIDENCE,
            "learned",
            f"you taught OfferSeer: {scope} from {sender} are {LABEL_TEXT[row['label']].lower()}",
        )

    def _ai(self, ai_state: dict) -> Ollama | None:
        """The local AI, if this device should and can use it (else ai_state["why_not"] says why)."""
        with self.lock:
            settings = get_local_ai(self.conn)
            profile = get_device(self.conn, self.device_id)["profile"]
        if not settings.enabled:
            ai_state["why_not"] = "local AI is turned off in Settings"
            return None
        if profile != "compute":
            ai_state["why_not"] = "this is a light device, so local AI doesn't run here"
            return None
        ai = self.ollama_factory(settings)
        check = ai.check()
        if not check["available"]:
            ai_state["down"] = ai_state["why_not"] = f"local AI unavailable: {check['error']}"
        return ai

    def classify(
        self, m: sqlite3.Row, text: str, bulk: bool, has_calendar: bool, ai: Ollama | None, ai_state: dict
    ) -> Classification:
        rules = classify_rules(m["subject"], text, m["from_name"], m["from_addr"], bulk=bulk, has_calendar=has_calendar)
        learned = self._learned(m["from_addr"], m["subject"])
        if learned:
            learned.company, learned.role_title, learned.ats = rules.company, rules.role_title, rules.ats
            learned.job_board = rules.job_board
            learned.offer_wording, learned.refusal_wording = rules.offer_wording, rules.refusal_wording
            learned.terms_refusal = rules.terms_refusal
            return learned
        if rules.confidence >= AUTO_THRESHOLD:
            return rules
        if ai is None or "down" in ai_state:
            rules.reason += f"; {ai_state.get('why_not', 'local AI not used')}"
            return rules
        try:
            out = ai.classify(m["subject"], f"{m['from_name'] or ''} <{m['from_addr'] or ''}>", text)
        except LocalAIUnavailable as e:
            ai_state["down"] = ai_state["why_not"] = f"local AI unavailable ({e})"
            rules.reason += f"; {ai_state['why_not']}"
            return rules
        out.company = out.company or rules.company
        out.role_title = out.role_title or rules.role_title
        out.ats, out.job_board = rules.ats, rules.job_board
        out.offer_wording, out.refusal_wording = rules.offer_wording, rules.refusal_wording
        if out.label != rules.label and rules.confidence >= 0.5:
            # They disagree: ask you, showing both opinions.
            best = out if out.confidence > rules.confidence else rules
            best.reason = (
                f"the rules read it as {LABEL_TEXT[rules.label].lower()} ({round(rules.confidence * 100)}%), "
                f"the local AI as {LABEL_TEXT[out.label].lower()} ({round(out.confidence * 100)}%)"
            )
            best.confidence = min(best.confidence, AUTO_THRESHOLD - 0.01)  # after the reason, which quotes it
            return best
        if out.label == rules.label and rules.confidence >= 0.5:
            out.confidence = min(0.95, max(out.confidence, rules.confidence) + 0.1)  # both agree
            out.reason += " (the rules agree)"
        return out

    # ---- one email

    def _text(self, m: sqlite3.Row) -> tuple[str, bool, bool]:
        try:
            parsed = parse(self.blobs.get(m["blob_hash"]))
        except (OSError, ValueError) as e:
            log.warning("can't read email %s: %s", m["source_item_id"], e)
            return m["body_text"] or "", False, False
        return parsed.text, parsed.bulk, parsed.has_calendar

    def process_one(self, m: sqlite3.Row, ai: Ollama | None, ai_state: dict, today: date) -> str:
        sid = m["source_item_id"]
        text, bulk, has_calendar = self._text(m)
        with self.lock:
            self.conn.execute("UPDATE email SET body_text = ? WHERE source_item_id = ?", (text, sid))
        c = self.classify(m, text, bulk, has_calendar, ai, ai_state)

        with self.lock:
            plan = plan_for(self.conn, c, m["gm_thrid"], m["from_name"] or m["from_addr"])
            return self._execute(sid, m, c, plan, today)

    def _execute(self, sid: str, m: sqlite3.Row, c: Classification, plan: Plan, today: date) -> str:
        conn = self.conn
        day = _day_of(m["sent_at"], today)
        common = {"candidates_json": json.dumps(plan.candidates), "proposed_stage": plan.proposed_stage}
        if plan.status != "auto":
            _save(conn, sid, c, plan.status, plan.reason, application_id=plan.application_id, **common)
            return plan.status
        event_id = None
        try:
            if plan.create is not None:
                data = plan.create.model_copy(
                    update={"applied_on": day if plan.create.stage != "Approached" else None, "stage_on": day}
                )
                app_id = apps.create_application(
                    conn,
                    data,
                    source="email",
                    today=today,
                    source_item_id=sid,
                    confidence=c.confidence,
                    user_verified=False,
                )
                event_id = conn.execute("SELECT id FROM stage_event WHERE source_item_id = ?", (sid,)).fetchone()[0]
            else:
                app_id = plan.application_id
                if plan.proposed_stage:
                    event_id = apply_move(
                        conn, app_id, plan.proposed_stage, day, sid, c.confidence, verified=False, today=today
                    )
        except apps.InvalidMove as e:
            _save(
                conn,
                sid,
                c,
                "review",
                f"couldn't apply automatically: {e}",
                application_id=plan.application_id,
                **common,
            )
            return "review"
        _save(conn, sid, c, "auto", plan.reason, application_id=app_id, stage_event_id=event_id, **common)
        self.generation += 1
        return "auto"

    # ---- batches

    def pending(self) -> list[sqlite3.Row]:
        """Emails not processed yet, oldest first (so stages move in the order things happened)."""
        with self.lock:
            return self.conn.execute(
                "SELECT m.*, s.blob_hash FROM email m JOIN source_item s ON s.id = m.source_item_id "
                "LEFT JOIN email_triage t ON t.source_item_id = m.source_item_id "
                "WHERE t.source_item_id IS NULL ORDER BY m.sent_at, m.source_item_id"
            ).fetchall()

    def run(self, today: date | None = None) -> dict:
        """Process every email not processed yet."""
        if not self.run_lock.acquire(blocking=False):
            return {"skipped": "already running"}
        try:
            today = today or date.today()
            ai_state: dict = {}
            ai = self._ai(ai_state)
            todo = self.pending()
            counts = {"auto": 0, "review": 0, "ignored": 0}
            self.progress.update(running=True, total=len(todo), done=0)
            for i, m in enumerate(todo):
                try:
                    counts[self.process_one(m, ai, ai_state, today)] += 1
                except Exception:  # one bad email mustn't stop the rest
                    log.exception("processing email %s failed", m["source_item_id"])
                    with self.lock:
                        _save(self.conn, m["source_item_id"], None, "review", "OfferSeer couldn't process this email")
                    counts["review"] += 1
                self.progress["done"] = i + 1
            if todo:
                self.generation += 1
            return counts
        finally:
            self.progress.update(running=False)
            self.run_lock.release()

    # ---- review queue

    def status(self) -> dict:
        with self.lock:
            counts = dict(self.conn.execute("SELECT status, count(*) FROM email_triage GROUP BY status").fetchall())
            unprocessed = self.conn.execute(
                "SELECT count(*) FROM email m LEFT JOIN email_triage t ON t.source_item_id = m.source_item_id "
                "WHERE t.source_item_id IS NULL"
            ).fetchone()[0]
            settings = get_local_ai(self.conn)
            profile = get_device(self.conn, self.device_id)["profile"]
        return {
            "counts": {k: counts.get(k, 0) for k in ("auto", "review", "confirmed", "ignored", "waiting")},
            "unprocessed": unprocessed,
            "progress": dict(self.progress),
            "generation": self.generation,
            "local_ai": {
                "enabled": settings.enabled,
                "model": settings.model,
                "profile": profile,
                "used": settings.enabled and profile == "compute",
            },
        }

    def review_items(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT t.*, m.subject, m.from_name, m.from_addr, m.sent_at FROM email_triage t "
                "JOIN email m ON m.source_item_id = t.source_item_id WHERE t.status = 'review' ORDER BY m.sent_at DESC"
            ).fetchall()
        return [
            {
                "id": r["source_item_id"],
                "subject": r["subject"],
                "from_name": r["from_name"],
                "from_addr": r["from_addr"],
                "sent_at": r["sent_at"],
                "label": r["label"],
                "confidence": r["confidence"],
                "reason": r["reason"],
                "company": r["company"],
                "candidate_count": len(json.loads(r["candidates_json"] or "[]")),
                "ats": r["ats"],
            }
            for r in rows
        ]

    def review_item(self, sid: str) -> dict:
        with self.lock:
            r = self.conn.execute(
                "SELECT t.*, m.subject, m.from_name, m.from_addr, m.sent_at, m.body_text, m.gm_msgid, m.account "
                "FROM email_triage t JOIN email m ON m.source_item_id = t.source_item_id WHERE t.source_item_id = ?",
                (sid,),
            ).fetchone()
            if r is None:
                raise apps.NotFound(sid)
            ids = json.loads(r["candidates_json"] or "[]")
            if r["application_id"] and r["application_id"] not in ids:
                ids.insert(0, r["application_id"])
            candidates = []
            for app_id in ids:
                try:
                    a = apps.get_application(self.conn, app_id)
                except apps.NotFound:
                    continue
                candidates.append(
                    {
                        "id": a["id"],
                        "company": a["company"],
                        "role_title": a["role_title"],
                        "current_stage": a["current_stage"],
                        "allowed_moves": a["allowed_moves"],
                    }
                )
        return {
            "id": sid,
            "subject": r["subject"],
            "from_name": r["from_name"],
            "from_addr": r["from_addr"],
            "sent_at": r["sent_at"],
            "body_text": r["body_text"],
            "status": r["status"],
            "label": r["label"],
            "confidence": r["confidence"],
            "method": r["method"],
            "reason": r["reason"],
            "company": r["company"],
            "role_title": r["role_title"],
            "ats": r["ats"],
            "application_id": r["application_id"],
            "proposed_stage": r["proposed_stage"],
            "candidates": candidates,
            "gmail_url": apps.gmail_url(r["account"], r["gm_msgid"]),
        }

    def _remember(self, sender: str | None, subject: str | None, label: str, whole_sender: bool) -> None:
        if not sender:
            return
        key = "" if whole_sender else subject_key(subject)
        self.conn.execute(
            "INSERT INTO learned_rule (id, sender, subject_key, label, created_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (sender, subject_key) DO UPDATE SET label = excluded.label",
            (new_ulid(), sender.lower(), key, label, utcnow()),
        )

    def confirm(self, sid: str, d: ReviewDecision, today: date | None = None) -> dict:
        today = today or date.today()
        with self.lock:
            conn = self.conn
            m = conn.execute(
                "SELECT m.*, t.status FROM email m JOIN email_triage t ON t.source_item_id = m.source_item_id "
                "WHERE m.source_item_id = ?",
                (sid,),
            ).fetchone()
            if m is None:
                raise apps.NotFound(sid)
            if d.label == "other":
                _save(
                    conn,
                    sid,
                    None,
                    "ignored",
                    "you marked it as not job-related",
                    label="other",
                    method="you",
                    confidence=1.0,
                    application_id=None,
                    stage_event_id=None,
                )
            else:
                day = d.occurred_on or _day_of(m["sent_at"], today)
                event_id = None
                if d.new_application is not None:
                    data = d.new_application.model_copy(update={"stage": d.to_stage or "Applied", "stage_on": day})
                    if data.applied_on is None and data.stage not in ("Saved", "Approached", "Not pursued"):
                        data = data.model_copy(update={"applied_on": day})
                    app_id = apps.create_application(
                        conn, data, source="email", today=today, source_item_id=sid, confidence=1.0, user_verified=True
                    )
                    event_id = conn.execute(
                        "SELECT id FROM stage_event WHERE source_item_id = ? ORDER BY recorded_at DESC", (sid,)
                    ).fetchone()[0]
                elif d.application_id:
                    app_id = d.application_id
                    apps._require(conn, app_id)
                    if d.to_stage:
                        event_id = apply_move(
                            conn, app_id, d.to_stage, day, sid, 1.0, verified=True, allow_any=False, today=today
                        )
                else:
                    raise TriageError("choose an application, or create a new one")
                _save(
                    conn,
                    sid,
                    None,
                    "confirmed",
                    "you confirmed it",
                    label=d.label,
                    method="you",
                    confidence=1.0,
                    application_id=app_id,
                    stage_event_id=event_id,
                    company=None if d.new_application is None else d.new_application.company,
                )
            if d.remember:
                self._remember(m["from_addr"], m["subject"], d.label, d.remember_whole_sender)
            self.generation += 1
        if d.remember:
            self.reapply_rules()
        return self.status()

    def reapply_rules(self) -> None:
        """After you teach a rule, look again at queued emails it covers."""
        with self.lock:
            rows = self.conn.execute(
                "SELECT t.source_item_id FROM email_triage t JOIN email m ON m.source_item_id = t.source_item_id "
                "JOIN learned_rule r ON r.sender = lower(m.from_addr) WHERE t.status IN ('review', 'waiting')"
            ).fetchall()
            for r in rows:
                self.conn.execute("DELETE FROM email_triage WHERE source_item_id = ?", (r[0],))
        if rows:
            self.trigger()

    def send_to_review(self, sid: str) -> dict:
        """'This was wrong': undo the automatic stage change if it's still the latest, and ask you."""
        with self.lock:
            conn = self.conn
            t = conn.execute("SELECT * FROM email_triage WHERE source_item_id = ?", (sid,)).fetchone()
            if t is None:
                raise apps.NotFound(sid)
            undone = False
            if t["stage_event_id"] and t["application_id"]:
                events = apps._events(conn, t["application_id"])
                if len(events) > 1 and events[-1]["id"] == t["stage_event_id"]:
                    with tx(conn):
                        conn.execute("UPDATE stage_event SET superseded = 1 WHERE id = ?", (t["stage_event_id"],))
                        apps._recompute(conn, t["application_id"])
                    undone = True
            reason = "you sent it back for review" + (" (its stage change was undone)" if undone else "")
            conn.execute(
                "UPDATE email_triage SET status = 'review', reason = ?, stage_event_id = CASE WHEN ? THEN NULL "
                "ELSE stage_event_id END, updated_at = ? WHERE source_item_id = ?",
                (reason, undone, utcnow(), sid),
            )
            self.generation += 1
        return self.review_item(sid)

    # ---- scheduler

    def trigger(self) -> None:
        self._wake.set()

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="triage", daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.run()
            except Exception:
                log.exception("email processing failed")
            self._wake.wait(600)
            self._wake.clear()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
            self._thread = None

    def close(self) -> None:
        self.stop()
        with self.lock:
            self.conn.close()


# ------------------------------------------------------------------ request bodies


class ReviewDecision(BaseModel):
    label: str
    application_id: str | None = None
    new_application: ApplicationCreate | None = None
    to_stage: str | None = None
    occurred_on: date | None = None
    remember: bool = False
    remember_whole_sender: bool = False  # all emails from this sender, not just this kind of subject

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        if v not in LABELS:
            raise ValueError(f"unknown type: {v}")
        return v

    @field_validator("to_stage")
    @classmethod
    def _stage(cls, v: str | None) -> str | None:
        if v and not st.is_stage(v):
            raise ValueError(f"unknown stage: {v}")
        return v

    @field_validator("occurred_on")
    @classmethod
    def _past(cls, v: date | None) -> date | None:
        if v and v > date.today():
            raise ValueError("the date can't be in the future")
        return v
