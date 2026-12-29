import hmac
from collections.abc import Iterator
from contextlib import AbstractAsyncContextManager, contextmanager
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from loguru import logger

from apps.tutor_api.rate_limiter import RateLimiter
from core.access.application.access_resolver import AccessResolver, EnteredActivity
from core.access.application.allowance_keeper import AllowanceKeeper
from core.access.application.export_key_resolver import ExportKeyResolver
from core.access.domain.exceptions import (
    AccessEndedException,
    ProfessorsOnlyException,
)
from core.access.domain.values.export_token import EXPORT_PREFIX
from core.access.domain.values.viewer import Viewer
from core.access.infra.sqlmodel_repository import (
    SQLModelAccessRepository,
    SQLModelActivityRepository,
    SQLModelExportKeyRepository,
)
from core.connections.domain.entities.broken_results import BrokenResults
from core.connections.domain.entities.material import ShownSolutions
from core.counterexamples.domain.entities.spec import SpecCatalog
from core.counterexamples.infra.pool_property_checker import VerdictCache
from core.course.domain.entities.course import Course
from core.course.domain.entities.notion import Notion
from core.course.domain.services.course_map import CourseMap
from core.mistakes.application.mistake_exercise_provider import MistakeGenerations
from core.mistakes.domain.repository import AskedHintRepository
from core.proofs.domain.entities.proof import ProofCatalog
from core.quizzes.application.quiz_provider import QuizGenerations
from core.shared.domain.clock import SystemClock
from core.shared.domain.exceptions import DomainException
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.llm.client import LLMClient
from core.shared.math.infra.sympy_pool import SympyCheckPool
from core.shared.storage.session_provider import SQLModelSessionProvider
from settings import Config, api_key_variable


@dataclass
class AppState:
    """Process-wide objects built once by the server's lifespan (the composition root)."""

    config: Config
    sessions: SQLModelSessionProvider
    asked_hints: AskedHintRepository  # of Troba l'error; it keeps none until the database has their table
    course: Course
    course_map: CourseMap  # the knowledge graph, as a student may see it
    notions: list[Notion]  # how the course calls its notions and its results
    broken_results: BrokenResults  # what each mistake breaks, read by a person
    shown_solutions: ShownSolutions  # the challenges solved in what a student reads elsewhere
    llm: LLMClient
    limiter: RateLimiter  # per client
    global_limiter: RateLimiter  # all clients together, for the endpoints that pay a model
    generation_allowance: AllowanceKeeper  # exercises generated for each student in a day
    answer_allowance: AllowanceKeeper  # turns, photos, gradings and hints of each student in a day
    sympy: SympyCheckPool  # one long-lived pool of sympy worker processes for the whole server
    counterexamples: SpecCatalog
    verdict_cache: VerdictCache  # the counterexample verdicts already decided, shared by every request
    proofs: ProofCatalog
    quiz_generations: QuizGenerations  # one generation per source and difficulty at a time, process-wide
    mistake_generations: MistakeGenerations  # the same for "Troba l'error" documents
    export_limiter: RateLimiter  # export pages per scope


def get_state(request: Request) -> AppState:
    return request.app.state.tutor


def get_config(state: AppState = Depends(get_state)) -> Config:
    return state.config


def get_course(state: AppState = Depends(get_state)) -> Course:
    return state.course


def get_course_map(state: AppState = Depends(get_state)) -> CourseMap:
    return state.course_map


def get_notions(state: AppState = Depends(get_state)) -> list[Notion]:
    return state.notions


def get_counterexamples(state: AppState = Depends(get_state)) -> SpecCatalog:
    return state.counterexamples


def get_proofs(state: AppState = Depends(get_state)) -> ProofCatalog:
    return state.proofs


def get_session_provider(state: AppState = Depends(get_state)) -> SQLModelSessionProvider:
    return state.sessions


def get_asked_hints(state: AppState = Depends(get_state)) -> AskedHintRepository:
    return state.asked_hints


def get_llm(state: AppState = Depends(get_state)) -> LLMClient:
    return state.llm


def get_sympy_pool(state: AppState = Depends(get_state)) -> SympyCheckPool:
    return state.sympy


