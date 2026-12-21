"""The Dashboard's numbers (DESIGN.md §3.5). Plain statistics, so they run on every device.

Definitions, kept simple enough to redo in a spreadsheet from the CSV export:

- An application *reached* the further of its furthest_stage and its closed_from_stage. Outside recruiter
  approaches, one that was ever paused or closed (other than Not pursued) also reached Applied: you can't be
  rejected by a job you didn't apply to, even if no pipeline stage was recorded (say, a rejection email came
  first).
- A *recruiter approach* (inbound) has the Recruiter channel or started in Approached, and reached Approached
  or further. It is never counted among the applications you sent. (Reopening into Approached doesn't count:
  you had applied to that one yourself.)
- An application *you sent* (outbound) is any other one that reached Applied or further.
- A *reply* is Screening or further, or a rejection, hold or closed position at any point in the history. An
  automatic receipt (Acknowledged), the ghosting timer and your own withdrawal are not replies.
- The *date applied* is unknown when it was only copied from a reply: an email reply was the first sign of the
  application, or a saved job jumped straight to a reply. Such applications count, but not in weeks or timings.
- *Ghosted* is Ghosted now: a late reply or rejection takes it out.

Dates: the date part of a stage event's occurred_at is already the day on this computer's calendar.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from math import exp, lgamma, log, sqrt
from statistics import median

from . import stages as st

LOW_CONFIDENCE_BELOW = 5  # too few to conclude anything
SMALL_SAMPLE_BELOW = 10  # shown, but greyed
WEEKS_SHOWN = 26
Z95 = 1.959963984540054

OUTBOUND_CHANNELS = ("job_board", "company_site", "referral", "network")
COLD_CHANNELS = ("job_board", "company_site")
INBOUND_FUNNEL = ("Approached", "Screening", "Interviewing", "Final round", "Offer", "Accepted")
REPLY_OUTCOMES = ("Rejected", "On hold", "Position closed")


def wilson(count: int, total: int) -> tuple[float, float] | None:
    """95% range for a proportion. Unlike the textbook one, it behaves for small samples and for 0% or 100%."""
    if not total:
        return None
    p, z2 = count / total, Z95 * Z95
    middle = p + z2 / (2 * total)
    spread = Z95 * sqrt(p * (1 - p) / total + z2 / (4 * total * total))
    scale = 1 + z2 / total
    return max(0.0, (middle - spread) / scale), min(1.0, (middle + spread) / scale)


def confidence(total: int) -> str:
    if total < LOW_CONFIDENCE_BELOW:
        return "low"
    return "small" if total < SMALL_SAMPLE_BELOW else "ok"


def rate(count: int, total: int) -> dict:
    low, high = wilson(count, total) or (None, None)
    return {"count": count, "total": total, "low": low, "high": high, "confidence": confidence(total)}


def probability_higher(a_count: int, a_total: int, b_count: int, b_total: int) -> float:
    """Chance that A's true rate is above B's, each starting from a uniform prior (Beta-Binomial)."""
    a1, a2 = a_count + 1, a_total - a_count + 1
    b1, b2 = b_count + 1, b_total - b_count + 1

    def log_beta(x: int, y: int) -> float:
        return lgamma(x) + lgamma(y) - lgamma(x + y)

    # The exact sum for whole-number parameters, so there is no need for scipy.
    p = sum(exp(log_beta(b1 + i, a2 + b2) - log(a2 + i) - log_beta(1 + i, a2) - log_beta(b1, b2)) for i in range(a1))
    return min(1.0, p)


@dataclass(frozen=True)
class Record:
    channel: str
    current: str
    reached: str
    inbound: bool
    applied_on: date | None  # None also when the stored date was copied from a reply
    history: list[tuple[str, date]]  # (stage, day), oldest first

    def at_least(self, stage: str) -> bool:
        return st.RANK[self.reached] >= st.RANK[stage]

    @property
    def replied(self) -> bool:
        return any(_is_reply(stage) for stage, _ in self.history)

    def days_until(self, wanted) -> int | None:
        """Days from applying to the first wanted event. None when the date applied isn't really known:
        if that event is also the first sign you applied, on that same day, the date was copied from it."""
        if self.applied_on is None:
            return None
        applied_seen = False
        for stage, day in self.history:
            if wanted(stage):
                days = (day - self.applied_on).days
                return None if days < 0 or (days == 0 and not applied_seen) else days
            applied_seen = applied_seen or (stage in st.RANK and st.RANK[stage] >= st.RANK["Applied"])
        return None


def _is_reply(stage: str) -> bool:
    return stage in REPLY_OUTCOMES or (stage in st.RANK and st.RANK[stage] >= st.RANK["Screening"])


def _copied_from_reply(applied: date, events: list[tuple[str, date]], first_source: str | None) -> bool:
    for i, (stage, day) in enumerate(events):
        if _is_reply(stage):
            # As the first event, only an email's date is a copy: in the form you type the date applied yourself.
            return day == applied and (i > 0 or first_source == "email")
        if stage not in ("Saved", "Approached", "Not pursued"):
            return False  # a sign that you'd applied came before any reply
    return False


def load(conn: sqlite3.Connection) -> list[Record]:
    history: dict[str, list[tuple[str, date]]] = {}
    first_source: dict[str, str] = {}
    for e in conn.execute(
        "SELECT application_id, to_stage, occurred_at, source FROM stage_event WHERE superseded = 0 "
        "ORDER BY occurred_at, recorded_at, id"
    ):
        first_source.setdefault(e["application_id"], e["source"])
        history.setdefault(e["application_id"], []).append((e["to_stage"], date.fromisoformat(e["occurred_at"][:10])))
    records = []
    for a in conn.execute(
        "SELECT id, channel, current_stage, closed_from_stage, furthest_stage, applied_on FROM application"
    ):
        events = history.get(a["id"], [])
        inbound = a["channel"] == "recruiter" or (bool(events) and events[0][0] == "Approached")
        reached = [a["furthest_stage"], a["closed_from_stage"] or "Saved"]
        if not inbound and any(stage in (*st.PAUSED, *st.REOPENABLE) for stage, _ in events):
            reached.append("Applied")
        applied = date.fromisoformat(a["applied_on"]) if a["applied_on"] else None
        if applied and _copied_from_reply(applied, events, first_source.get(a["id"])):
            applied = None
        records.append(
            Record(
                channel=a["channel"],
                current=a["current_stage"],
                reached=st.furthest(reached),
                inbound=inbound,
                applied_on=applied,
                history=events,
            )
        )
    return records


def funnel(records: list[Record], stages: tuple[str, ...]) -> list[dict]:
    counts = [sum(r.at_least(stage) for r in records) for stage in stages]
    rows = [{"stage": stages[0], "count": counts[0], "conversion": None}]
    for stage, (before, count) in zip(stages[1:], pairwise(counts), strict=True):
        rows.append({"stage": stage, "count": count, "conversion": rate(count, before)})
    return rows


def biggest_drop(rows: list[dict]) -> dict | None:
    """The lowest conversion in a funnel, among steps with enough applications to judge. A tie goes to the
    earlier step, which lost more. Offer -> Accepted is left out: that one is your decision."""
    steps = [
        (a, b)
        for a, b in pairwise(rows)
        if b["stage"] != "Accepted" and a["count"] >= LOW_CONFIDENCE_BELOW and b["count"] < a["count"]
    ]
    if not steps:
        return None
    a, b = min(steps, key=lambda s: Fraction(s[1]["count"], s[0]["count"]))
    return {"from_stage": a["stage"], "to_stage": b["stage"], "conversion": b["conversion"]}


def _timing(records: list[Record], wanted) -> dict:
    days = [d for r in records if (d := r.days_until(wanted)) is not None]
    return {"count": len(days), "median_days": median(days) if days else None, "confidence": confidence(len(days))}


def _segment(key: str, records: list[Record]) -> dict:
    n = len(records)
    return {
        "key": key,
        "total": n,
        "confidence": confidence(n),
        "replied": rate(sum(r.replied for r in records), n),
        "interviewed": rate(sum(r.at_least("Interviewing") for r in records), n),
    }


def _referral(sent: list[Record]) -> dict:
    referred = _segment("referral", [r for r in sent if r.channel == "referral"])
    cold = _segment("cold", [r for r in sent if r.channel in COLD_CHANNELS])
    chance = None
    if min(referred["total"], cold["total"]) >= LOW_CONFIDENCE_BELOW:
        a, b = referred["replied"], cold["replied"]
        chance = probability_higher(a["count"], a["total"], b["count"], b["total"])
    return {"segments": [referred, cold], "probability_referral_better": chance}


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _weeks(sent: list[Record], today: date) -> dict:
    by_week: dict[date, list[Record]] = {}
    for r in sent:
        if r.applied_on:
            by_week.setdefault(_monday(r.applied_on), []).append(r)
    this_week = _monday(today)
    items, earlier = [], 0
    if by_week:
        first = max(min(by_week), this_week - timedelta(weeks=WEEKS_SHOWN - 1))
        earlier = sum(len(rs) for week, rs in by_week.items() if week < first)
        week = first
        while week <= this_week:
            rs = by_week.get(week, [])
            items.append({"start": week.isoformat(), "replied": rate(sum(r.replied for r in rs), len(rs))})
            week += timedelta(weeks=1)
    return {"items": items, "earlier": earlier, "undated": sum(r.applied_on is None for r in sent)}


def dashboard(conn: sqlite3.Connection, today: date | None = None) -> dict:
    today = today or date.today()
    records = load(conn)
    sent = [r for r in records if not r.inbound and r.at_least("Applied")]
    approaches = [r for r in records if r.inbound and r.at_least("Approached")]
    n = len(sent)
    rows = funnel(sent, st.FUNNEL)
    # You pulled out, or the job went away: neither says whether they'd have rejected you (§3.4a).
    judged = [
        r
        for r in sent
        if r.current not in ("Withdrawn", "Position closed", "Not pursued")
        or any(stage == "Rejected" for stage, _ in r.history)
    ]
    dated = [r.applied_on for r in sent if r.applied_on]
    return {
        "first_applied_on": min(dated).isoformat() if dated else None,
        "sample_count": conn.execute(
            "SELECT COUNT(DISTINCT application_id) FROM stage_event WHERE from_stage IS NULL AND source = 'seed'"
        ).fetchone()[0],
        "outbound": {
            "total": n,
            "this_week": sum(_monday(d) == _monday(today) for d in dated),
            "waiting": sum(r.current in st.ACTIVE and not r.replied for r in sent),
            "replied": rate(sum(r.replied for r in sent), n),
            "interviewed": rate(sum(r.at_least("Interviewing") for r in sent), n),
            "ghosted": rate(sum(r.current == "Ghosted" for r in sent), n),
            "rejected": rate(sum(any(s == "Rejected" for s, _ in r.history) for r in judged), len(judged)),
            "first_reply": _timing(sent, _is_reply),
            "rejection": _timing(sent, lambda stage: stage == "Rejected"),
            "funnel": rows,
            "biggest_drop": biggest_drop(rows),
        },
        "inbound": {
            "total": len(approaches),
            "taken_up": rate(sum(r.at_least("Applied") for r in approaches), len(approaches)),
            "funnel": funnel(approaches, INBOUND_FUNNEL),
        },
        "channels": [
            _segment(channel, rs) for channel in OUTBOUND_CHANNELS if (rs := [r for r in sent if r.channel == channel])
        ],
        "referral": _referral(sent),
        "weeks": _weeks(sent, today),
    }
