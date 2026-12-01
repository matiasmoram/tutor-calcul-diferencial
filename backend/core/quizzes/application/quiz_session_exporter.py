from core.quizzes.domain.entities.quiz_session import QuizSession
from core.quizzes.domain.repository import QuizSessionRepository
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Cursor, Page, PageRequest


class QuizSessionExporter:
    """The sessions of a professor's scope with the answers handed in, for analysis elsewhere."""

    def __init__(self, sessions: QuizSessionRepository) -> None:
        self._sessions = sessions

    async def page(self, scope: ReviewScope, request: PageRequest) -> Page[QuizSession]:
        found = await self._sessions.work(scope, request)
        return Page.of(found, request.limit, lambda s: Cursor(at=s.created_at, id=s.id))
