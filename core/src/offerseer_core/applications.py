"""Applications: create, edit, move between stages, notes, the ghosting timer and CSV export.

The application row's current_stage, closed_from_stage and furthest_stage are always recomputed from
its stage_event history (see _recompute), so they can never disagree with the timeline.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from urllib.parse import quote

from . import stages as st
from .db import utcnow
from .ids import new_ulid
from .schemas import ApplicationCreate, ApplicationFields, GhostingSettings

# Stages the ghosting timer watches, and which threshold applies.
GHOST_AFTER_INTERVIEW = ("Screening", "Interviewing", "Final round")
GHOST_AFTER_APPLY = ("Approached", "Applied", "Acknowledged")
GHOSTING_KEY = "ghosting"


class NotFound(LookupError):
    pass


class InvalidMove(ValueError):
    pass


@contextmanager
def tx(conn: sqlite3.Connection) -> Iterator[None]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def name_key(name: str) -> str:
    return " ".join(name.split()).casefold()


def _at(day: date, today: date) -> str:
    """Timestamp for an event on `day`, a day on this computer's calendar. Its date part is always `day`.

    Today: now in UTC, held inside `day` (near midnight, UTC is already or still on another date).
    Any other day: noon.
    """
    if day == today:
        return _within(utcnow(), day)
    return f"{day.isoformat()}T12:00:00.000Z"


def _within(ts: str, day: date) -> str:
    """ts, held inside day."""
    return min(max(ts, f"{day.isoformat()}T00:00:00.000Z"), f"{day.isoformat()}T23:59:59.999Z")


def _day(ts: str) -> date:
    return date.fromisoformat(ts[:10])


def local_day(sent_at: str | None) -> date | None:
    """The day on this computer's calendar of an email's sent_at, which is in UTC."""
    try:
        return datetime.fromisoformat(sent_at or "").astimezone().date()
    except (ValueError, OverflowError, OSError):  # no date, or one the OS can't convert
        return None


# ---------------------------------------------------------------- companies and contacts


def get_or_create_company(conn: sqlite3.Connection, name: str) -> str:
    """The company with this name, or another spelling you merged (company_alias), else a new one."""
    key = name_key(name)
    row = conn.execute("SELECT id FROM company WHERE name_key = ?", (key,)).fetchone()
    if row:
        return row["id"]
    alias = conn.execute("SELECT company_id FROM company_alias WHERE alias_key = ?", (key,)).fetchone()
    if alias:
        return alias["company_id"]
    cid, now = new_ulid(), utcnow()
    conn.execute(
        "INSERT INTO company (id, name, name_key, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (cid, name, name_key(name), now, now),
    )
    return cid


def get_or_create_contact(conn: sqlite3.Connection, kind: str, name: str, organisation: str | None) -> str:
    row = conn.execute(
        "SELECT id, organisation FROM contact WHERE kind = ? AND name_key = ?", (kind, name_key(name))
    ).fetchone()
    now = utcnow()
    if row:
        if organisation and organisation != row["organisation"]:
            conn.execute(
                "UPDATE contact SET organisation = ?, updated_at = ? WHERE id = ?",
                (organisation, now, row["id"]),
            )
        return row["id"]
    cid = new_ulid()
    conn.execute(
        "INSERT INTO contact (id, name, kind, organisation, name_key, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (cid, name, kind, organisation, name_key(name), now, now),
    )
    return cid


def _field_values(conn: sqlite3.Connection, f: ApplicationFields) -> dict:
    undisclosed = f.channel == "recruiter" and f.recruiter_type == "agency" and not f.client_disclosed
    return {
        "company_id": None if undisclosed and not f.company else get_or_create_company(conn, f.company),
        "role_title": f.role_title,
        "location": f.location,
        "work_mode": f.work_mode,
        "job_url": f.job_url,
        "channel": f.channel,
        "job_board": f.job_board if f.channel == "job_board" else None,
        "referrer_contact_id": (
            get_or_create_contact(conn, "referrer", f.referrer_name, None) if f.referrer_name else None
        ),
        "recruiter_contact_id": (
            get_or_create_contact(conn, "recruiter", f.recruiter_name, f.recruiter_organisation)
            if f.channel == "recruiter" and f.recruiter_name
            else None
        ),
        "recruiter_type": f.recruiter_type,
        "client_disclosed": 0 if undisclosed and not f.company else 1,
        "salary_min": f.salary_min,
        "salary_max": f.salary_max,
        "notes": f.notes,
        "applied_on": f.applied_on.isoformat() if f.applied_on else None,
    }


# ---------------------------------------------------------------- create, edit, delete


def create_application(
    conn: sqlite3.Connection,
    data: ApplicationCreate,
    *,
    source: str = "you",
    today: date | None = None,
    source_item_id: str | None = None,
    confidence: float | None = None,
    user_verified: bool | None = None,
) -> str:
    today = today or date.today()
    stage_on = data.stage_on or data.applied_on or today
    if data.applied_on is None and data.stage not in ("Saved", "Approached", "Not pursued"):
        data = data.model_copy(update={"applied_on": stage_on})
    if data.applied_on and stage_on < data.applied_on:
        raise InvalidMove("the stage date is before the date applied")

    app_id, now = new_ulid(), utcnow()
    with tx(conn):
        values = _field_values(conn, data)
        values.update(
            id=app_id, current_stage=data.stage, closed_from_stage=None, furthest_stage="Saved",
            created_at=now, updated_at=now,
        )  # fmt: skip
        cols = ", ".join(values)
        conn.execute(
            f"INSERT INTO application ({cols}) VALUES ({', '.join('?' * len(values))})",  # noqa: S608 - fixed columns
            tuple(values.values()),
        )
        _insert_event(
            conn, app_id, None, data.stage, _at(stage_on, today), source,
            source_item_id=source_item_id, confidence=confidence, user_verified=user_verified,
        )  # fmt: skip
        _recompute(conn, app_id)
    return app_id


def update_application(conn: sqlite3.Connection, app_id: str, data: ApplicationFields) -> None:
    with tx(conn):
        _require(conn, app_id)
        values = _field_values(conn, data)
        values["updated_at"] = utcnow()
        sets = ", ".join(f"{k} = ?" for k in values)
        conn.execute(f"UPDATE application SET {sets} WHERE id = ?", (*values.values(), app_id))  # noqa: S608


def delete_application(conn: sqlite3.Connection, app_id: str) -> None:
    with tx(conn):
        _require(conn, app_id)
        conn.execute("DELETE FROM application WHERE id = ?", (app_id,))


def _require(conn: sqlite3.Connection, app_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM application WHERE id = ?", (app_id,)).fetchone()
    if row is None:
        raise NotFound(app_id)
    return row


# ---------------------------------------------------------------- stage moves


def _insert_event(
    conn: sqlite3.Connection,
    app_id: str,
    from_stage: str | None,
    to_stage: str,
    occurred_at: str,
    source: str,
    *,
    note: str | None = None,
    is_correction: bool = False,
    source_item_id: str | None = None,
    confidence: float | None = None,
    user_verified: bool | None = None,
) -> str:
    event_id = new_ulid()
    verified = (source == "you") if user_verified is None else user_verified
    conn.execute(
        "INSERT INTO stage_event (id, application_id, from_stage, to_stage, occurred_at, recorded_at, source, "
        "source_item_id, confidence, user_verified, is_correction, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            event_id, app_id, from_stage, to_stage, occurred_at, utcnow(), source, source_item_id, confidence,
            1 if verified else 0, 1 if is_correction else 0, note,
        ),
    )  # fmt: skip
    return event_id


def _events(conn: sqlite3.Connection, app_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM stage_event WHERE application_id = ? AND superseded = 0 ORDER BY occurred_at, recorded_at, id",
        (app_id,),
    ).fetchall()


def _recompute(conn: sqlite3.Connection, app_id: str) -> None:
    events = _events(conn, app_id)
    current, closed_from = None, None
    for e in events:
        if current is None:
            # Created straight into a paused/closed stage: assume it had been applied for.
            if e["to_stage"] == "Not pursued":
                closed_from = "Saved"
            elif e["to_stage"] in st.PAUSED or e["to_stage"] in st.REOPENABLE:
                closed_from = "Applied"
        else:
            closed_from = st.closed_from_after(current, closed_from, e["to_stage"])
        current = e["to_stage"]
    conn.execute(
        "UPDATE application SET current_stage = ?, closed_from_stage = ?, furthest_stage = ?, updated_at = ? "
        "WHERE id = ?",
        (current, closed_from, st.furthest([e["to_stage"] for e in events]), utcnow(), app_id),
    )


def move(
    conn: sqlite3.Connection,
    app_id: str,
    to_stage: str,
    *,
    occurred_on: date | None = None,
    note: str | None = None,
    correction: bool = False,
    source: str = "you",
    today: date | None = None,
    source_item_id: str | None = None,
    confidence: float | None = None,
    user_verified: bool | None = None,
    allow_any: bool = False,
) -> str:
    today = today or date.today()
    day = occurred_on or today
    if day > today:
        raise InvalidMove("the date can't be in the future")
    if not st.is_stage(to_stage):
        raise InvalidMove(f"unknown stage: {to_stage}")

    with tx(conn):
        app = _require(conn, app_id)
        current, closed_from = app["current_stage"], app["closed_from_stage"]
        if to_stage == current:
            raise InvalidMove(f"already in {current}")
        events = _events(conn, app_id)

        if correction:
            # Replace the latest move: it was a mistake. The first event can be corrected too.
            conn.execute("UPDATE stage_event SET superseded = 1 WHERE id = ?", (events[-1]["id"],))
            remaining = events[:-1]
            previous = remaining[-1] if remaining else None
        else:
            if not allow_any and not st.is_allowed(current, closed_from, to_stage):
                raise InvalidMove(f"can't move from {current} to {to_stage}")
            previous = events[-1]

        occurred_at = _at(day, today)
        if previous:
            earliest = _day(previous["occurred_at"])
            if day < earliest:
                raise InvalidMove(f"the date can't be before the previous stage change ({earliest.isoformat()})")
            # On the same day it still comes after that change (equal times are ordered by recorded_at).
            occurred_at = max(occurred_at, previous["occurred_at"])

        event_id = _insert_event(
            conn, app_id, current, to_stage, occurred_at, source,
            note=_clean_note(note), is_correction=correction, source_item_id=source_item_id,
            confidence=confidence, user_verified=user_verified,
        )  # fmt: skip
        if app["applied_on"] is None and to_stage in st.RANK and st.RANK[to_stage] >= st.RANK["Applied"]:
            conn.execute("UPDATE application SET applied_on = ? WHERE id = ?", (day.isoformat(), app_id))
        _recompute(conn, app_id)
    return event_id


def _clean_note(note: str | None) -> str | None:
    return (note or "").strip() or None


def add_note(conn: sqlite3.Connection, app_id: str, text: str, occurred_on: date | None = None) -> str:
    today = date.today()
    day = occurred_on or today
    if day > today:
        raise InvalidMove("the date can't be in the future")
    text = text.strip()
    if not text:
        raise InvalidMove("the note is empty")
    nid, now = new_ulid(), utcnow()
    with tx(conn):
        _require(conn, app_id)
        conn.execute(
            "INSERT INTO application_note (id, application_id, occurred_at, text, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (nid, app_id, _at(day, today), text, now, now),
        )
    return nid


def delete_note(conn: sqlite3.Connection, app_id: str, note_id: str) -> None:
    with tx(conn):
        cur = conn.execute("DELETE FROM application_note WHERE id = ? AND application_id = ?", (note_id, app_id))
        if cur.rowcount == 0:
            raise NotFound(note_id)


# ---------------------------------------------------------------- ghosting timer


def get_ghosting(conn: sqlite3.Connection) -> GhostingSettings:
    row = conn.execute("SELECT value FROM setting WHERE key = ?", (GHOSTING_KEY,)).fetchone()
    return GhostingSettings(**json.loads(row["value"])) if row else GhostingSettings()


def set_ghosting(conn: sqlite3.Connection, settings: GhostingSettings) -> None:
    conn.execute(
        "INSERT INTO setting (key, value, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (GHOSTING_KEY, settings.model_dump_json(), utcnow()),
    )


def run_ghost_timer(conn: sqlite3.Connection, today: date | None = None) -> int:
    """Move silent applications to Ghosted. Returns how many moved.

    Silence is measured from the latest stage change or job-related email linked to the application
    (the latest evidence they're still talking to you). Your own notes don't count as a reply. Offers are
    never ghosted: the next move is yours.
    """
    today = today or date.today()
    cfg = get_ghosting(conn)
    watched = GHOST_AFTER_APPLY + GHOST_AFTER_INTERVIEW
    rows = [
        r
        for r in conn.execute(
            "SELECT a.id, a.current_stage, MAX(e.occurred_at) AS last_event_at, "
            " (SELECT MAX(m.sent_at) FROM email_triage t JOIN email m ON m.source_item_id = t.source_item_id"
            "  WHERE t.application_id = a.id AND t.status IN ('auto', 'confirmed')) AS last_email_at "
            "FROM application a JOIN stage_event e ON e.application_id = a.id AND e.superseded = 0 GROUP BY a.id"
        )
        if r["current_stage"] in watched
    ]
    moved = 0
    for r in rows:
        days = cfg.after_interview_days if r["current_stage"] in GHOST_AFTER_INTERVIEW else cfg.after_apply_days
        last_day = _day(r["last_event_at"])
        if email_day := local_day(r["last_email_at"]):
            last_day = max(last_day, email_day)
        due = last_day + timedelta(days=days)
        if due <= today:
            with tx(conn):
                _insert_event(
                    conn, r["id"], r["current_stage"], "Ghosted", _at(due, today), "timer",
                    note=f"No reply for {days} days",
                )  # fmt: skip
                _recompute(conn, r["id"])
            moved += 1
    return moved


# ---------------------------------------------------------------- reading


_LIST_SQL = """
SELECT a.*, c.name AS company_name,
       r.name AS referrer_name, rc.name AS recruiter_name, rc.organisation AS recruiter_organisation,
       (SELECT MAX(occurred_at) FROM (
            SELECT occurred_at FROM stage_event WHERE application_id = a.id AND superseded = 0
            UNION ALL SELECT occurred_at FROM application_note WHERE application_id = a.id)) AS last_activity_at
FROM application a
LEFT JOIN company c ON c.id = a.company_id
LEFT JOIN contact r ON r.id = a.referrer_contact_id
LEFT JOIN contact rc ON rc.id = a.recruiter_contact_id
"""


def _display_company(row: sqlite3.Row) -> str:
    if row["company_name"]:
        return row["company_name"]
    return f"Undisclosed (via {row['recruiter_organisation'] or 'agency'})"


def _via(row: sqlite3.Row) -> str | None:
    if row["channel"] == "referral" and row["referrer_name"]:
        return f"Referral from {row['referrer_name']}"
    if row["channel"] == "recruiter" and row["recruiter_name"]:
        kind = {"agency": "agency recruiter", "in_house": "in-house recruiter"}.get(row["recruiter_type"], "recruiter")
        org = f", {row['recruiter_organisation']}" if row["recruiter_organisation"] else ""
        return f"{row['recruiter_name']} ({kind}{org})"
    if row["channel"] == "job_board" and row["job_board"]:
        return f"Via {row['job_board']}"
    return None


def _summary(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "company": _display_company(row),
        "company_disclosed": bool(row["company_name"]),
        "role_title": row["role_title"],
        "channel": row["channel"],
        "via": _via(row),
        "location": row["location"],
        "work_mode": row["work_mode"],
        "current_stage": row["current_stage"],
        "closed_from_stage": row["closed_from_stage"],
        "furthest_stage": row["furthest_stage"],
        "applied_on": row["applied_on"],
        "last_activity_at": row["last_activity_at"],
        "created_at": row["created_at"],
    }


def list_applications(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(_LIST_SQL + " ORDER BY last_activity_at DESC, a.updated_at DESC, a.id DESC").fetchall()
    return [_summary(r) for r in rows]


def get_application(conn: sqlite3.Connection, app_id: str) -> dict:
    row = conn.execute(_LIST_SQL + " WHERE a.id = ?", (app_id,)).fetchone()
    if row is None:
        raise NotFound(app_id)
    events = conn.execute(
        "SELECT * FROM stage_event WHERE application_id = ? AND superseded = 0 "
        "ORDER BY occurred_at DESC, recorded_at DESC",
        (app_id,),
    ).fetchall()
    notes = conn.execute(
        "SELECT * FROM application_note WHERE application_id = ? ORDER BY occurred_at DESC", (app_id,)
    ).fetchall()
    timeline = [
        {
            "kind": "stage", "id": e["id"], "occurred_at": e["occurred_at"], "from_stage": e["from_stage"],
            "to_stage": e["to_stage"], "source": e["source"], "is_correction": bool(e["is_correction"]),
            "note": e["note"],
        }
        for e in events
    ]  # fmt: skip
    timeline += [{"kind": "note", "id": n["id"], "occurred_at": n["occurred_at"], "text": n["text"]} for n in notes]
    emails = conn.execute(
        "SELECT m.source_item_id, m.subject, m.from_name, m.from_addr, m.sent_at, m.gm_msgid, m.account, t.label, "
        " t.status, t.method, t.stage_event_id FROM email_triage t JOIN email m ON m.source_item_id = t.source_item_id "
        "WHERE t.application_id = ? AND t.status IN ('auto', 'confirmed')",
        (app_id,),
    ).fetchall()
    timeline += [
        {
            "kind": "email", "id": m["source_item_id"], "occurred_at": m["sent_at"] or "", "subject": m["subject"],
            "from": m["from_name"] or m["from_addr"], "label": m["label"], "method": m["method"],
            "stage_event_id": m["stage_event_id"], "gmail_url": gmail_url(m["account"], m["gm_msgid"]),
        }
        for m in emails
    ]  # fmt: skip
    recorded = {e["id"]: e["recorded_at"] for e in events} | {n["id"]: n["created_at"] for n in notes}

    def newest(t: dict) -> tuple[str, str, str]:
        at = t["occurred_at"]
        if t["kind"] == "email" and (sent_on := local_day(at)):
            at = _within(at, sent_on)  # in UTC, so put it on its local day like stages and notes
        return at, recorded.get(t["id"], ""), t["id"]  # equal times: the one recorded last is newer

    timeline.sort(key=newest, reverse=True)
    return {
        **_summary(row),
        "fields": {
            "company": row["company_name"],
            "role_title": row["role_title"],
            "channel": row["channel"],
            "job_board": row["job_board"],
            "referrer_name": row["referrer_name"],
            "recruiter_name": row["recruiter_name"],
            "recruiter_organisation": row["recruiter_organisation"],
            "recruiter_type": row["recruiter_type"],
            "client_disclosed": bool(row["client_disclosed"]),
            "location": row["location"],
            "work_mode": row["work_mode"],
            "job_url": row["job_url"],
            "salary_min": row["salary_min"],
            "salary_max": row["salary_max"],
            "notes": row["notes"],
            "applied_on": row["applied_on"],
        },
        "allowed_moves": [
            {"to": m.to, "kind": m.kind} for m in st.allowed_moves(row["current_stage"], row["closed_from_stage"])
        ],
        "timeline": timeline,
    }


def gmail_url(account: str | None, msgid: str | None) -> str | None:
    """Link that opens the email in Gmail in your browser."""
    if not msgid or not msgid.isdigit():
        return None
    return f"https://mail.google.com/mail/?authuser={quote(account or '', safe='')}#all/{int(msgid):x}"


def suggestions(conn: sqlite3.Connection) -> dict:
    """Names you've used before, for autocomplete in the form."""
    return {
        "companies": [r[0] for r in conn.execute("SELECT name FROM company ORDER BY name COLLATE NOCASE")],
        "referrers": [
            r[0] for r in conn.execute("SELECT name FROM contact WHERE kind = 'referrer' ORDER BY name COLLATE NOCASE")
        ],
        "recruiters": [
            {"name": r[0], "organisation": r[1]}
            for r in conn.execute(
                "SELECT name, organisation FROM contact WHERE kind = 'recruiter' ORDER BY name COLLATE NOCASE"
            )
        ],
        "job_boards": [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT job_board FROM application WHERE job_board IS NOT NULL "
                "ORDER BY job_board COLLATE NOCASE"
            )
        ],
    }


