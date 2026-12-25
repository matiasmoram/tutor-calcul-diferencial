"""The SQLite database file: its versioned schema, and safe copies of it.

A schema change is a numbered file in `migrations/`. `PRAGMA user_version` holds the number of the last one applied.
"""

import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
# How long a connection waits for another one's write.
BUSY_TIMEOUT_S = 30.0

type Columns = set[tuple[str, str]]


def migrate(path: Path, folder: Path = MIGRATIONS_DIR) -> list[str]:
    """Creates the database or brings it to the last migration; returns the names of the files applied.

    All pending files are one transaction: either every one is applied or the database stays as it was. A database that
    already held something is first copied beside itself (`<name>.v<version>.bak`)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    files = _files(folder)
    with closing(_connect(path)) as db:
        # Readers go on while one connection writes, and a copy can be taken with the server running. Kept in the file.
        db.execute("PRAGMA journal_mode = WAL")
        if _pending(db, files) and _columns(db):
            copy_to(path, path.with_name(f"{path.name}.v{_version(db)}.bak"))
        # A migration that rebuilds a table must drop the old one without its references cascading. No effect inside a
        # transaction, so it goes before.
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("BEGIN IMMEDIATE")
        try:
            applied = _apply(db, files)
        except BaseException:
            db.execute("ROLLBACK")
            raise
        db.execute("COMMIT")
    return applied


def backup(path: Path, folder: Path, keep: int) -> Path:
    """A copy of the database in `folder`, taken with the server running, and only the `keep` latest ones left there."""
    if keep < 1:
        raise ValueError("keep at least one copy")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{path.stem}-{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}.db"
    copy_to(path, target)
    others = sorted(set(folder.glob(f"{path.stem}-{'[0-9]' * 8}-{'[0-9]' * 6}.db")) - {target}, reverse=True)
    for old in others[keep - 1 :]:
        old.unlink()
    return target


def copy_to(path: Path, target: Path) -> None:
    """A complete, checked copy in a single file. Copying the database file by hand would miss what is still in its
    `-wal` file. `target` appears only once the copy is good."""
    if not path.is_file():
        raise FileNotFoundError(path)
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    try:
        with closing(_connect(path)) as source, closing(_connect(partial)) as copy:
            source.backup(copy)
            copy.execute("PRAGMA journal_mode = DELETE")
            [(state,)] = copy.execute("PRAGMA integrity_check(1)").fetchall()
        if state != "ok":
            raise sqlite3.DatabaseError(f"the copy of {path} is damaged: {state}")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def _connect(path: Path) -> sqlite3.Connection:
    """Without the driver's own transactions: here BEGIN and COMMIT are written."""
    return sqlite3.connect(path, timeout=BUSY_TIMEOUT_S, isolation_level=None)


def _files(folder: Path) -> dict[int, Path]:
    paths = sorted(folder.glob("*.sql"))
    numbers = [int(p.name.split("_")[0]) for p in paths]
    if numbers != list(range(1, len(paths) + 1)):
        raise RuntimeError(f"the migrations of {folder} must be numbered 0001, 0002... without gaps or repeats")
    return dict(zip(numbers, paths, strict=True))


def _version(db: sqlite3.Connection) -> int:
    return db.execute("PRAGMA user_version").fetchone()[0]


def _pending(db: sqlite3.Connection, files: dict[int, Path]) -> list[int]:
    return [number for number in files if number > _version(db)]


def _apply(db: sqlite3.Connection, files: dict[int, Path]) -> list[str]:
    if _version(db) == 0 and _columns(db):
        _adopt(db, files[1])
    pending = _pending(db, files)
    for number in pending:
        for statement in _statements(files[number].read_text(encoding="utf-8")):
            db.execute(statement)
        db.execute(f"PRAGMA user_version = {number}")
    if pending and (broken := db.execute("PRAGMA foreign_key_check").fetchall()):
        raise RuntimeError(
            f"the migrations leave {len(broken)} rows pointing to rows that do not exist, in {_tables(broken)}"
        )
    return [files[number].name for number in pending]


def _adopt(db: sqlite3.Connection, first: Path) -> None:
    """A database from before versions: with everything the first migration creates, it is at version 1."""
    with closing(sqlite3.connect(":memory:")) as empty:
        empty.executescript(first.read_text(encoding="utf-8"))
        expected = _columns(empty)
    if missing := sorted(f"{table}.{column}" for table, column in expected - _columns(db)):
        raise RuntimeError(
            f"The database is older than its first migration: it lacks {', '.join(missing)}. Put a newer copy "
            "back or, if nothing in it matters, delete the file to start over (docs/deploy.md)"
        )
    if broken := db.execute("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError(
            f"The database has {len(broken)} rows pointing to rows that do not exist, in {_tables(broken)}"
        )
    db.execute("PRAGMA user_version = 1")


def _tables(broken: list[tuple[str, int, str, int]]) -> str:
    """The tables of what `PRAGMA foreign_key_check` found."""
    return ", ".join(sorted({row[0] for row in broken}))


def _columns(db: sqlite3.Connection) -> Columns:
    return set(
        db.execute(
            "SELECT m.name, c.name FROM sqlite_master m, pragma_table_info(m.name) c "
            "WHERE m.type = 'table' AND m.name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
        )
    )


def _statements(script: str) -> Iterator[str]:
    """One by one: `executescript` would commit the transaction first."""
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            yield statement
            statement = ""
    if any(line.strip() and not line.strip().startswith("--") for line in statement.splitlines()):
        raise ValueError(f"a migration ends in the middle of a statement: {statement.strip()[:80]}")
