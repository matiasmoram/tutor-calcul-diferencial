"""A transaction ends whole, and gives its connection back, whatever happens to the request it serves."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy import event, text
from sqlalchemy.pool import QueuePool

from core.shared.storage.session_provider import SQLModelSessionProvider, make_engine

INSERT = text("INSERT INTO a VALUES (1)")


@pytest.fixture
async def provider(tmp_path: Path) -> AsyncIterator[SQLModelSessionProvider]:
    provider = SQLModelSessionProvider(make_engine(f"sqlite+aiosqlite:///{(tmp_path / 't.db').as_posix()}"))
    async with provider.begin() as db:
        await db.execute(text("CREATE TABLE a (id INTEGER)"))
    yield provider
    await provider.engine.dispose()


async def _rows(provider: SQLModelSessionProvider) -> int:
    async with provider.begin() as db:
        return (await db.execute(text("SELECT count(*) FROM a"))).scalar_one()


async def test_an_error_undoes_the_transaction(provider: SQLModelSessionProvider) -> None:
    with pytest.raises(ZeroDivisionError):
        async with provider.begin() as db:
            await db.execute(INSERT)
            raise ZeroDivisionError
    assert await _rows(provider) == 0


@pytest.mark.parametrize("fails", [False, True])
async def test_a_request_cancelled_as_its_transaction_ends_gives_the_connection_back(
    provider: SQLModelSessionProvider, fails: bool
) -> None:
    async def request() -> None:
        async with provider.begin() as db:
            await db.execute(INSERT)
            if fails:
                raise ZeroDivisionError

    task = asyncio.create_task(request())
    # The connection is on its way back to the pool: the cancellation arrives at the next thing awaited there.
    event.listen(provider.engine.sync_engine, "reset", lambda *_: task.cancel(), once=True)
    with pytest.raises(asyncio.CancelledError):
        await task
    pool = provider.engine.sync_engine.pool
    assert isinstance(pool, QueuePool) and pool.checkedout() == 0
    assert await _rows(provider) == (0 if fails else 1)


async def test_a_second_cancellation_waits_for_the_end_too(provider: SQLModelSessionProvider) -> None:
    async def request() -> None:
        async with provider.begin() as db:
            await db.execute(INSERT)

    def cancel_twice(*_: object) -> None:
        task.cancel()
        asyncio.get_running_loop().call_soon(task.cancel)

    task = asyncio.create_task(request())
    event.listen(provider.engine.sync_engine, "commit", cancel_twice, once=True)
    with pytest.raises(asyncio.CancelledError):
        await task
    pool = provider.engine.sync_engine.pool
    assert isinstance(pool, QueuePool) and pool.checkedout() == 0
    assert await _rows(provider) == 1
