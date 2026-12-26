import asyncio
import functools
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from pathlib import Path
from types import CoroutineType
from typing import Any, Concatenate

from loguru import logger
from sqlalchemy import JSON, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession

from core.shared.storage.sqlite_file import BUSY_TIMEOUT_S, migrate

# JSON documents: JSONB on Postgres, JSON (text) on SQLite.
JsonColumn = JSON().with_variant(JSONB(), "postgresql")

# For a query over many large documents: only these are in memory while it is read.
ROWS_AT_ONCE = 100


def make_engine(url: str) -> AsyncEngine:
    if url.startswith("sqlite"):
        engine = create_async_engine(url, connect_args={"timeout": BUSY_TIMEOUT_S})
        event.listen(engine.sync_engine, "connect", _enforce_foreign_keys)
        return engine
    # Supabase's transaction pooler (port 6543) hands each transaction a different server connection, so
    # psycopg's automatic prepared statements collide ("prepared statement _pg3_0 already exists").
    return create_async_engine(
        url, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args={"prepare_threshold": None}
    )


def _enforce_foreign_keys(connection: Any, _record: object) -> None:
    """SQLite checks references, and deletes in cascade, only on the connections that ask for it."""
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


class SQLModelSessionProvider:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[AsyncSession]:
        """One transaction: committed on success, rolled back on any exception."""
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            try:
                yield session
            except BaseException:
                await _to_the_end(session.rollback())
                raise
            await _to_the_end(session.commit())


async def _to_the_end(work: Coroutine[Any, Any, None]) -> None:
    """Runs `work` whole even if the caller is cancelled, once or more (a deadline, a student who leaves), and only then
    lets the cancellation through. A connection cancelled while it goes back to the pool never gets there, and with a
    few of those the server runs out of them."""
    task = asyncio.ensure_future(work)
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError as e:
            cancelled = e
    if cancelled:
        # The caller sees the cancellation: what went wrong with the work, if anything did, is only told here.
        if not task.cancelled() and (failed := task.exception()):
            logger.error("a cancelled request's transaction did not end well ({})", type(failed).__name__)
        raise cancelled
    task.result()


class BaseSQLModelRepository:
    def __init__(self, provider: SQLModelSessionProvider) -> None:
        self._provider = provider


def with_session[R: BaseSQLModelRepository, **P, T](
    method: Callable[Concatenate[R, AsyncSession, P], CoroutineType[Any, Any, T]],
) -> Callable[Concatenate[R, P], CoroutineType[Any, Any, T]]:
    """Runs the repository method inside a session from the repository's provider."""

    @functools.wraps(method)
    async def wrapper(self: R, *args: P.args, **kwargs: P.kwargs) -> T:
        async with self._provider.begin() as session:
            return await method(self, session, *args, **kwargs)

    return wrapper


async def migrate_if_sqlite(engine: AsyncEngine) -> list[str]:
    """A SQLite file is created or migrated on start: one server owns it, and nobody else can run its migrations.
    Postgres gets supabase/migrations by hand, before the deploy. Returns the migrations applied."""
    if engine.url.get_backend_name() != "sqlite":
        return []
    if not engine.url.database:
        raise ValueError("an in-memory SQLite database cannot be migrated: give it a file")
    return await asyncio.to_thread(migrate, Path(engine.url.database))
