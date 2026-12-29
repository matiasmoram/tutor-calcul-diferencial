"""'Troba l'error': documents with deliberate errors (a worked solution or a result of the notes) to annotate."""

from contextlib import AbstractAsyncContextManager

from fastapi import APIRouter, Body, Depends, Query

from apps.tutor_api.connections import get_connection_finder
from apps.tutor_api.dependencies import (
    AppState,
    answer_use,
    domain_errors,
    ensure_api_key,
    generation_use,
    get_asked_hints,
    get_config,
    get_course,
    get_llm,
    get_session_provider,
    get_state,
    may_generate,
    model_rate_limited,
    session_owner,
)
from apps.tutor_api.schemas.mistakes import (
    GradingRequest,
    HintRequest,
    MistakeGradingResponse,
    MistakeSessionResponse,
    NewMistakeSessionRequest,
    PartGradingResponse,
    PartHintsResponse,
    ResumedMistakeSessionResponse,
    TheoryResultsResponse,
    TopicTheoryResultsResponse,
)
from core.connections.application.connection_finder import ConnectionFinder
from core.course.domain.entities.course import Course
from core.mistakes.application.annotations_grader import AnnotationsGrader
from core.mistakes.application.availability_lister import AvailabilityLister
from core.mistakes.application.mistake_exercise_generator import MistakeExerciseGenerator
from core.mistakes.application.mistake_exercise_provider import MistakeExerciseProvider
from core.mistakes.application.mistake_session_resumer import MistakeSessionResumer
from core.mistakes.application.mistake_session_starter import MistakeSessionStarter, MistakeSessionStarterInput
from core.mistakes.application.part_annotations_grader import PartAnnotationsGrader
from core.mistakes.application.part_hint_giver import PartHintGiver, PartHintGiverInput
from core.mistakes.application.parted_mistake_exercise_generator import PartedMistakeExerciseGenerator
from core.mistakes.domain.exceptions import MistakeSessionNotFoundException
from core.mistakes.domain.repository import AskedHintRepository
from core.mistakes.domain.values.layout import Layout
from core.mistakes.infra.llm_annotation_grader import LLMAnnotationGrader
from core.mistakes.infra.llm_hint_writer import LLMHintWriter
from core.mistakes.infra.llm_mistake_generator import LLMMistakeGenerator
from core.mistakes.infra.llm_mistake_judge import LLMMistakeJudge
from core.mistakes.infra.llm_mistake_verifier import LLMMistakeVerifier
from core.mistakes.infra.llm_part_corrupter import LLMPartCorrupter
from core.mistakes.infra.llm_part_verifier import LLMPartVerifier
from core.mistakes.infra.llm_resolution_verifier import LLMResolutionVerifier
from core.mistakes.infra.llm_resolution_writer import LLMResolutionWriter
from core.mistakes.infra.sqlmodel_repository import SQLModelMistakeExerciseRepository, SQLModelMistakeSessionRepository
from core.shared.domain.clock import SystemClock
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner
from core.shared.llm.client import LLMClient
from core.shared.storage.session_provider import SQLModelSessionProvider
from settings import Config

router = APIRouter()


def _get_starter(
    state: AppState = Depends(get_state),
    course: Course = Depends(get_course),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
    llm: LLMClient = Depends(get_llm),
    generation_allowed: bool = Depends(may_generate),
) -> MistakeSessionStarter:
    clock = SystemClock()
    generator = MistakeExerciseGenerator(
        LLMMistakeGenerator(llm),
        LLMMistakeVerifier(llm),
        clock,
        deadline_s=state.config.MISTAKES_GENERATION_DEADLINE_S,
    )
    parted_generator = PartedMistakeExerciseGenerator(
        LLMResolutionWriter(llm),
        LLMResolutionVerifier(llm),
        LLMPartCorrupter(llm),
        LLMPartVerifier(llm),
        LLMMistakeJudge(llm),
        clock,
        deadline_s=state.config.MISTAKES_GENERATION_DEADLINE_S,
    )
    provider = MistakeExerciseProvider(
        SQLModelMistakeExerciseRepository(sessions),
        generator,
        generations=state.mistake_generations,
        may_generate=generation_allowed,
        parted_generator=parted_generator,
    )
    return MistakeSessionStarter(course, provider, SQLModelMistakeSessionRepository(sessions), clock)


