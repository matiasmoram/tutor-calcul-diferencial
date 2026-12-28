"""The Socratic tutor: sessions on an exercise, turns, notebook photos, and the professor's review."""

from contextlib import AbstractAsyncContextManager

from fastapi import APIRouter, Depends

from apps.tutor_api.connections import get_exercise_closer
from apps.tutor_api.dependencies import (
    answer_use,
    ensure_api_key,
    get_config,
    get_course,
    get_llm,
    get_session_provider,
    is_professor,
    model_rate_limited,
    rate_limited,
    review_scope,
    session_owner,
)
from apps.tutor_api.schemas.tutoring import (
    MessageRequest,
    NewSessionRequest,
    PhotoRequest,
    ProfessorTurnResponse,
    ResumedSessionResponse,
    SessionResponse,
    TranscriptionResponse,
    TurnResponse,
)
from core.connections.application.exercise_closer import Closing, ExerciseCloser
from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.course.domain.exceptions import ExerciseNotFoundException
from core.shared.domain.clock import SystemClock
from core.shared.domain.ids import ExerciseId, SessionId
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.llm.client import LLMClient
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.application.photo_transcriber import PhotoTranscriber, PhotoTranscriberInput
from core.tutoring.application.session_browser import SessionBrowser
from core.tutoring.application.session_resumer import SessionResumer
from core.tutoring.application.session_starter import SessionStarter
from core.tutoring.application.turn_handler import TurnHandler, TurnHandlerInput
from core.tutoring.domain.exceptions import TutorSessionNotFoundException
from core.tutoring.domain.values.photo import Photo
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.domain.values.session_summary import SessionSummary
from core.tutoring.infra.llm_diagnoser import LLMDiagnoser
from core.tutoring.infra.llm_reply_judge import LLMReplyJudge
from core.tutoring.infra.llm_reply_writer import LLMReplyWriter
from core.tutoring.infra.llm_transcriber import LLMTranscriber
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository
from settings import Config

router = APIRouter()


def _get_starter(
    course: Course = Depends(get_course), sessions: SQLModelSessionProvider = Depends(get_session_provider)
) -> SessionStarter:
    return SessionStarter(course, SQLModelTutorSessionRepository(sessions), SystemClock())


def _get_turn_handler(
    course: Course = Depends(get_course),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
    llm: LLMClient = Depends(get_llm),
) -> TurnHandler:
    return TurnHandler(
        course,
        SQLModelTutorSessionRepository(sessions),
        LLMDiagnoser(llm, course),
        LLMReplyWriter(llm),
        LLMReplyJudge(llm, course),
        SystemClock(),
    )


def _get_transcriber(
    course: Course = Depends(get_course),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
    llm: LLMClient = Depends(get_llm),
) -> PhotoTranscriber:
    return PhotoTranscriber(course, SQLModelTutorSessionRepository(sessions), LLMTranscriber(llm), SystemClock())


def _get_resumer(
    course: Course = Depends(get_course), sessions: SQLModelSessionProvider = Depends(get_session_provider)
) -> SessionResumer:
    return SessionResumer(course, SQLModelTutorSessionRepository(sessions), SystemClock())


def _get_browser(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> SessionBrowser:
    return SessionBrowser(SQLModelTutorSessionRepository(sessions))


@router.post("/api/sessions", response_model_exclude_unset=True, dependencies=[Depends(rate_limited)])
async def start_session(
    body: NewSessionRequest,
    starter: SessionStarter = Depends(_get_starter),
    professor: bool = Depends(is_professor),
    owner: SessionOwner | None = Depends(session_owner),
) -> SessionResponse:
    started = await starter.start(_exercise_id(body.exercici_id), owner)
    return SessionResponse.from_entity(started, professor)


@router.get("/api/sessions/{session_id}", response_model_exclude_unset=True)
async def resume_session(
    session_id: str,
    resumer: SessionResumer = Depends(_get_resumer),
    closer: ExerciseCloser = Depends(get_exercise_closer),
    professor: bool = Depends(is_professor),
    requester: SessionOwner | None = Depends(session_owner),
) -> ResumedSessionResponse:
    resumed = await resumer.resume(_session_id(session_id), requester)
    closing = await _closing(closer, resumed.opened.exercise, resumed.opened.session.state)
    return ResumedSessionResponse.from_entity(resumed, professor, closing)


@router.post("/api/sessions/{session_id}/missatges", dependencies=[Depends(model_rate_limited)])
async def send_message(
    session_id: str,
    body: MessageRequest,
    handler: TurnHandler = Depends(_get_turn_handler),
    closer: ExerciseCloser = Depends(get_exercise_closer),
    config: Config = Depends(get_config),
    use: AbstractAsyncContextManager[None] = Depends(answer_use),
    professor: bool = Depends(is_professor),
    requester: SessionOwner | None = Depends(session_owner),
) -> TurnResponse:
    sid = _session_id(session_id)
    ensure_api_key(config)
    async with use:
        result = await handler.handle(
            TurnHandlerInput(session_id=sid, text=body.text, origin=body.origen, requester=requester)
        )
    closing = await _closing(closer, result.exercise, result.trace.state)
    return TurnResponse.from_entity(result, professor, closing)


@router.post("/api/sessions/{session_id}/transcripcio", dependencies=[Depends(model_rate_limited)])
async def transcribe_photo(
    session_id: str,
    body: PhotoRequest,
    transcriber: PhotoTranscriber = Depends(_get_transcriber),
    config: Config = Depends(get_config),
    use: AbstractAsyncContextManager[None] = Depends(answer_use),
    requester: SessionOwner | None = Depends(session_owner),
) -> TranscriptionResponse:
    sid = _session_id(session_id)
    ensure_api_key(config)
    photo = Photo.from_data_url(body.imatge)
    async with use:
        result = await transcriber.transcribe(PhotoTranscriberInput(session_id=sid, photo=photo, requester=requester))
    return TranscriptionResponse.from_entity(result)


@router.get("/api/professor/sessions")
async def professor_sessions(
    browser: SessionBrowser = Depends(_get_browser), scope: ReviewScope = Depends(review_scope)
) -> list[SessionSummary]:
    return await browser.list_sessions(scope)


@router.get("/api/professor/sessions/{session_id}")
async def professor_session(
    session_id: str, browser: SessionBrowser = Depends(_get_browser), scope: ReviewScope = Depends(review_scope)
) -> list[ProfessorTurnResponse]:
    transcript = await browser.transcript(_session_id(session_id), scope)
    return [ProfessorTurnResponse.from_entity(t, transcript.exercise_id) for t in transcript.turns]


async def _closing(closer: ExerciseCloser, exercise: Exercise, state: SessionState) -> Closing | None:
    return await closer.close(exercise, state.mistakes_seen) if state.closed else None


def _session_id(raw: str) -> SessionId:
    try:
        return SessionId(raw)
    except ValueError:
        raise TutorSessionNotFoundException(raw) from None


def _exercise_id(raw: str) -> ExerciseId:
    try:
        return ExerciseId(raw)
    except ValueError:
        raise ExerciseNotFoundException(raw) from None
