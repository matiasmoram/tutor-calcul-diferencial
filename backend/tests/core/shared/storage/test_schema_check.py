"""A database older than the code is noticed at the start, not by the first student."""

from sqlalchemy import text

from core.shared.storage.schema_check import lacks
from core.shared.storage.session_provider import SQLModelSessionProvider


async def _lacks(provider: SQLModelSessionProvider) -> list[str]:
    async with provider.engine.connect() as connection:
        return await connection.run_sync(lacks)


async def test_a_database_with_every_table_and_column_lacks_nothing(session_provider: SQLModelSessionProvider) -> None:
    assert await _lacks(session_provider) == []


async def test_a_missing_column_and_a_missing_table_are_named(session_provider: SQLModelSessionProvider) -> None:
    async with session_provider.engine.begin() as db:
        await db.execute(text("DROP TABLE launch_nonces"))
        await db.execute(text("ALTER TABLE llm_calls DROP COLUMN cached_tokens"))
    assert await _lacks(session_provider) == ["launch_nonces", "llm_calls.cached_tokens"]


async def test_what_the_code_does_not_know_is_no_problem(session_provider: SQLModelSessionProvider) -> None:
    """The database may be ahead of the code: a migration goes first."""
    async with session_provider.engine.begin() as db:
        await db.execute(text("ALTER TABLE llm_calls ADD COLUMN from_the_future INTEGER"))
        await db.execute(text("CREATE TABLE table_from_the_future (id INTEGER)"))
    try:
        assert await _lacks(session_provider) == []
    finally:
        async with session_provider.engine.begin() as db:
            await db.execute(text("DROP TABLE table_from_the_future"))