def _get_resumer(
    course: Course = Depends(get_course),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
    hints: AskedHintRepository = Depends(get_asked_hints),
) -> MistakeSessionResumer:
    return MistakeSessionResumer(
        course, SQLModelMistakeSessionRepository(sessions), SQLModelMistakeExerciseRepository(sessions), hints
    )


def _get_grader(
    course: Course = Depends(get_course),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
    llm: LLMClient = Depends(get_llm),
    use: AbstractAsyncContextManager[None] = Depends(answer_use),
) -> AnnotationsGrader:
    return AnnotationsGrader(
        course,
        SQLModelMistakeSessionRepository(sessions),
        SQLModelMistakeExerciseRepository(sessions),
        LLMAnnotationGrader(llm),
        SystemClock(),
        use,
    )


def _get_part_grader(
    course: Course = Depends(get_course),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
    llm: LLMClient = Depends(get_llm),
    use: AbstractAsyncContextManager[None] = Depends(answer_use),
) -> PartAnnotationsGrader:
    return PartAnnotationsGrader(
        course,
        SQLModelMistakeSessionRepository(sessions),
        SQLModelMistakeExerciseRepository(sessions),
        LLMAnnotationGrader(llm),
        SystemClock(),
        use,
    )


def _get_hint_giver(
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
    hints: AskedHintRepository = Depends(get_asked_hints),
    llm: LLMClient = Depends(get_llm),
    use: AbstractAsyncContextManager[None] = Depends(answer_use),
) -> PartHintGiver:
    return PartHintGiver(
        SQLModelMistakeSessionRepository(sessions),
        SQLModelMistakeExerciseRepository(sessions),
        hints,
        LLMHintWriter(llm),
        SystemClock(),
        use,
    )


def _get_lister(
    course: Course = Depends(get_course), sessions: SQLModelSessionProvider = Depends(get_session_provider)
) -> AvailabilityLister:
    return AvailabilityLister(course, SQLModelMistakeExerciseRepository(sessions))


@router.get("/api/errades/teoria")
async def theory_results(
    layout: Layout = Query("sencer", alias="format"), lister: AvailabilityLister = Depends(_get_lister)
) -> TheoryResultsResponse:
    """Results of the notes available for the theory activity, by topic, with the ready documents of the layout per
    difficulty."""
    topics = await lister.theory_results(layout)
    return TheoryResultsResponse(temes=[TopicTheoryResultsResponse.from_entity(t) for t in topics])


@router.get("/api/errades/disponibles")
async def ready_documents(
    layout: Layout = Query("sencer", alias="format"), lister: AvailabilityLister = Depends(_get_lister)
) -> dict[str, dict[str, int]]:
    """{source id: {difficulty: n}} of the layout's documents ready without calling the API."""
    return await lister.availability(layout)


@router.post("/api/errades/sessions", response_model_exclude_unset=True, dependencies=[Depends(model_rate_limited)])
async def start_session(
    body: NewMistakeSessionRequest,
    course: Course = Depends(get_course),
    starter: MistakeSessionStarter = Depends(_get_starter),
    config: Config = Depends(get_config),
    use: AbstractAsyncContextManager[None] = Depends(generation_use),
    owner: SessionOwner | None = Depends(session_owner),
    hints: AskedHintRepository = Depends(get_asked_hints),
) -> MistakeSessionResponse:
    """Without the cost policy's permission (`may_generate`, applied by the provider), "nova" picks another ready
    document (`excepte`), and a source and difficulty with none ready is a 409: a student never starts a generation."""
    request = MistakeSessionStarterInput(
        exercise_id=body.exercici_id,
        theory_id=body.teoria_id,
        difficulty=body.dificultat,
        fresh=body.nova,
        avoid_id=body.excepte,
        layout=body.format,
        owner=owner,
    )
    with domain_errors("La generació"):
        if await starter.needs_generation(request):
            ensure_api_key(config)
            async with use:
                started = await starter.start(request)
        else:
            started = await starter.start(request)
    return MistakeSessionResponse.from_entity(started, course, hints.per_part)


