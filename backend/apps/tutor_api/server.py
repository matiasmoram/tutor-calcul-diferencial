"""The tutor's HTTP API and static frontend. Composition root: the only place that builds concretes."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine

from apps.tutor_api.body_limit import BodySizeLimit
from apps.tutor_api.dependencies import AppState
from apps.tutor_api.endpoints import access as access_endpoints
from apps.tutor_api.endpoints import config as config_endpoints
from apps.tutor_api.endpoints import connections as connection_endpoints
from apps.tutor_api.endpoints import counterexamples as counterexample_endpoints
from apps.tutor_api.endpoints import course as course_endpoints
from apps.tutor_api.endpoints import exports as export_endpoints
from apps.tutor_api.endpoints import mistakes as mistakes_endpoints
from apps.tutor_api.endpoints import proofs as proof_endpoints
from apps.tutor_api.endpoints import quizzes as quiz_endpoints
from apps.tutor_api.endpoints import reports as report_endpoints
from apps.tutor_api.endpoints import statistics as statistics_endpoints
from apps.tutor_api.endpoints import tutoring as tutoring_endpoints
from apps.tutor_api.rate_limiter import RateLimiter
from core.access.application.allowance_keeper import AllowanceKeeper
from core.access.domain.exceptions import AllowanceSpentException, AnswersSpentException, GenerationsSpentException
from core.connections.infra.authored_files import BROKEN_FILE, SHOWN_FILE, load_broken_results, load_shown_solutions
from core.counterexamples.domain.entities.spec import SpecCatalog
from core.counterexamples.infra.pool_property_checker import PoolPropertyChecker, VerdictCache
from core.counterexamples.infra.yaml_spec_source import YamlSpecSource
from core.course.domain.services.course_map import CourseMap
from core.course.infra.graph_files import GRAPH_FILE, NOTIONS_FILE, load_graph, load_notions
from core.course.infra.yaml_course_source import YamlCourseSource
from core.mistakes.application.pregenerated_importer import PregeneratedImporter as MistakesImporter
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from core.mistakes.infra.sqlmodel_repository import (
    SQLModelAskedHintRepository,
    SQLModelMistakeExerciseRepository,
    SQLModelMistakeSessionRepository,
)
from core.mistakes.infra.unkept_hints import UnkeptHints
from core.proofs.infra.yaml_proof_source import YamlProofSource
from core.quizzes.application.pregenerated_importer import PregeneratedImporter as QuizzesImporter
from core.quizzes.infra.json_quiz_files import JsonQuizFiles
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizRepository, SQLModelQuizSessionRepository
from core.shared.domain.clock import SystemClock
from core.shared.domain.exceptions import DomainException
from core.shared.domain.single_flight import SingleFlight
from core.shared.llm.client import LLMClient, Stage
from core.shared.llm.infra.factory import make_llm_client
from core.shared.llm.infra.logged_client import LoggedLLMClient
from core.shared.llm.infra.retrying_client import RetryingLLMClient
from core.shared.llm_calls.infra.sqlmodel_repository import SQLModelLLMCallRepository
from core.shared.math.infra.sympy_pool import SympyCheckPool
from core.shared.storage.schema_check import lacks
from core.shared.storage.session_provider import SQLModelSessionProvider, make_engine, migrate_if_sqlite
from core.shared.storage.table_registry import register_all_tables
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository
from settings import BACKEND_DIR, ROOT_DIR, Config

FRONTEND_DIR = ROOT_DIR / "frontend"
SOURCES_DIR = ROOT_DIR / "sources"
# Request bodies: a notebook photo (base64, PhotoRequest) is the only large one.
MAX_BODY = 256 * 1024
MAX_PHOTO_BODY = 10 * 1024 * 1024
EXPORT_PAGES_PER_MINUTE = 60
HINTS_TABLE = "mistake_asked_hints"
PHOTO_ROUTE = r"/api/sessions/[^/]+/transcripcio"


async def _seed_generated(sessions: SQLModelSessionProvider) -> None:
    """Every start imports the pre-generated documents and quizzes (backend/generats) the database lacks: a first start,
    or a deploy that added files. Assumes one server process (the Dockerfile runs one worker); with several, run
    `scripts/db.py import-generats` as a deploy step instead."""
    generated = BACKEND_DIR / "generats"
    await MistakesImporter(
        JsonFileMistakeSource(generated / "errades"), SQLModelMistakeExerciseRepository(sessions)
    ).import_missing()
    await QuizzesImporter(JsonQuizFiles(generated / "afirmacions"), SQLModelQuizRepository(sessions)).import_missing()


def _check_startup(cfg: Config) -> None:
    """Before any database work. In production, settings it cannot serve students with refuse the start; locally they
    are warnings."""
    problems = cfg.startup_problems()
    if cfg.PRODUCTION and problems:
        raise RuntimeError("Refusing to start in production (TUTOR_PRODUCCIO or RENDER is set): " + "; ".join(problems))
    for problem in problems:
        logger.warning(problem)
    if not cfg.PROFESSOR_KEY and not cfg.DEMO_MODE:
        logger.warning("No TUTOR_CLAU_PROFESSOR and no TUTOR_DEMO=1: solutions and traces are hidden from everyone.")


async def _check_schema(engine: AsyncEngine) -> bool:
    """A database older than the code refuses the start: otherwise /health would answer and every session fail. The
    table of the hints of Troba l'error is the exception, for whoever applies its migration after the deploy: says
    whether it is there."""
    async with engine.connect() as connection:
        missing = await connection.run_sync(lacks)
    keeps_hints = HINTS_TABLE not in missing
    if not keeps_hints:
        missing.remove(HINTS_TABLE)
        logger.warning("The database lacks {}: Troba l'error gives the stored hints only", HINTS_TABLE)
    if missing:
        raise RuntimeError(
            f"The database lacks {', '.join(missing)}. On Postgres, apply the pending "
            "supabase/migrations; on SQLite, a migration is missing (docs/architecture.md)"
        )
    return keeps_hints


def _effective_config(cfg: Config, llm: LLMClient) -> str:
    """Never an API key or a database credential."""
    models = ",".join(f"{stage}={llm.model_for(stage)}" for stage in Stage)
    return (
        f"provider={cfg.LLM_PROVIDER} models={models} database={_database_label(cfg.async_database_url)} "
        f"production={_on(cfg.PRODUCTION)} demo={_on(cfg.DEMO_MODE)} "
        f"professor_key={'set' if cfg.PROFESSOR_KEY else 'unset'} generation={cfg.GENERATION_POLICY} "
        f"generations_per_day={cfg.GENERATIONS_PER_DAY or 'off'} answers_per_day={cfg.ANSWERS_PER_DAY or 'off'} "
        f"launch_url={cfg.launch_url or 'off'}"
    )


def _database_label(url: str) -> str:
    """The database kind and where it lives, without the user or the password."""
    parsed = make_url(url)
    kind = parsed.get_backend_name()
    if kind == "sqlite":
        return f"sqlite:{parsed.database}"
    host = parsed.host if parsed.port is None else f"{parsed.host}:{parsed.port}"
    return f"{kind}@{host}/{parsed.database}"


def _on(flag: bool) -> str:
    return "on" if flag else "off"


async def _warm_sympy(pool: SympyCheckPool, verdicts: VerdictCache, catalog: SpecCatalog, warm_cache: bool) -> None:
    try:
        await pool.start()
        if warm_cache:
            await PoolPropertyChecker(pool, verdicts).warm(catalog)
    except Exception:  # best effort: the checks still run, only colder
        logger.exception("sympy warm-up failed")
    else:
        logger.info("sympy warm-up done")


def _domain_error(request: Request, exc: Exception) -> JSONResponse:
    """A domain exception's `error_code` is its HTTP status. The reason of a fault goes to the log, not to the page.
    `camp` is the field of the request it is about, if any."""
    assert isinstance(exc, DomainException)
    if exc.error_code >= 500:
        logger.warning("{} {} failed: {}", request.method, request.url.path, exc)
    field = {} if exc.field is None else {"camp": exc.field}
    headers = {"Retry-After": str(exc.retry_after_s)} if isinstance(exc, AllowanceSpentException) else None
    return JSONResponse({"detail": exc.message, **field}, status_code=exc.error_code, headers=headers)


def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    """Location and message only: FastAPI's default 422 echoes the invalid input, and a lone surrogate in it cannot
    be encoded (a 500 instead of the 422). A surrogate in a dict key is replaced, so `loc` is always printable."""
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"loc": [_printable(part) for part in e.get("loc", ())], "msg": _printable(e.get("msg", "")), "type": e["type"]}
        for e in exc.errors()
    ]
    return JSONResponse({"detail": errors}, status_code=422)


def _printable(value: object) -> object:
    if isinstance(value, str):
        return value.encode("utf-8", "replace").decode("utf-8")
    return value


def create_app(config: Config | None = None, llm: LLMClient | None = None) -> FastAPI:
    """`llm` replaces the configured provider (tests pass the scripted fake); every call is still logged."""

    cfg = config or Config()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _check_startup(cfg)
        inner = llm or make_llm_client(cfg, allow_missing_key=not cfg.PRODUCTION)
        logger.info("config: {}", _effective_config(cfg, inner))
        engine = make_engine(cfg.async_database_url)
        register_all_tables()
        if applied := await migrate_if_sqlite(engine):
            logger.info("database migrations applied: {}", ", ".join(applied))
        keeps_hints = await _check_schema(engine)
        sessions = SQLModelSessionProvider(engine)
        # The course is read-only authored content shipped in the image: loaded from the YAML on every start, so a
        # deploy with edited sheets serves them at once (the database holds only what the app produces).
        course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
        broken_results = load_broken_results(BACKEND_DIR / BROKEN_FILE)
        broken_results.check(course)
        counterexamples = YamlSpecSource(BACKEND_DIR / "contraexemples" / "reptes.yaml").load()
        counterexamples.check_theory(course.theory)  # a challenge citing a missing item fails the start-up
        proofs = YamlProofSource(BACKEND_DIR / "demostracions").load()
        proofs.check_references(course.theory, course.misconceptions)
        await _seed_generated(sessions)
        logged = LoggedLLMClient(inner, SQLModelLLMCallRepository(sessions), log_prompts=cfg.LOG_PROMPTS)
        sympy = SympyCheckPool(max_workers=cfg.SYMPY_WORKERS, memory_limit_mb=cfg.SYMPY_WORKER_MEMORY_MB)
        verdicts = VerdictCache()
        asked_hints = SQLModelAskedHintRepository(sessions) if keeps_hints else UnkeptHints()
        mistakes, quizzes = SQLModelMistakeSessionRepository(sessions), SQLModelQuizSessionRepository(sessions)
        # Spawns the workers and decides the authored examples in the background: /health answers meanwhile.
        warm_up = asyncio.create_task(_warm_sympy(sympy, verdicts, counterexamples, cfg.SYMPY_WARM_CACHE))
        app.state.tutor = AppState(
            config=cfg,
            sessions=sessions,
            asked_hints=asked_hints,
            course=course,
            course_map=CourseMap(course, load_graph(BACKEND_DIR / "graf" / GRAPH_FILE)),
            notions=load_notions(BACKEND_DIR / "graf" / NOTIONS_FILE),
            broken_results=broken_results,
            shown_solutions=load_shown_solutions(BACKEND_DIR / SHOWN_FILE),
            llm=RetryingLLMClient(logged),
            limiter=RateLimiter(cfg.MODEL_REQUESTS_PER_MINUTE),
            global_limiter=RateLimiter(cfg.MODEL_REQUESTS_PER_MINUTE_GLOBAL),
            generation_allowance=AllowanceKeeper(
                cfg.GENERATIONS_PER_DAY,
                [mistakes.generations_since, quizzes.generations_since],
                GenerationsSpentException,
                SystemClock(),
            ),
            answer_allowance=AllowanceKeeper(
                cfg.ANSWERS_PER_DAY,
                [
                    SQLModelTutorSessionRepository(sessions).answers_since,
                    mistakes.gradings_since,
                    asked_hints.live_since,
                    quizzes.gradings_since,
                ],
                AnswersSpentException,
                SystemClock(),
            ),
            sympy=sympy,
            counterexamples=counterexamples,
            verdict_cache=verdicts,
            proofs=proofs,
            quiz_generations=SingleFlight(),
            mistake_generations=SingleFlight(),
            export_limiter=RateLimiter(EXPORT_PAGES_PER_MINUTE),
        )
        yield
        warm_up.cancel()
        await asyncio.gather(warm_up, return_exceptions=True)
        sympy.close()
        await engine.dispose()

    # The API schema and its explorer only in demo mode: in production they would map every route for anyone.
    docs = cfg.DEMO_MODE
    app = FastAPI(
        title="Tutor socràtic — Càlcul Diferencial",
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.add_exception_handler(DomainException, _domain_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_middleware(BodySizeLimit, default=MAX_BODY, by_path=[(PHOTO_ROUTE, MAX_PHOTO_BODY)])
    for module in (
        access_endpoints,
        config_endpoints,
        course_endpoints,
        tutoring_endpoints,
        mistakes_endpoints,
        quiz_endpoints,
        counterexample_endpoints,
        proof_endpoints,
        connection_endpoints,
        export_endpoints,
        statistics_endpoints,
        report_endpoints,
    ):
        app.include_router(module.router)

    @app.get("/health", include_in_schema=False)
    async def health() -> dict[str, str]:
        """Liveness for the platform's health check: answers once startup (course, database) has finished."""
        return {"status": "ok"}

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)  # HEAD: uptime monitors
    async def index() -> FileResponse:
        # Always revalidate the shell page so new asset versions (?v=N) are picked up.
        return FileResponse(FRONTEND_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
    app.mount("/pdf", StaticFiles(directory=SOURCES_DIR), name="pdf")
    return app


load_dotenv(ROOT_DIR / ".env")
app = create_app()
