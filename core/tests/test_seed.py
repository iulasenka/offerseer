from datetime import date

import pytest

from offerseer_core import db, seed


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
    from offerseer_core.applications import list_applications

    apps = list_applications(conn)
    undisclosed = [a for a in apps if not a["company_disclosed"]]
    assert [a["company"] for a in undisclosed] == ["Undisclosed (via Northbridge Talent)"]
    assert next(a for a in apps if a["company"] == "Brightloom")["current_stage"] == "Interviewing"


@pytest.mark.parametrize("today", [date(2026, 1, 31), date(2025, 7, 1)])
def test_seed_works_on_any_day(conn, today):
    seed.seed(conn, today)
    assert seed.counts(conn)[0] == seed.EXPECTED_NOW


def test_reset_and_refusals(tmp_path, monkeypatch, capsys):
    target = tmp_path / "dev"
    assert seed.main(["--data-dir", str(target)]) == 0
    assert seed.main(["--data-dir", str(target)]) == 2  # already has data
    assert seed.main(["--data-dir", str(target), "--reset"]) == 0
    monkeypatch.setattr(seed, "user_data_dir", lambda *a, **k: str(target))
    assert seed.main(["--data-dir", str(target), "--reset"]) == 2  # looks like the real data folder
    assert "Refusing" in capsys.readouterr().err
