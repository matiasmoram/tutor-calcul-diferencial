import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from core.shared.storage.session_provider import SQLModelSessionProvider, make_engine, migrate_if_sqlite
from core.shared.storage.table_registry import register_all_tables

# Before the server or a script is imported: a developer's .env is not part of the tests.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
pytest_plugins = ["tests.fixtures.app_start"]

register_all_tables()


# CI runs the storage tests against Postgres too (the service on Render): JSONB, psycopg rowcounts, FK cascades.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@pytest.hookimpl(tryfirst=True)  # before pytest applies `-m`
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "session_provider" in getattr(item, "fixturenames", ()):
            item.add_marker("storage")


@pytest.fixture(scope="session")
def postgres_url() -> str | None:
    """TEST_DATABASE_URL; in parallel, a database of its own for each worker."""
    if not TEST_DATABASE_URL:
        return None
    url = make_url(TEST_DATABASE_URL)
    if worker := os.getenv("PYTEST_XDIST_WORKER"):
        server = create_engine(url, isolation_level="AUTOCOMMIT")
        url = url.set(database=f"{url.database}_{worker}")
        with server.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}"'))
            connection.execute(text(f'CREATE DATABASE "{url.database}"'))
        server.dispose()
    return url.render_as_string(hide_password=False)


@pytest.fixture
async def session_provider(tmp_path, postgres_url: str | None) -> AsyncIterator[SQLModelSessionProvider]:
    """A real database with every registered table, empty for each test: SQLite, or TEST_DATABASE_URL."""
    engine = make_engine(postgres_url or f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}")
    if postgres_url:
        async with engine.begin() as connection:
            await connection.run_sync(SQLModel.metadata.drop_all)
            await connection.run_sync(SQLModel.metadata.create_all)
    else:
        await migrate_if_sqlite(engine)  # as the server does
    yield SQLModelSessionProvider(engine)
    await engine.dispose()


@pytest.fixture
async def db_session(session_provider: SQLModelSessionProvider) -> AsyncIterator[AsyncSession]:
    async with session_provider.begin() as session:
        yield session
