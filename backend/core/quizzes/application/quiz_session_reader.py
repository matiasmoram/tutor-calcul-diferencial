from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.entities.quiz_session import QuizSession
from core.quizzes.domain.exceptions import QuizSessionNotFoundException
from core.quizzes.domain.repository import QuizRepository, QuizSessionRepository
from core.quizzes.domain.services.sources import quiz_source
from core.quizzes.domain.values.quiz_source import QuizSource
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner


class OpenedQuizSession(BaseModel):
    session: QuizSession
    quiz: Quiz
    source: QuizSource

    @property
    def hints(self) -> dict[str, str]:
        """The hints the student has opened, by statement. The others are not theirs to see yet."""
        return {s.id: s.hint for s in self.quiz.statements if s.id in self.session.hints_used}


class QuizSessionReader:
    """A session as its student left it, so that a reload goes on with the same quiz instead of another one."""

    def __init__(self, course: Course, sessions: QuizSessionRepository, quizzes: QuizRepository) -> None:
        self._course = course
        self._sessions = sessions
        self._quizzes = quizzes

    async def read(self, session_id: SessionId, requester: SessionOwner | None = None) -> OpenedQuizSession:
        session = await self._sessions.get(session_id)
        if not session.belongs_to(requester):
            raise QuizSessionNotFoundException(session_id)
        quiz = await self._quizzes.get(session.quiz_id)
        return OpenedQuizSession(session=session, quiz=quiz, source=quiz_source(self._course, session.source_id))