CSV_COLUMNS = [
    "id", "company", "role_title", "channel", "via", "current_stage", "closed_from_stage", "furthest_stage",
    "applied_on", "last_activity_on", "location", "work_mode",
]  # fmt: skip


def export_csv(conn: sqlite3.Connection) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for a in list_applications(conn):
        a["last_activity_on"] = a["last_activity_at"][:10] if a["last_activity_at"] else ""
        # Neutralise spreadsheet formulas in text you typed (CSV injection).
        w.writerow({k: ("'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" else v) for k, v in a.items()})
    return buf.getvalue()


# ---------------------------------------------------------------- duplicates and merging

UNKNOWN_ROLE = "Unknown role"
SAME_COMPANY = 0.85
SAME_ROLE = 0.75
# Fields copied from a merged application when the kept one has none.
_FILL = ("location", "work_mode", "job_url", "job_board", "referrer_contact_id", "recruiter_contact_id",
         "recruiter_type", "salary_min", "salary_max")  # fmt: skip


def similar(a: str | None, b: str | None) -> float:
    """0..1: how alike two names are ("Quarry Health" ~ "Quarryhealth" ~ "quarry health inc")."""
    if not a or not b:
        return 0.0
    a, b = name_key(a), name_key(b)
    if a == b or a.replace(" ", "") == b.replace(" ", ""):
        return 1.0
    if a in b or b in a:
        return 0.95
    return SequenceMatcher(None, a, b).ratio()


