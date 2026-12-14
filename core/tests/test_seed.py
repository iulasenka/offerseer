from datetime import date

import pytest

from offerseer_core import applications as apps
from offerseer_core import db, seed
from offerseer_core.schemas import ApplicationCreate


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "s.sqlite3")
    db.migrate(c)
    return c


def test_seed_matches_the_mockups(conn):
    seed.seed(conn)  # also asserts the ghosting timer has nothing left to do
    now, reached = seed.counts(conn)
    assert now == seed.EXPECTED_NOW
    assert reached == seed.EXPECTED_REACHED
    assert sum(now.values()) == 70
    listed = apps.list_applications(conn)
    undisclosed = [a for a in listed if not a["company_disclosed"]]
    assert [a["company"] for a in undisclosed] == ["Undisclosed (via Northbridge Talent)"]
    assert next(a for a in listed if a["company"] == "Brightloom")["current_stage"] == "Interviewing"


@pytest.mark.parametrize("today", [date(2026, 1, 31), date(2025, 7, 1)])
def test_seed_works_on_any_day(conn, today):
    seed.seed(conn, today)
    assert seed.counts(conn)[0] == seed.EXPECTED_NOW


def test_your_own_applications_are_never_touched(conn):
    mine = apps.create_application(conn, ApplicationCreate(company="Brightloom", role_title="My real job",
                                                           channel="network"))  # fmt: skip
    seed.seed(conn)
    assert seed.counts(conn, sample_only=True)[0] == seed.EXPECTED_NOW
    assert sum(seed.counts(conn)[0].values()) == 71
    assert seed.remove_sample(conn) == 70
    left = apps.list_applications(conn)
    assert [a["id"] for a in left] == [mine]
    assert left[0]["company"] == "Brightloom"  # shared company kept: your application still uses it
    assert conn.execute("SELECT COUNT(*) FROM contact").fetchone()[0] == 0  # sample-only contacts gone


def test_main_replaces_sample_and_removes(tmp_path, capsys):
    target = str(tmp_path / "data")
    assert seed.main(["--data-dir", target]) == 0
    assert seed.main(["--data-dir", target]) == 0  # run twice: still 70, not 140
    assert "replaced 70 earlier ones" in capsys.readouterr().out
    conn = db.connect(tmp_path / "data" / "offerseer.sqlite3")
    assert conn.execute("SELECT COUNT(*) FROM application").fetchone()[0] == 70
    assert seed.main(["--data-dir", target, "--remove"]) == 0
    assert conn.execute("SELECT COUNT(*) FROM application").fetchone()[0] == 0
