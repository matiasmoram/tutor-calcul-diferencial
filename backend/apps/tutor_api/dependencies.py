import hmac
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request

from apps.tutor_api.rate_limiter import RateLimiter
from core.access.application.access_resolver import AccessResolver, EnteredActivity
from core.access.domain.exceptions import AccessEndedException, AccessRequiredException
from core.access.infra.sqlmodel_repository import SQLModelAccessRepository, SQLModelActivityRepository
from core.counterexamples.domain.entities.spec import SpecCatalog
from core.counterexamples.infra.pool_property_checker import VerdictCache
from core.course.domain.entities.course import Course
from core.mistakes.application.mistake_exercise_provider import MistakeGenerations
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
    course: Course
    llm: LLMClient
    limiter: RateLimiter  # per client
    global_limiter: RateLimiter  # all clients together, for the endpoints that pay a model
    sympy: SympyCheckPool  # one long-lived pool of sympy worker processes for the whole server
    counterexamples: SpecCatalog
    verdict_cache: VerdictCache  # the counterexample verdicts already decided, shared by every request
    quiz_generations: QuizGenerations  # one generation per source and difficulty at a time, process-wide
    mistake_generations: MistakeGenerations  # the same for "Troba l'error" documents


def get_state(request: Request) -> AppState:
    return request.app.state.tutor


def get_config(state: AppState = Depends(get_state)) -> Config:
    return state.config


def get_course(state: AppState = Depends(get_state)) -> Course:
    return state.course


def get_counterexamples(state: AppState = Depends(get_state)) -> SpecCatalog:
    return state.counterexamples


def get_session_provider(state: AppState = Depends(get_state)) -> SQLModelSessionProvider:
    return state.sessions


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
    if header is None:
        return None
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer":
        raise AccessEndedException()
    return await resolver.resolve(token.strip())


def runs_the_tool(request: Request, config: Config = Depends(get_config)) -> bool:
    """Only requests carrying the professor key see every activity's work and the model setup. Demo mode (TUTOR_DEMO=1, no key) shows
    everything; with neither, nobody does: a missing setting in production must not expose the answer keys."""
    if config.PROFESSOR_KEY:
        # Bytes, not str: compare_digest rejects a str with non-ASCII characters (a TypeError, a 500 on every route).
        # Starlette decodes headers as latin-1, so encoding back gives the bytes the client sent.
        sent = request.headers.get("X-Clau-Professor", "").encode("latin-1")
        return hmac.compare_digest(sent, config.PROFESSOR_KEY.encode("utf-8"))
    return config.DEMO_MODE


def is_professor(
    admin: bool = Depends(runs_the_tool), entered: EnteredActivity | None = Depends(entered_activity)
) -> bool:
    """Who sees solutions and traces: whoever runs the tool, and a professor who entered from their activity."""
    return admin or (entered is not None and entered.access.is_professor)


def may_generate(admin: bool = Depends(runs_the_tool), config: Config = Depends(get_config)) -> bool:
    """Whether this request may start a live generation (a document or a quiz): the cost policy TUTOR_GENERACIO. Whoever
    runs the tool pays for it, so entering an activity as a professor is not enough."""
    return admin or config.GENERATION_POLICY == "tothom"


def review_scope(
    admin: bool = Depends(runs_the_tool),
    professor: bool = Depends(is_professor),
    entered: EnteredActivity | None = Depends(entered_activity),
) -> ReviewScope:
    """Whose sessions this professor may review."""
    if admin:
        return ReviewScope.everything()
    if not professor or entered is None:
        raise HTTPException(403, "Només per al professorat.")
    return ReviewScope.of_activity(entered.access.activity_id)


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


def require_professor(professor: bool = Depends(is_professor)) -> None:
    if not professor:
        raise HTTPException(403, "Només per al professorat.")


def must_enter(
    entered: EnteredActivity | None = Depends(entered_activity),
    admin: bool = Depends(runs_the_tool),
    config: Config = Depends(get_config),
) -> bool:
    """Whether this viewer has to enter from the learning platform before practising (TUTOR_ACCES)."""
    return config.ACCESS_POLICY == "lti" and entered is None and not admin


def session_owner(
    entered: EnteredActivity | None = Depends(entered_activity), must: bool = Depends(must_enter)
) -> SessionOwner | None:
    """Whose the practice sessions of this request are: None for an anonymous viewer, where those are allowed."""
    if must:
        raise AccessRequiredException()
    return entered.access.owner if entered else None


def model_rate_limited(
    _owner: SessionOwner | None = Depends(session_owner),
    _client: None = Depends(rate_limited),
    state: AppState = Depends(get_state),
) -> None:
    """For the endpoints that call a model: the per-client budget, then the budget of all clients together. Whoever may
    not practise is refused before either: they must not spend the class' budget."""
    if not state.global_limiter.allow("*"):
        raise HTTPException(429, "El tutor està molt ocupat ara mateix. Espera un minut i torna-ho a provar.")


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
        raise HTTPException(status_code=502, detail=f"{action} ha fallat: {exc.message}") from exc
