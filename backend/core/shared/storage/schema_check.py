from sqlalchemy import Connection, inspect
from sqlmodel import SQLModel

# The one table the server starts without: the live hints of Troba l'error, whose migration may come after the deploy.
OPTIONAL_TABLE = "mistake_asked_hints"


def stored_columns(connection: Connection) -> dict[str, dict[str, bool]]:
    """Every table of the database, with whether each column may be null."""
    inspector = inspect(connection)
    return {t: {c["name"]: c["nullable"] for c in inspector.get_columns(t)} for t in inspector.get_table_names()}


def lacks(connection: Connection) -> list[str]:
    """The tables and columns the code reads that the database does not have: it is older than the code. Being ahead is
    fine, as migrations are applied first."""
    stored = stored_columns(connection)
    missing: list[str] = []
    for table in sorted(SQLModel.metadata.tables.values(), key=lambda t: t.name):
        if table.name not in stored:
            missing.append(table.name)
            continue
        missing += [f"{table.name}.{c.name}" for c in table.columns if c.name not in stored[table.name]]
    return missing
