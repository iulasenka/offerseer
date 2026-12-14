import sqlite3

import pytest

from offerseer_core import db


def test_migrations_apply_once(tmp_path):
    conn = db.connect(tmp_path / "x.sqlite3")
    first = db.migrate(conn)
    assert first and first[0] == "0001_init.sql"
    assert db.migrate(conn) == []  # second launch: nothing to do
    assert db.schema_version(conn) == len(db.available_migrations())


def test_migration_numbers_are_contiguous():
    versions = [v for v, _, _ in db.available_migrations()]
    assert versions == list(range(1, len(versions) + 1))


def test_pragmas(tmp_path):
    conn = db.connect(tmp_path / "x.sqlite3")
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_failed_migration_rolls_back(tmp_path, monkeypatch):
    conn = db.connect(tmp_path / "x.sqlite3")
    db.migrate(conn)
    before = db.schema_version(conn)
    bad = [*db.available_migrations(), (999, "0999_bad.sql", "CREATE TABLE ok_table (a INT); NOT VALID SQL")]
    monkeypatch.setattr(db, "available_migrations", lambda: bad)
    with pytest.raises(sqlite3.OperationalError):
        db.migrate(conn)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "ok_table" not in tables
    assert db.schema_version(conn) == before


def test_device_profile_check_constraint(tmp_path):
    conn = db.connect(tmp_path / "x.sqlite3")
    db.migrate(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO device (id, name, detected_profile, created_at, updated_at) "
            "VALUES ('x', 'n', 'gaming', 'a', 'b')"
        )
