"""SQLite as the production database: its migrations, its copies and many students writing at once."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import Connection, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import SQLModel

from core.access.domain.entities.participant import Participant
from core.access.infra.sqlmodel_repository import SQLModelParticipantRepository
from core.shared.storage.session_provider import SQLModelSessionProvider, make_engine, migrate_if_sqlite
from core.shared.storage.sqlite_file import MIGRATIONS_DIR, backup, migrate

FIRST = "CREATE TABLE a (id INTEGER PRIMARY KEY, word TEXT NOT NULL);\n"
B_POINTS_TO_A = "CREATE TABLE b (id INTEGER PRIMARY KEY, a_id INTEGER REFERENCES a (id) ON DELETE CASCADE);\n"


def _folder(tmp_path: Path, *scripts: str) -> Path:
    folder = tmp_path / "migrations"
    folder.mkdir(exist_ok=True)
    for number, script in enumerate(scripts, 1):
        (folder / f"{number:04d}_step.sql").write_text(script, encoding="utf-8")
    return folder


def _run(path: Path, sql: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute(sql).fetchall()


def _shape(connection: Connection) -> dict[str, object]:
    """Everything a table is, whatever the order its columns were added in."""
    found = inspect(connection)

    def described(items: object) -> list[str]:
        return sorted(str(sorted(dict(item).items(), key=lambda kv: kv[0])) for item in items)  # type: ignore[attr-defined]

    return {
        table: {
            "columns": {
                c["name"]: (str(c["type"]), c["nullable"], c["default"], c["primary_key"])
                for c in found.get_columns(table)
            },
            "foreign keys": described(found.get_foreign_keys(table)),
            "unique": described(found.get_unique_constraints(table)),
            "indexes": described(found.get_indexes(table)),
            "checks": described(found.get_check_constraints(table)),
        }
        for table in found.get_table_names()
    }


def test_the_migrations_make_exactly_the_schema_of_the_code(tmp_path: Path) -> None:
    """Fails when a SQLModel table changes and nobody writes the migration."""
    migrate(tmp_path / "migrated.db")
    migrated = create_engine(f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}")
    code = create_engine(f"sqlite:///{(tmp_path / 'code.db').as_posix()}")
    SQLModel.metadata.create_all(code)
    with migrated.connect() as a, code.connect() as b:
        assert _shape(a) == _shape(b)
    migrated.dispose()
    code.dispose()


def test_a_start_applies_only_what_is_new_and_keeps_the_data(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    assert migrate(path, _folder(tmp_path, FIRST)) == ["0001_step.sql"]
    _run(path, "INSERT INTO a VALUES (1, 'hola; adéu')")
    folder = _folder(tmp_path, FIRST, "ALTER TABLE a ADD COLUMN n INTEGER DEFAULT 7;\n-- the end\n")
    assert migrate(path, folder) == ["0002_step.sql"]
    assert migrate(path, folder) == []
    assert _run(path, "SELECT * FROM a") == [(1, "hola; adéu", 7)]
    assert _run(tmp_path / "t.db.v1.bak", "SELECT * FROM a") == [(1, "hola; adéu")]  # as it was before


def test_a_migration_that_fails_leaves_the_database_as_it_was(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    migrate(path, _folder(tmp_path, FIRST))
    with pytest.raises(sqlite3.OperationalError):
        migrate(path, _folder(tmp_path, FIRST, "ALTER TABLE a ADD COLUMN n INTEGER;\nALTER TABLE nothing ADD x;\n"))
    assert _run(path, "PRAGMA user_version") == [(1,)]
    assert [row[1] for row in _run(path, "PRAGMA table_info(a)")] == ["id", "word"]


def test_a_table_can_be_rebuilt_without_deleting_what_points_to_it(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    migrate(path, _folder(tmp_path, FIRST + B_POINTS_TO_A))
    _run(path, "INSERT INTO a VALUES (1, 'x')")
    _run(path, "INSERT INTO b VALUES (1, 1)")
    rebuild = (
        "CREATE TABLE a_new (id INTEGER PRIMARY KEY, word TEXT);\nINSERT INTO a_new SELECT * FROM a;\n"
        "DROP TABLE a;\nALTER TABLE a_new RENAME TO a;\n"
    )
    migrate(path, _folder(tmp_path, FIRST + B_POINTS_TO_A, rebuild))
    assert _run(path, "SELECT * FROM b") == [(1, 1)]


def test_a_migration_that_breaks_a_reference_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    migrate(path, _folder(tmp_path, FIRST + B_POINTS_TO_A))
    _run(path, "INSERT INTO a VALUES (1, 'x')")
    _run(path, "INSERT INTO b VALUES (1, 1)")
    with pytest.raises(RuntimeError, match="1 rows pointing"):
        migrate(path, _folder(tmp_path, FIRST + B_POINTS_TO_A, "DELETE FROM a;\n"))
    assert _run(path, "SELECT count(*) FROM a") == [(1,)]


def test_a_database_from_before_versions_is_adopted_if_it_is_complete(tmp_path: Path) -> None:
    complete, old = tmp_path / "complete.db", tmp_path / "old.db"
    with closing(sqlite3.connect(complete)) as db:
        db.executescript((MIGRATIONS_DIR / "0001_initial.sql").read_text(encoding="utf-8"))
    migrate(complete)
    assert _run(complete, "PRAGMA user_version")[0][0] >= 1  # type: ignore[operator]
    _run(old, "CREATE TABLE launch_nonces (nonce TEXT)")
    with pytest.raises(RuntimeError, match=r"launch_nonces\.used_at"):
        migrate(old)
    assert _run(old, "SELECT name FROM sqlite_master") == [("launch_nonces",)]


def test_an_adopted_database_is_copied_before_its_first_migration(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    _run(path, FIRST)
    _run(path, "INSERT INTO a VALUES (1, 'x')")
    migrate(path, _folder(tmp_path, FIRST, "DELETE FROM a;\n"))
    assert _run(tmp_path / "t.db.v0.bak", "SELECT * FROM a") == [(1, "x")]


def test_a_database_with_broken_references_is_not_adopted(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(FIRST + B_POINTS_TO_A + "INSERT INTO b VALUES (1, 7);")
    with pytest.raises(RuntimeError, match=r"1 rows pointing .* in b"):
        migrate(path, _folder(tmp_path, FIRST + B_POINTS_TO_A))


@pytest.mark.parametrize("names", [["0002_b.sql"], ["0001_a.sql", "0003_c.sql"], ["0001_a.sql", "0001_b.sql"]])
def test_migrations_with_gaps_or_repeats_are_refused(tmp_path: Path, names: list[str]) -> None:
    for name in names:
        (tmp_path / name).write_text(FIRST, encoding="utf-8")
    with pytest.raises(RuntimeError, match="numbered"):
        migrate(tmp_path / "t.db", tmp_path)


def test_an_unfinished_statement_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="middle of a statement"):
        migrate(tmp_path / "t.db", _folder(tmp_path, FIRST + "CREATE TABLE b (id INTEGER)"))


def test_a_copy_taken_with_the_database_open_is_complete_and_old_ones_go(tmp_path: Path) -> None:
    path, copies = tmp_path / "tutor.db", tmp_path / "copies"
    migrate(path, _folder(tmp_path, FIRST))
    assert _run(path, "PRAGMA journal_mode") == [("wal",)]
    copies.mkdir()
    for stamp in ("20260101-000000", "20260102-000000"):
        (copies / f"tutor-{stamp}.db").touch()
    (copies / "notes.txt").touch()
    with closing(sqlite3.connect(path)) as server:
        server.execute("INSERT INTO a VALUES (1, 'x')")
        server.commit()  # still in the -wal file
        copy = backup(path, copies, keep=2)
    assert _run(copy, "SELECT * FROM a") == [(1, "x")]
    assert sorted(p.name for p in copies.iterdir()) == ["notes.txt", "tutor-20260102-000000.db", copy.name]


def test_the_copy_just_made_stays_even_if_the_clock_was_ahead(tmp_path: Path) -> None:
    path, copies = tmp_path / "tutor.db", tmp_path / "copies"
    migrate(path, _folder(tmp_path, FIRST))
    copies.mkdir()
    for year in ("2998", "2999"):
        (copies / f"tutor-{year}0101-000000.db").touch()
    copy = backup(path, copies, keep=2)
    assert {p.name for p in copies.iterdir()} == {copy.name, "tutor-29990101-000000.db"}


def test_there_is_nothing_to_copy_without_a_database(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        backup(tmp_path / "wrong.db", tmp_path / "copies", keep=1)
    assert not (tmp_path / "wrong.db").exists()


async def _sqlite(tmp_path: Path) -> SQLModelSessionProvider:
    engine = make_engine(f"sqlite+aiosqlite:///{(tmp_path / 'class.db').as_posix()}")
    await migrate_if_sqlite(engine)
    return SQLModelSessionProvider(engine)


async def test_references_are_enforced(tmp_path: Path) -> None:
    provider = await _sqlite(tmp_path)
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        async with provider.begin() as db:
            await db.execute(text("INSERT INTO accesses VALUES ('digest', 'nobody', 'nothing', 'student', 1, 2)"))
    await provider.engine.dispose()


async def test_a_class_entering_at_once_is_stored_whole(tmp_path: Path) -> None:
    provider = await _sqlite(tmp_path)
    people = SQLModelParticipantRepository(provider)

    async def enter(student: int) -> str:
        person = Participant.enrol("atenea", str(student), 1.0)
        return (await people.known_as(person)).id

    ids = await asyncio.gather(*[enter(n % 60) for n in range(180)])  # each student three times at once
    assert len(set(ids)) == 60
    async with provider.begin() as db:
        assert (await db.execute(text("SELECT count(*) FROM participants"))).scalar_one() == 60
    await provider.engine.dispose()
