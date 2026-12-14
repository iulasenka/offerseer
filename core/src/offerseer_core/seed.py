"""Sample job search for testing: the 70 applications from the mockups.

    make seed     add the sample applications to your data folder (replaces earlier sample ones)
    make unseed   remove the sample applications

Sample applications are the ones created by this script (their first stage change has source "seed").
Only those are ever replaced or removed: applications you added yourself are never touched.

Everything is made up. It goes through the same code as the app (create, move, notes), with dates
relative to today, so the ghosting timer agrees with it whenever you run it. Sample funnel:

    in this stage now: Saved 3, Approached 2, Applied 14, Acknowledged 4, Screening 1, Interviewing 1,
                       Final round 0, Offer 1, Accepted 0, On hold 1, Ghosted 29, Rejected 11,
                       Withdrawn 1, Position closed 1, Not pursued 1                     (70 in total)
    reached:           Applied 64, Acknowledged 41, Screening 13, Interviewing 9, Final round 3, Offer 1
"""

from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import date, timedelta
from itertools import product

from . import applications as apps
from .config import resolve_paths
from .db import connect, migrate
from .schemas import ApplicationCreate

EXPECTED_NOW = {
    "Saved": 3, "Approached": 2, "Applied": 14, "Acknowledged": 4, "Screening": 1, "Interviewing": 1,
    "Final round": 0, "Offer": 1, "Accepted": 0, "On hold": 1, "Ghosted": 29, "Rejected": 11, "Withdrawn": 1,
    "Position closed": 1, "Not pursued": 1,
}  # fmt: skip
EXPECTED_REACHED = {
    "Applied": 64, "Acknowledged": 41, "Screening": 13, "Interviewing": 9, "Final round": 3, "Offer": 1, "Accepted": 0,
}  # fmt: skip

ROLES = [
    "Product Analyst", "Senior Product Analyst", "Data Analyst", "Senior Data Analyst", "BI Analyst",
    "Analytics Lead", "Product Data Scientist", "Analytics Engineer", "Insights Analyst", "Lead Data Analyst",
]  # fmt: skip
PREFIXES = [
    "Ash", "Bluefin", "Cedar", "Driftwood", "Ember", "Fennel", "Granite", "Harbor", "Iris", "Juniper",
    "Kestrel", "Lumen", "Marlow", "Northwind", "Orchard", "Pebble", "Quill", "Rowan", "Saltmarsh", "Tamarind",
]  # fmt: skip
SUFFIXES = ["Labs", "Health", "Logistics", "Analytics", "Systems", "Media", "Finance", "Retail", "Energy", "Travel"]
LOCATIONS = [("Remote", "remote"), ("London", "hybrid"), ("Manchester", "hybrid"), ("Berlin", "onsite"),
             ("Amsterdam", "hybrid"), ("Dublin", "remote")]  # fmt: skip
BOARDS = ["LinkedIn", "Indeed", "Otta", "Wellfound"]
REFERRERS = ["Dana K.", "Priya S.", "Tom W.", "Lena M."]
RECRUITERS = [("Ana Ruiz", "in_house", None), ("Sam Lee", "agency", "Northbridge Talent"),
              ("Chris Obi", "agency", "Brightpath Search")]  # fmt: skip


AUTO = object()  # pick a made-up company name