@router.get("/api/errades/sessions/{session_id}")
async def resume_session(
    session_id: str,
    resumer: MistakeSessionResumer = Depends(_get_resumer),
    finder: ConnectionFinder = Depends(get_connection_finder),
    requester: SessionOwner | None = Depends(session_owner),
    hints: AskedHintRepository = Depends(get_asked_hints),
) -> ResumedMistakeSessionResponse:
    """The session as the student left it, for a reload of the page. Calls no model."""
    resumed = await resumer.resume(_session_id(session_id), requester)
    return ResumedMistakeSessionResponse.from_entity(resumed, await finder.now(), hints.per_part)


@router.post("/api/errades/sessions/{session_id}/correccio", dependencies=[Depends(model_rate_limited)])
async def grade_annotations(
    session_id: str,
    body: GradingRequest,
    grader: AnnotationsGrader = Depends(_get_grader),
    config: Config = Depends(get_config),
    requester: SessionOwner | None = Depends(session_owner),
) -> MistakeGradingResponse:
    """Grades the whole document once. A document with nothing marked needs no model."""
    if body.anotacions:
        ensure_api_key(config)
    sid = _session_id(session_id)
    with domain_errors("La correcció"):
        outcome = await grader.grade(sid, body.anotacions, requester)
    return MistakeGradingResponse.from_entity(outcome)


@router.post("/api/errades/sessions/{session_id}/parts/{part}/pista", dependencies=[Depends(model_rate_limited)])
async def give_part_hint(
    session_id: str,
    part: int,
    body: HintRequest = Body(default_factory=HintRequest),
    giver: PartHintGiver = Depends(_get_hint_giver),
    requester: SessionOwner | None = Depends(session_owner),
) -> PartHintsResponse:
    """Per parts: a hint on the part under review, about the work sent; that part then scores x0.85, however many hints
    it takes. Without a model, or with the day spent, the student gets the stored hint: a missing key is no error here."""
    hints = await giver.give(
        PartHintGiverInput(
            session_id=_session_id(session_id),
            part=part,
            marks=body.anotacions,
            message=body.missatge,
            requester=requester,
        )
    )
    return PartHintsResponse.from_entity(hints)


@router.post("/api/errades/sessions/{session_id}/parts/{part}/correccio", dependencies=[Depends(model_rate_limited)])
async def grade_part(
    session_id: str,
    part: int,
    body: GradingRequest,
    grader: PartAnnotationsGrader = Depends(_get_part_grader),
    finder: ConnectionFinder = Depends(get_connection_finder),
    config: Config = Depends(get_config),
    requester: SessionOwner | None = Depends(session_owner),
) -> PartGradingResponse:
    """Per parts: grades the flawed part under review once (fragment numbers are document-wide), then reveals the
    next flawed part or, after the last one, the session's result. A part with nothing marked needs no model."""
    if body.anotacions:
        ensure_api_key(config)
    sid = _session_id(session_id)
    with domain_errors("La correcció"):
        outcome = await grader.grade(sid, part, body.anotacions, requester)
    return PartGradingResponse.from_entity(outcome, await finder.now())


def _session_id(raw: str) -> SessionId:
    try:
        return SessionId(raw)
    except ValueError:
        raise MistakeSessionNotFoundException(raw) from None