def _aliases(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["alias_key"]: r["company_id"] for r in conn.execute("SELECT alias_key, company_id FROM company_alias")}


def companies_match(conn: sqlite3.Connection, a_id: str | None, a_name: str | None, b_name: str | None,
                    aliases: dict[str, str] | None = None) -> bool:  # fmt: skip
    if similar(a_name, b_name) >= SAME_COMPANY:
        return True
    aliases = _aliases(conn) if aliases is None else aliases
    return bool(a_id) and aliases.get(name_key(b_name or "")) == a_id


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def find_duplicates(conn: sqlite3.Connection) -> list[dict]:
    """Groups of applications that look like the same one, with why, and which to keep."""
    rows = conn.execute(
        "SELECT a.id, a.company_id, c.name AS company, a.role_title, a.created_at, a.current_stage, "
        " (SELECT source FROM stage_event e WHERE e.application_id = a.id AND e.from_stage IS NULL "
        "  ORDER BY occurred_at LIMIT 1) AS first_source, "
        " (SELECT count(*) FROM stage_event e WHERE e.application_id = a.id AND e.superseded = 0) AS events "
        "FROM application a LEFT JOIN company c ON c.id = a.company_id"
    ).fetchall()
    dismissed = {(r[0], r[1]) for r in conn.execute("SELECT a_id, b_id FROM not_duplicate")}
    aliases = _aliases(conn)
    threads: dict[str, set[str]] = {}
    for r in conn.execute(
        "SELECT m.gm_thrid, t.application_id FROM email_triage t JOIN email m ON m.source_item_id = t.source_item_id "
        "WHERE t.application_id IS NOT NULL AND m.gm_thrid IS NOT NULL AND t.status IN ('auto', 'confirmed')"
    ):
        threads.setdefault(r[0], set()).add(r[1])
    same_thread = {_pair(a, b) for ids in threads.values() for a in ids for b in ids if a != b}

    strong: list[tuple[str, str, str]] = []  # same thread, or same company and role: these group together
    weak: list[tuple[str, str, str]] = []  # one role unknown: could be either job, so shown pair by pair
    for i, a in enumerate(rows):
        for b in rows[i + 1 :]:
            pair = _pair(a["id"], b["id"])
            if pair in dismissed:
                continue
            if pair in same_thread:
                strong.append((*pair, "emails in the same Gmail thread"))
                continue
            if not (a["company"] and b["company"]) or not (
                companies_match(conn, a["company_id"], a["company"], b["company"], aliases)
                or companies_match(conn, b["company_id"], b["company"], a["company"], aliases)
            ):
                continue
            if similar(a["role_title"], b["role_title"]) >= SAME_ROLE:
                strong.append((*pair, "same company and role"))
            elif UNKNOWN_ROLE in (a["role_title"], b["role_title"]):
                weak.append((*pair, "same company, one role unknown"))

    parent = {r["id"]: r["id"] for r in rows}

    def root(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, _ in strong:
        parent[root(b)] = root(a)
    groups: dict[str, list[str]] = {}
    for r in rows:
        groups.setdefault(root(r["id"]), []).append(r["id"])
    reasons: dict[str, set[str]] = {}
    for a, _, why in strong:
        reasons.setdefault(root(a), set()).add(why)
    found = [(ids, reasons[k]) for k, ids in groups.items() if len(ids) > 1]
    for a, b, why in weak:
        if root(a) != root(b):
            found.append(([a, b], {why}))

    by_id = {r["id"]: r for r in rows}
    out = []
    for ids, why in found:
        # Keep the one you entered yourself, else the one with the most history, else the oldest.
        ids.sort(key=lambda x: (by_id[x]["first_source"] not in ("you", "seed"), -by_id[x]["events"],
                                by_id[x]["created_at"]))  # fmt: skip
        out.append({
            "ids": ids, "keep": ids[0], "reasons": sorted(why),
            "applications": [_summary(conn.execute(_LIST_SQL + " WHERE a.id = ?", (x,)).fetchone()) for x in ids],
        })  # fmt: skip
    out.sort(key=lambda g: g["applications"][0]["company"].casefold())
    return out


def not_duplicates(conn: sqlite3.Connection, ids: list[str]) -> None:
    """You said these are different applications: don't suggest them together again."""
    now = utcnow()
    with tx(conn):
        for i, a in enumerate(ids):
            for b in ids[i + 1 :]:
                conn.execute("INSERT OR IGNORE INTO not_duplicate (a_id, b_id, created_at) VALUES (?, ?, ?)",
                             (*_pair(a, b), now))  # fmt: skip


def _rebuild_history(conn: sqlite3.Connection, app_id: str) -> int:
    """After merging, put both histories in date order as one chain. Events that would repeat a stage or
    go backwards are hidden (superseded), never deleted. Ghosting-timer events are dropped and re-checked,
    because the other application's history may show they did reply. Returns how many were hidden."""
    conn.execute("UPDATE stage_event SET superseded = 1 WHERE application_id = ? AND source = 'timer'", (app_id,))
    hidden = 0
    current, closed_from = None, None
    for e in _events(conn, app_id):
        to = e["to_stage"]
        if current is None:
            conn.execute("UPDATE stage_event SET from_stage = NULL WHERE id = ?", (e["id"],))
            current = to
            if to == "Not pursued":
                closed_from = "Saved"
            elif to in st.PAUSED or to in st.REOPENABLE:
                closed_from = "Applied"
            continue
        if to == current or not st.is_allowed(current, closed_from, to):
            conn.execute("UPDATE stage_event SET superseded = 1 WHERE id = ?", (e["id"],))
            hidden += 1
            continue
        conn.execute("UPDATE stage_event SET from_stage = ? WHERE id = ?", (current, e["id"]))
        closed_from = st.closed_from_after(current, closed_from, to)
        current = to
    _recompute(conn, app_id)
    return hidden


def _fold_company(conn: sqlite3.Connection, other: str | None, kept: str | None, now: str) -> None:
    """If the merged application's company now has no applications, it was another spelling of the kept
    one: remove it and remember its name, so future emails under that name find the kept company."""
    if not other or not kept or other == kept:
        return
    if conn.execute("SELECT 1 FROM application WHERE company_id = ? LIMIT 1", (other,)).fetchone():
        return  # still used by other applications: you can merge those too
    row = conn.execute("SELECT name_key FROM company WHERE id = ?", (other,)).fetchone()
    conn.execute(
        "INSERT INTO company_alias (alias_key, company_id, created_at) VALUES (?, ?, ?) "
        "ON CONFLICT (alias_key) DO UPDATE SET company_id = excluded.company_id",
        (row["name_key"], kept, now),
    )
    conn.execute("UPDATE company_alias SET company_id = ? WHERE company_id = ?", (kept, other))
    conn.execute("DELETE FROM company WHERE id = ?", (other,))


def merge_applications(
    conn: sqlite3.Connection, keep_id: str, merge_ids: list[str], *, company: str | None = None,
    role_title: str | None = None,
) -> dict:  # fmt: skip
    """Fold merge_ids into keep_id: their stage history, notes and emails move over, empty fields are
    filled in, other company spellings become aliases. The merged applications are removed (a copy of
    each is kept in application_merge). Returns {"hidden_events": n}."""
    merge_ids = [m for m in dict.fromkeys(merge_ids) if m != keep_id]
    if not merge_ids:
        raise InvalidMove("choose at least one other application to merge")
    with tx(conn):
        keep = _require(conn, keep_id)
        others = [_require(conn, m) for m in merge_ids]
        updates: dict = {}
        for o in others:
            for f in _FILL:
                if keep[f] is None and updates.get(f) is None and o[f] is not None:
                    updates[f] = o[f]
            if keep["role_title"] == UNKNOWN_ROLE and o["role_title"] != UNKNOWN_ROLE and "role_title" not in updates:
                updates["role_title"] = o["role_title"]
            if keep["company_id"] is None and o["company_id"] is not None and "company_id" not in updates:
                updates.update(company_id=o["company_id"], client_disclosed=1)
        notes = [n for n in [keep["notes"], *(o["notes"] for o in others)] if n and n.strip()]
        if notes:
            updates["notes"] = "\n\n".join(dict.fromkeys(notes))
        applied = [d for d in [keep["applied_on"], *(o["applied_on"] for o in others)] if d]
        if applied and min(applied) != keep["applied_on"]:
            updates["applied_on"] = min(applied)
        if company and company.strip():
            updates.update(company_id=get_or_create_company(conn, " ".join(company.split())), client_disclosed=1)
        if role_title and role_title.strip():
            updates["role_title"] = " ".join(role_title.split())

        kept_company = updates.get("company_id", keep["company_id"])
        now = utcnow()
        for o in others:
            conn.execute(
                "INSERT INTO application_merge (id, kept_id, merged_id, snapshot_json, merged_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (new_ulid(), keep_id, o["id"], json.dumps(dict(o)), now),
            )
            for table in ("stage_event", "application_note"):
                conn.execute(f"UPDATE {table} SET application_id = ? WHERE application_id = ?",  # noqa: S608
                             (keep_id, o["id"]))  # fmt: skip
            conn.execute("UPDATE email_triage SET application_id = ? WHERE application_id = ?", (keep_id, o["id"]))
            conn.execute("DELETE FROM application WHERE id = ?", (o["id"],))
            _fold_company(conn, o["company_id"], kept_company, now)
        if updates:
            cols = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(f"UPDATE application SET {cols} WHERE id = ?",  # noqa: S608 - fixed column names
                         (*updates.values(), keep_id))  # fmt: skip
        _fold_company(conn, keep["company_id"], kept_company, now)  # renamed: its old name is a spelling too
        hidden = _rebuild_history(conn, keep_id)
    run_ghost_timer(conn)
    return {"hidden_events": hidden}