class Seeder:
    def __init__(self, conn: sqlite3.Connection, today: date):
        self.conn, self.today = conn, today
        self.rng = random.Random(7)  # noqa: S311 - test data, same every time
        pool = [f"{p} {s}" for p, s in product(PREFIXES, SUFFIXES)]
        self.rng.shuffle(pool)
        self.companies = iter(pool)

    def ago(self, days: int) -> date:
        return self.today - timedelta(days=days)

    def add(
        self,
        path: list[tuple[str, int]],
        *,
        company: str | None | object = AUTO,
        notes: list[tuple[int, str]] = (),
        **fields,
    ) -> str:
        """path: [(stage, days_ago), ...] in order. The first entry creates the application."""
        rng = self.rng
        if "channel" not in fields:
            channel = rng.choices(
                ["job_board", "company_site", "referral", "recruiter", "network"], [45, 20, 15, 12, 8]
            )[0]
            fields["channel"] = channel
            if channel == "job_board":
                fields["job_board"] = rng.choice(BOARDS)
            elif channel == "referral":
                fields["referrer_name"] = rng.choice(REFERRERS)
            elif channel == "recruiter":
                name, kind, org = rng.choice(RECRUITERS)
                fields.update(recruiter_name=name, recruiter_type=kind, recruiter_organisation=org)
        location, mode = rng.choice(LOCATIONS)
        first_stage, first_ago = path[0]
        data = ApplicationCreate(
            company=next(self.companies) if company is AUTO else company,
            role_title=fields.pop("role_title", rng.choice(ROLES)),
            location=location,
            work_mode=mode,
            stage=first_stage,
            stage_on=self.ago(first_ago),
            applied_on=self.ago(first_ago) if first_stage not in ("Saved", "Approached") else None,
            **fields,
        )
        app_id = apps.create_application(self.conn, data, source="seed", today=self.today)
        for stage, days in path[1:]:
            source = "timer" if stage == "Ghosted" else "seed"
            note = "No reply for 30 days" if stage == "Ghosted" else None
            apps.move(self.conn, app_id, stage, occurred_on=self.ago(days), source=source, note=note, today=self.today)
        for days, text in notes:
            apps.add_note(self.conn, app_id, text, self.ago(days))
        return app_id

    def run(self) -> None:
        r = self.rng.randint

        # --- the applications the mockups show by name
        self.add([("Applied", 47), ("Acknowledged", 47), ("Screening", 38), ("Interviewing", 12)],
                 company="Brightloom", role_title="Senior Product Analyst", channel="referral", referrer_name="Dana K.",
                 notes=[(5, 'Recruiter: "Team liked your product sense; wants more depth on experiments."'),
                        (40, "Salary band from Dana; team of 6, uses Looker + dbt")])  # fmt: skip
        self.add([("Applied", 20), ("Acknowledged", 19), ("Screening", 6)], company="Quarry Health",
                 role_title="Analytics Lead", channel="job_board", job_board="LinkedIn")  # fmt: skip
        self.add([("Applied", 60), ("Acknowledged", 59), ("Screening", 45), ("Interviewing", 35), ("Final round", 20),
                  ("Offer", 6)], company="Halden Labs", role_title="Senior Data Analyst", channel="recruiter",
                 recruiter_name="Ana Ruiz", recruiter_type="in_house",
                 recruiter_organisation="Halden Labs")  # fmt: skip
        self.add([("Applied", 9)], company="Ostra Logistics", role_title="Data Analyst II", channel="company_site")
        self.add([("Applied", 70), ("Ghosted", 40)], company="Fernway", role_title="Product Analyst",
                 channel="job_board", job_board="Indeed")  # fmt: skip
        self.add([("Applied", 85), ("Acknowledged", 84), ("Ghosted", 54)], company="Pinecrest Media",
                 role_title="Insights Analyst", channel="job_board", job_board="Otta")  # fmt: skip

        # --- furthest stage Applied: 13 more still Applied (recent), 8 more Ghosted
        for _ in range(13):
            self.add([("Applied", r(1, 25))])
        for _ in range(8):
            d = r(40, 104)
            self.add([("Applied", d), ("Ghosted", d - 30)])

        # --- furthest Acknowledged: 4 Acknowledged (recent), 19 more Ghosted, 4 Rejected
        for _ in range(4):
            d = r(4, 22)
            self.add([("Applied", d), ("Acknowledged", d - 1)])
        for _ in range(19):
            d = r(45, 104)
            self.add([("Applied", d), ("Acknowledged", d - 1), ("Ghosted", d - 31)])
        for _ in range(4):
            d = r(30, 90)
            self.add([("Applied", d), ("Acknowledged", d - 1), ("Rejected", d - r(6, 20))])

        # --- furthest Screening: 3 Rejected (Quarry Health is the one still in Screening)
        for _ in range(3):
            d = r(40, 95)
            self.add([("Applied", d), ("Acknowledged", d - 1), ("Screening", d - 8), ("Rejected", d - 15)])

        # --- furthest Interviewing: 3 Rejected, 1 On hold, 1 Position closed (Brightloom is still interviewing)
        for end in ("Rejected", "Rejected", "Rejected", "On hold", "Position closed"):
            d = r(50, 100)
            self.add([("Applied", d), ("Acknowledged", d - 1), ("Screening", d - 9), ("Interviewing", d - 18),
                      (end, d - 26)])  # fmt: skip

        # --- furthest Final round: 1 Rejected, 1 Withdrawn (you pulled out)
        d = r(60, 100)
        self.add([("Applied", d), ("Acknowledged", d - 1), ("Screening", d - 10), ("Interviewing", d - 20),
                  ("Final round", d - 30), ("Rejected", d - 36)])  # fmt: skip
        d = r(60, 100)
        self.add([("Applied", d), ("Acknowledged", d - 1), ("Screening", d - 10), ("Interviewing", d - 20),
                  ("Final round", d - 30), ("Withdrawn", d - 33)],
                 notes=[(d - 33, "Withdrew: relocation required")])  # fmt: skip

        # --- before applying: 3 Saved, 2 Approached, 1 Not pursued
        for days in (1, 4, 10):
            self.add([("Saved", days)])
        self.add([("Approached", 3)], company=None, role_title="Senior Product Analyst", channel="recruiter",
                 recruiter_name="Sam Lee", recruiter_type="agency", recruiter_organisation="Northbridge Talent",
                 client_disclosed=False)  # fmt: skip
        self.add([("Approached", 9)], channel="recruiter", recruiter_name="Ana Ruiz", recruiter_type="in_house",
                 recruiter_organisation=None)  # fmt: skip
        self.add([("Saved", 30), ("Not pursued", 25)], notes=[(25, "Not pursued: salary below range")])


