from abc import ABC, abstractmethod

from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.entities.quiz_session import QuizSession
from core.quizzes.domain.values.difficulty import Difficulty
from core.quizzes.domain.values.quiz_id import QuizId
from core.quizzes.domain.values.quiz_practice import QuizPractice
from core.shared.domain.ids import ParticipantId, SessionId
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import PageRequest, Period

type Availability = dict[str, dict[Difficulty, int]]  # source id -> difficulty -> ready quizzes


class QuizRepository(ABC):
    """Generated and verified quizzes, served again to later students."""

    @abstractmethod
    async def save(self, quiz: Quiz) -> None:
        """Stores the quiz, replacing a stored one with the same id."""

    @abstractmethod
    async def get(self, quiz_id: QuizId) -> Quiz:
        """Raises QuizNotFoundException."""

    @abstractmethod
    async def of_source(self, source_id: str, difficulty: Difficulty) -> list[Quiz]:
        """Oldest first."""

    @abstractmethod
    async def availability(self) -> Availability:
        """Only sources and difficulties with at least one quiz."""


class QuizSessionRepository(ABC):
    @abstractmethod
    async def add(self, session: QuizSession) -> None: ...

    @abstractmethod
    async def get(self, session_id: SessionId) -> QuizSession:
        """Raises QuizSessionNotFoundException."""

    @abstractmethod
    async def claim_grading(self, session_id: SessionId, now: float, stale_before: float) -> bool:
        """Marks the session as being graded, claimed at `now`, unless it is graded already or another claim newer
        than `stale_before` holds it. True when this caller got the claim (False for an unknown session too)."""

    @abstractmethod
    async def release_grading(self, session_id: SessionId, claimed_at: float) -> None:
        """Drops the claim made at `claimed_at`, only if it is still that one: a claim taken over after it went
        stale belongs to another grading and stays."""

    @abstractmethod
    async def save(self, session: QuizSession) -> None:
        """Stores the session's hints and submission if nobody saved it since it was read, then bumps its
        ``version``. Raises ConcurrentQuizGradingException otherwise."""

    @abstractmethod
    async def work(self, scope: ReviewScope, request: PageRequest) -> list[QuizSession]:
        """The sessions of the scope after the request's cursor, oldest first, read up to one past its limit."""

    @abstractmethod
    async def practice(self, scope: ReviewScope, period: Period) -> list[QuizPractice]:
        """How every session of the scope opened in the period went, without what the student wrote."""

    @abstractmethod
    async def generations_since(self, participant_id: ParticipantId | None, since: float) -> int:
        """The quizzes generated for the participant's sessions since then; None: for the anonymous sessions."""

    @abstractmethod
    async def gradings_since(self, participant_id: ParticipantId | None, since: float) -> int:
        """The gradings of the participant's sessions since then; None: of the anonymous sessions."""
