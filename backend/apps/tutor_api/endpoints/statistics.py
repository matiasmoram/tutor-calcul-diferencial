"""How a professor's group is doing: the three modes that keep a record, taken together."""

from fastapi import APIRouter, Depends

from apps.tutor_api.dependencies import get_course, get_session_provider, review_scope
from apps.tutor_api.periods import requested_period
from apps.tutor_api.schemas.statistics import (
    MistakeStatisticsResponse,
    QuizStatisticsResponse,
    StatisticsResponse,
    TutorStatisticsResponse,
    UseResponse,
)
from core.course.domain.entities.course import Course
from core.mistakes.application.statistics_reader import MistakeStatisticsReader
from core.mistakes.infra.sqlmodel_repository import SQLModelMistakeSessionRepository
from core.quizzes.application.statistics_reader import QuizStatisticsReader
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizRepository, SQLModelQuizSessionRepository
from core.shared.domain.attendance import Attendance
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Period
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.application.statistics_reader import TutorStatisticsReader
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository

router = APIRouter()


def _get_tutor(
    course: Course = Depends(get_course), sessions: SQLModelSessionProvider = Depends(get_session_provider)
) -> TutorStatisticsReader:
    return TutorStatisticsReader(course, SQLModelTutorSessionRepository(sessions))


def _get_mistakes(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> MistakeStatisticsReader:
    return MistakeStatisticsReader(SQLModelMistakeSessionRepository(sessions))


def _get_quizzes(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> QuizStatisticsReader:
    return QuizStatisticsReader(SQLModelQuizRepository(sessions), SQLModelQuizSessionRepository(sessions))


@router.get("/api/professor/estadistiques")
async def statistics(
    scope: ReviewScope = Depends(review_scope),
    period: Period = Depends(requested_period),
    course: Course = Depends(get_course),
    tutor_reader: TutorStatisticsReader = Depends(_get_tutor),
    mistake_reader: MistakeStatisticsReader = Depends(_get_mistakes),
    quiz_reader: QuizStatisticsReader = Depends(_get_quizzes),
) -> StatisticsResponse:
    tutor = await tutor_reader.read(scope, period)
    mistakes = await mistake_reader.read(scope, period)
    quizzes = await quiz_reader.read(scope, period)
    use = Attendance.of([*tutor.visits, *mistakes.visits, *quizzes.statistics.visits])
    return StatisticsResponse(
        us=UseResponse.from_entity(use),
        tutor=TutorStatisticsResponse.from_entity(tutor, course),
        errades=MistakeStatisticsResponse.from_entity(mistakes, course),
        afirmacions=QuizStatisticsResponse.from_entity(quizzes, course),
    )