SAMPLE_IDS_SQL = "SELECT application_id FROM stage_event WHERE from_stage IS NULL AND source = 'seed'"


def counts(conn: sqlite3.Connection, *, sample_only: bool = False) -> tuple[dict, dict]:
    from .stages import FUNNEL, RANK, STAGES

    where = f" WHERE id IN ({SAMPLE_IDS_SQL})" if sample_only else ""
    rows = conn.execute("SELECT current_stage, furthest_stage FROM application" + where).fetchall()  # noqa: S608
    now = {s: sum(1 for r in rows if r["current_stage"] == s) for s in STAGES}
    reached = {s: sum(1 for r in rows if RANK[r["furthest_stage"]] >= RANK[s]) for s in FUNNEL}
    return now, reached


def remove_sample(conn: sqlite3.Connection) -> int:
    """Delete the sample applications, plus companies and contacts nothing else uses. Returns how many."""
    with apps.tx(conn):
        n = conn.execute(f"DELETE FROM application WHERE id IN ({SAMPLE_IDS_SQL})").rowcount  # noqa: S608
        conn.execute(
            "DELETE FROM company WHERE id NOT IN (SELECT company_id FROM application WHERE company_id IS NOT NULL)"
        )
        conn.execute(
            "DELETE FROM contact WHERE id NOT IN ("
            " SELECT referrer_contact_id FROM application WHERE referrer_contact_id IS NOT NULL"
            " UNION SELECT recruiter_contact_id FROM application WHERE recruiter_contact_id IS NOT NULL)"
        )
    return n


def seed(conn: sqlite3.Connection, today: date | None = None) -> None:
    Seeder(conn, today or date.today()).run()
    if apps.run_ghost_timer(conn, today) != 0:
        raise AssertionError("seed data out of step with the ghosting timer")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="offerseer-seed", description=__doc__.split("\n\n")[0])
    p.add_argument("--data-dir", help="data folder (default: the one the app uses)")
    p.add_argument("--remove", action="store_true", help="only remove the sample applications")
    args = p.parse_args(argv)

    paths = resolve_paths(args.data_dir)
    conn = connect(paths.ensure().db_path)
    migrate(conn)
    removed = remove_sample(conn)
    if args.remove:
        print(f"Removed {removed} sample applications from {paths.data_dir}")
        return 0
    seed(conn)
    now, reached = counts(conn, sample_only=True)
    own = conn.execute(f"SELECT COUNT(*) FROM application WHERE id NOT IN ({SAMPLE_IDS_SQL})").fetchone()[0]  # noqa: S608
    print(f"Added {sum(now.values())} sample applications to {paths.data_dir}"
          + (f" (replaced {removed} earlier ones)" if removed else "")
          + (f"; your own {own} are untouched" if own else ""))  # fmt: skip
    print("  now:     " + ", ".join(f"{k} {v}" for k, v in now.items()))
    print("  reached: " + ", ".join(f"{k} {v}" for k, v in reached.items()))
    print("Reopen the Applications screen to see them. Remove them with: make unseed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
