from pydantic import BaseModel

from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.entities.quiz_session import QuizSession
from core.quizzes.domain.exceptions import QuizSessionNotFoundException
from core.quizzes.domain.repository import QuizRepository, QuizSessionRepository
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner


class ResumedQuizSession(BaseModel):
    session: QuizSession
    quiz: Quiz

    @property
    def hints(self) -> dict[str, str]:
        """The hints the student has opened, by statement. The others are not theirs to see yet."""
        return {s.id: s.hint for s in self.quiz.statements if s.id in self.session.hints_used}


class QuizSessionResumer:
    """A session as its student left it, so that a reload goes on with the same quiz instead of another one."""

    def __init__(self, sessions: QuizSessionRepository, quizzes: QuizRepository) -> None:
        self._sessions = sessions
        self._quizzes = quizzes

    async def resume(self, session_id: SessionId, requester: SessionOwner | None = None) -> ResumedQuizSession:
        session = await self._sessions.get(session_id)
        if not session.belongs_to(requester):
            raise QuizSessionNotFoundException(session_id)
        return ResumedQuizSession(session=session, quiz=await self._quizzes.get(session.quiz_id))