def _get_access_resolver(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> AccessResolver:
    return AccessResolver(SQLModelAccessRepository(sessions), SQLModelActivityRepository(sessions), SystemClock())


async def entered_activity(
    request: Request, resolver: AccessResolver = Depends(_get_access_resolver)
) -> EnteredActivity | None:
    """The activity the viewer entered from a learning platform; None for a viewer who did not. A token that opens
    nothing is an error, never an anonymous viewer: the student must know their work is not being recorded as theirs."""
    header = request.headers.get("Authorization")
    return None if header is None else await resolver.resolve(_bearer(header))


def _bearer(header: str) -> str:
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer":
        raise AccessEndedException()
    return token.strip()


def entered_professor(entered: EnteredActivity | None = Depends(entered_activity)) -> EnteredActivity:
    """For what belongs to a professor of an activity, which whoever runs the tool is not."""
    if entered is None or not entered.access.is_professor:
        raise ProfessorsOnlyException()
    return entered


def runs_the_tool(request: Request, config: Config = Depends(get_config)) -> bool:
    """Only requests carrying the professor key see every activity's work and the model setup. Demo mode (TUTOR_DEMO=1, no key) shows
    everything; with neither, nobody does: a missing setting in production must not expose the answer keys."""
    if config.PROFESSOR_KEY:
        # Bytes, not str: compare_digest rejects a str with non-ASCII characters (a TypeError, a 500 on every route).
        # Starlette decodes headers as latin-1, so encoding back gives the bytes the client sent.
        sent = request.headers.get("X-Clau-Professor", "").encode("latin-1")
        return hmac.compare_digest(sent, config.PROFESSOR_KEY.encode("utf-8"))
    return config.DEMO_MODE


def get_viewer(
    operator: bool = Depends(runs_the_tool), entered: EnteredActivity | None = Depends(entered_activity)
) -> Viewer:
    return Viewer(operator=operator, access=entered.access if entered else None)


def is_professor(viewer: Viewer = Depends(get_viewer)) -> bool:
    """Who sees solutions and traces."""
    return viewer.sees_solutions


def _get_export_key_resolver(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> ExportKeyResolver:
    return ExportKeyResolver(SQLModelExportKeyRepository(sessions), SystemClock())


async def export_scope(
    request: Request,
    admin: bool = Depends(runs_the_tool),
    accesses: AccessResolver = Depends(_get_access_resolver),
    keys: ExportKeyResolver = Depends(_get_export_key_resolver),
) -> ReviewScope:
    """Whose sessions this caller may take out: a professor's, or those of the activity a professor's key opens."""
    header = request.headers.get("Authorization", "")
    if not admin and header and _bearer(header).startswith(EXPORT_PREFIX):
        return ReviewScope.of_activity((await keys.resolve(_bearer(header))).activity_id)
    entered = await entered_activity(request, accesses)
    return Viewer(operator=admin, access=entered.access if entered else None).review_scope()


def export_rate_limited(
    scope: ReviewScope = Depends(export_scope), state: AppState = Depends(get_state)
) -> ReviewScope:
    """Pages of the record per minute, per activity (or for whoever runs the tool): one page holds many sessions."""
    if not state.export_limiter.allow(f"export {scope.activity_id or '*'}"):
        raise HTTPException(429, "Massa pàgines seguides. Espera un minut i torna-ho a provar.")
    return scope


def may_generate(viewer: Viewer = Depends(get_viewer), config: Config = Depends(get_config)) -> bool:
    """Whether this request may start a live generation (a document or a quiz): the cost policy TUTOR_GENERACIO."""
    return viewer.may_generate(config.GENERATION_POLICY)


def review_scope(viewer: Viewer = Depends(get_viewer)) -> ReviewScope:
    return viewer.review_scope()


def must_enter(viewer: Viewer = Depends(get_viewer), config: Config = Depends(get_config)) -> bool:
    """Whether this viewer has to enter from the learning platform before practising (TUTOR_ACCES)."""
    return viewer.must_enter(config.ACCESS_POLICY)


def session_owner(viewer: Viewer = Depends(get_viewer), config: Config = Depends(get_config)) -> SessionOwner | None:
    """Whose the practice sessions of this request are: None for an anonymous viewer, where those are allowed."""
    return viewer.session_owner(config.ACCESS_POLICY)


def client_key(request: Request) -> str:
    """The address the rate limits count. Behind the platform's proxy, the rightmost X-Forwarded-For hop: the proxy
    appends the address that connected to it, while everything to its left is whatever the client wrote. Read here
    rather than from `request.client`, which is right only if the proxy's own address is in FORWARDED_ALLOW_IPS
    (Dockerfile); otherwise every student would share the proxy's single budget. Without a proxy in front (local
    development), the header is the client's to forge."""
    forwarded = request.headers.get("X-Forwarded-For", "")
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    if hops:
        return hops[-1]
    return request.client.host if request.client else "?"


def rate_limited(
    request: Request,
    state: AppState = Depends(get_state),
    entered: EnteredActivity | None = Depends(entered_activity),
) -> None:
    """Per client, for the endpoints that cost something (a model call, sympy workers, a stored row): a client over
    its budget gets a 429 before any cost. Who entered from the platform is their own client: a whole class may share
    the campus' address."""
    if not state.limiter.allow(f"participant {entered.access.participant_id}" if entered else client_key(request)):
        raise HTTPException(429, "Massa peticions seguides. Espera un minut i torna-ho a provar.")


def model_rate_limited(
    _owner: SessionOwner | None = Depends(session_owner),
    _client: None = Depends(rate_limited),
    state: AppState = Depends(get_state),
) -> None:
    """For the endpoints that call a model: the per-client budget, then the budget of all clients together. Whoever may
    not practise is refused before either: they must not spend the class' budget."""
    if not state.global_limiter.allow("*"):
        raise HTTPException(429, "El tutor està molt ocupat ara mateix. Espera un minut i torna-ho a provar.")


def generation_use(
    viewer: Viewer = Depends(get_viewer), state: AppState = Depends(get_state)
) -> AbstractAsyncContextManager[None]:
    """One generation of the viewer's day, to hold while it lasts and until its session is stored."""
    return state.generation_allowance.use(viewer)


def answer_use(
    viewer: Viewer = Depends(get_viewer), state: AppState = Depends(get_state)
) -> AbstractAsyncContextManager[None]:
    """The same for one turn, photo, grading or live hint."""
    return state.answer_allowance.use(viewer)


def ensure_api_key(config: Config) -> None:
    """Before an action that calls the model: a missing key is a clear 503, not a provider error mid-way. Only a
    local server gets here without one: production refuses to start without it."""
    variable = api_key_variable(config)
    if not config.api_key(variable):
        raise HTTPException(503, f"Falta la clau d'API: posa {variable} al fitxer .env i reinicia el servidor.")


@contextmanager
def domain_errors(action: str) -> Iterator[None]:
    """Names the action a model failure (a 502 domain exception) interrupted: "La generació ha fallat: ...". Any
    other domain exception goes on to the app's handler unchanged."""
    try:
        yield
    except DomainException as exc:
        if exc.error_code != 502:
            raise
        logger.warning("{} failed: {}", action, exc)
        raise HTTPException(status_code=502, detail=f"{action} ha fallat: {exc.message}") from exc
