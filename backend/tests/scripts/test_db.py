"""scripts/db.py: the schema snapshot (`--write` writes what `--check` accepts), and moving and copying a database."""

import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import Insert, Table
from sqlalchemy.exc import OperationalError

from core.shared.storage.sqlite_file import migrate
from tests.scripts.loader import load_script

db = load_script("db")


def test_the_committed_snapshot_matches_the_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert db.check_schema() == 0
    assert "supabase/schema.sql matches the code" in capsys.readouterr().out


def test_write_then_check_and_a_stale_snapshot_is_reported_with_its_diff(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "schema.sql"
    assert db.write_schema(path) == 0
    assert path.read_bytes() == db.schema().encode("utf-8") and b"\r" not in path.read_bytes()
    assert db.check_schema(path) == 0
    capsys.readouterr()

    stale = path.read_text(encoding="utf-8").replace("ENABLE ROW LEVEL SECURITY", "DISABLE ROW LEVEL SECURITY", 1)
    path.write_text(stale, encoding="utf-8", newline="\n")
    assert db.check_schema(path) == 1
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert lines[:2] == [f"--- {path}", "+++ scripts/db.py schema"]
    assert any(line.startswith("-ALTER TABLE") and "DISABLE" in line for line in lines)
    assert any(line.startswith("+ALTER TABLE") and "ENABLE" in line for line in lines)
    assert "schema --write" in captured.err

    path.unlink()
    assert db.check_schema(path) == 1


def _sqlite(monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path.as_posix()}")


def _filled(path: Path) -> None:
    """A record with a reference between tables, a JSON document, a NULL and a boolean."""
    migrate(path)
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute(
            "INSERT INTO mistake_exercises VALUES ('e1', 'problema', 't1', 'normal', 1.5, '{\"à\": [1]}', 'sencer')"
        )
        raw.execute(
            "INSERT INTO mistake_sessions (id, created_at, source_kind, source_id, exercise_id, difficulty)"
            " VALUES ('s1', 2, 'problema', 't1', 'e1', 'normal')"
        )
        raw.execute("INSERT INTO llm_calls (id, created_at, stage, model, ok) VALUES (41, 3, 'reply', 'm', 1)")


def _dump(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as raw:
        return sorted(line for line in raw.iterdump() if line.startswith("INSERT"))


def test_copy_from_moves_every_row_to_an_empty_database_and_only_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = tmp_path / "source.db", tmp_path / "target.db"
    _filled(source)
    monkeypatch.setenv("SOURCE_DATABASE_URL", f"sqlite:///{source.as_posix()}")
    _sqlite(monkeypatch, target)
    asyncio.run(db.copy_from())
    assert "llm_calls" in capsys.readouterr().out
    with closing(sqlite3.connect(target)) as raw:
        assert json.loads(raw.execute("SELECT data FROM mistake_exercises").fetchone()[0]) == {"à": [1]}
        assert raw.execute("SELECT id, session_id, ok FROM llm_calls").fetchall() == [(41, None, 1)]
        assert raw.execute("SELECT exercise_id FROM mistake_sessions").fetchall() == [("e1",)]
    before = _dump(target)
    with pytest.raises(SystemExit, match="already has rows"):
        asyncio.run(db.copy_from())
    assert _dump(target) == before


def test_copy_from_leaves_nothing_behind_when_it_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, target = tmp_path / "source.db", tmp_path / "target.db"
    _filled(source)
    real_insert = db.insert

    def breaks_on_sessions(table: Table) -> Insert:  # mistake_sessions is copied after mistake_exercises
        if table.name == "mistake_sessions":
            raise OperationalError("INSERT", {}, Exception("disk I/O error"))
        return real_insert(table)

    monkeypatch.setattr(db, "insert", breaks_on_sessions)
    monkeypatch.setenv("SOURCE_DATABASE_URL", f"sqlite:///{source.as_posix()}")
    _sqlite(monkeypatch, target)
    with pytest.raises(OperationalError, match="disk I/O error"):
        asyncio.run(db.copy_from())
    assert _dump(target) == []


def test_copy_from_refuses_a_source_older_than_the_code_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = tmp_path / "source.db", tmp_path / "target.db"
    _filled(source)
    with closing(sqlite3.connect(source)) as raw:
        raw.execute("DROP TABLE mistake_sessions")
    monkeypatch.setenv("SOURCE_DATABASE_URL", f"sqlite:///{source.as_posix()}")
    _sqlite(monkeypatch, target)
    with pytest.raises(SystemExit, match="the source lacks mistake_sessions: apply its migrations first"):
        asyncio.run(db.copy_from())
    assert _dump(target) == []


def test_copy_from_takes_a_source_without_the_table_the_server_can_do_without(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = tmp_path / "source.db", tmp_path / "target.db"
    _filled(source)
    with closing(sqlite3.connect(source)) as raw:
        raw.execute("DROP TABLE mistake_asked_hints")
    monkeypatch.setenv("SOURCE_DATABASE_URL", f"sqlite:///{source.as_posix()}")
    _sqlite(monkeypatch, target)
    asyncio.run(db.copy_from())
    assert "mistake_asked_hints  not in the source" in capsys.readouterr().out
    with closing(sqlite3.connect(target)) as raw:
        assert raw.execute("SELECT id, exercise_id FROM mistake_sessions").fetchall() == [("s1", "e1")]
        assert raw.execute("SELECT count(*) FROM mistake_asked_hints").fetchone() == (0,)


def test_copy_from_does_not_write_to_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCE_DATABASE_URL", "sqlite:///source.db")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/x")
    with pytest.raises(SystemExit, match="SQLite only"):
        asyncio.run(db.copy_from())


def test_copy_from_needs_to_know_the_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SOURCE_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="SOURCE_DATABASE_URL"):
        asyncio.run(db.copy_from())


def test_back_up_copies_the_configured_sqlite_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _filled(tmp_path / "tutor.db")
    _sqlite(monkeypatch, tmp_path / "tutor.db")
    db.back_up(tmp_path / "copies", 3)
    [copy] = (tmp_path / "copies").iterdir()
    assert _dump(copy) == _dump(tmp_path / "tutor.db")


def test_back_up_is_not_for_postgres(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/x")
    with pytest.raises(SystemExit, match="pg_dump"):
        db.back_up(tmp_path, 3)


def test_a_database_that_drifted_from_the_code_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "t.db"
    migrate(path)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path.as_posix()}")
    asyncio.run(db.check_migrations())
    assert "migrations match the code" in capsys.readouterr().out

    with closing(sqlite3.connect(path)) as stored:
        stored.execute("ALTER TABLE tutor_sessions RENAME COLUMN version TO revision")
        stored.execute("DROP TABLE llm_calls")
        stored.execute("CREATE TABLE left_over (id INTEGER)")
    with pytest.raises(SystemExit) as e:
        asyncio.run(db.check_migrations())
    assert e.value.code == 1
    assert capsys.readouterr().out.splitlines() == [
        "missing table llm_calls",
        "extra table left_over",
        "tutor_sessions: missing column version",
        "tutor_sessions: extra column revision",
    ]
