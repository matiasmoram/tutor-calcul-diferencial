"""A start of the app without its slow part, which is the same for every test: reading the course from its YAML, seeding
the database and spawning a sympy worker. The tests about the start itself do not use it."""

import asyncio
import shutil
from functools import partial
from pathlib import Path

import pytest

from apps.tutor_api import server
from core.course.infra.yaml_course_source import YamlCourseSource
from core.shared.math.infra.sympy_pool import SympyCheckPool
from core.shared.storage.session_provider import SQLModelSessionProvider, make_engine, migrate_if_sqlite
from tests.fixtures.course import authored_course


def _sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path.as_posix()}"


async def _seed(path: Path) -> None:
    engine = make_engine(_sqlite_url(path))
    await migrate_if_sqlite(engine)
    await server._seed_generated(SQLModelSessionProvider(engine))
    await engine.dispose()  # the last connection leaves everything in the one file


@pytest.fixture(scope="session")
def seeded_database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The database a first start leaves, made by the same functions."""
    path = tmp_path_factory.mktemp("seeded") / "seeded.db"
    asyncio.run(_seed(path))
    return path


@pytest.fixture
def ready_to_start(seeded_database: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The app of this test starts on its own copy of the seeded database, with the course already read and the sympy
    checks in this process."""

    async def already_seeded(_: SQLModelSessionProvider) -> None: ...

    shutil.copyfile(seeded_database, tmp_path / "api.db")
    monkeypatch.setenv("DATABASE_URL", _sqlite_url(tmp_path / "api.db"))
    course = authored_course()  # read before its loader is replaced
    monkeypatch.setattr(YamlCourseSource, "load", lambda _: course)
    monkeypatch.setattr(server, "_seed_generated", already_seeded)
    monkeypatch.setattr(server, "SympyCheckPool", partial(SympyCheckPool, in_process=True))
