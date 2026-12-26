from pydantic import BaseModel

from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.entities.statement import Statement
from core.quizzes.domain.repository import QuizRepository, QuizSessionRepository
from core.quizzes.domain.services.statistics import MissedStatement, QuizStatistics, quiz_statistics
from core.quizzes.domain.values.quiz_id import QuizId
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Period


class MissedStatementText(BaseModel):
    count: MissedStatement
    source_id: str
    statement: Statement


class QuizReport(BaseModel):
    statistics: QuizStatistics
    missed: list[MissedStatementText]  # of `statistics.missed`, in its order


class QuizStatisticsReader:
    """How the sessions of a professor's scope went, taken together, with the text of the statements most missed."""

    def __init__(self, quizzes: QuizRepository, sessions: QuizSessionRepository) -> None:
        self._quizzes = quizzes
        self._sessions = sessions

    async def read(self, scope: ReviewScope, period: Period) -> QuizReport:
        statistics = quiz_statistics(await self._sessions.practice(scope, period))
        quizzes: dict[QuizId, Quiz] = {}
        for quiz_id in {m.quiz_id for m in statistics.missed}:
            quizzes[quiz_id] = await self._quizzes.get(quiz_id)
        return QuizReport(
            statistics=statistics,
            missed=[
                MissedStatementText(count=m, source_id=quizzes[m.quiz_id].source_id, statement=s)
                for m in statistics.missed
                for s in quizzes[m.quiz_id].statements
                if s.id == m.statement_id
            ],
        )
