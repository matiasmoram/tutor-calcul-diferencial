"""The record of the practice sessions, for a professor to analyse elsewhere. One page per call, oldest first."""

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from loguru import logger
from pydantic import AwareDatetime, ValidationError

from apps.tutor_api.dependencies import export_rate_limited, get_session_provider
from apps.tutor_api.schemas.exports import (
    ExportedMistakeSession,
    ExportedQuizSession,
    ExportedSession,
    ExportedTutorSession,
    ExportPage,
)
from core.mistakes.application.mistake_session_exporter import MistakeSessionExporter
from core.mistakes.infra.sqlmodel_repository import SQLModelMistakeSessionRepository
from core.quizzes.application.quiz_session_exporter import QuizSessionExporter
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizSessionRepository
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import MAX_PAGE, Cursor, PageRequest, Period
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.application.session_exporter import SessionExporter
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository

router = APIRouter()


def _get_tutor(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> SessionExporter:
    return SessionExporter(SQLModelTutorSessionRepository(sessions))


def _get_mistakes(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> MistakeSessionExporter:
    return MistakeSessionExporter(SQLModelMistakeSessionRepository(sessions))


def _get_quizzes(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> QuizSessionExporter:
    return QuizSessionExporter(SQLModelQuizSessionRepository(sessions))


def _page_request(
    since: AwareDatetime | None = Query(None, alias="des_de"),
    until: AwareDatetime | None = Query(None, alias="fins"),
    after: str | None = Query(None, alias="despres", max_length=80),
    limit: int = Query(MAX_PAGE, ge=1, le=MAX_PAGE),
) -> PageRequest:
    """Dates carry their time zone: a day does not start at the same instant everywhere."""
    try:
        period = Period(since=since.timestamp() if since else None, until=until.timestamp() if until else None)
        return PageRequest(period=period, after=Cursor.parse(after) if after else None, limit=limit)
    except ValidationError as e:
        raise RequestValidationError(e.errors()) from e
    except ValueError as e:
        raise RequestValidationError([{"loc": ("query", "despres"), "msg": str(e), "type": "value_error"}]) from e


@router.get("/api/professor/exportacio/tutor")
async def export_tutor(
    exporter: SessionExporter = Depends(_get_tutor),
    scope: ReviewScope = Depends(export_rate_limited),
    request: PageRequest = Depends(_page_request),
) -> ExportPage[ExportedTutorSession]:
    page = await exporter.page(scope, request)
    return _page([ExportedTutorSession.from_entity(w) for w in page.items], page.next, scope)


@router.get("/api/professor/exportacio/errades")
async def export_mistakes(
    exporter: MistakeSessionExporter = Depends(_get_mistakes),
    scope: ReviewScope = Depends(export_rate_limited),
    request: PageRequest = Depends(_page_request),
) -> ExportPage[ExportedMistakeSession]:
    page = await exporter.page(scope, request)
    return _page([ExportedMistakeSession.from_entity(w) for w in page.items], page.next, scope)


@router.get("/api/professor/exportacio/afirmacions")
async def export_quizzes(
    exporter: QuizSessionExporter = Depends(_get_quizzes),
    scope: ReviewScope = Depends(export_rate_limited),
    request: PageRequest = Depends(_page_request),
) -> ExportPage[ExportedQuizSession]:
    page = await exporter.page(scope, request)
    return _page([ExportedQuizSession.from_entity(s) for s in page.items], page.next, scope)


def _page[T: ExportedSession](sessions: list[T], following: Cursor | None, scope: ReviewScope) -> ExportPage[T]:
    """Who takes students' work out of the tool is worth a line in the log."""
    logger.info("export: {} sessions of {}", len(sessions), scope.activity_id or "every activity")
    return ExportPage.of(sessions, following)
