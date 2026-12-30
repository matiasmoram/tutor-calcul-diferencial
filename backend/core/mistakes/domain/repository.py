from abc import ABC, abstractmethod
from typing import ClassVar

from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_grading import MistakeGrading, PartGrading
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.entities.parted_mistake_exercise import MistakeDocument
from core.mistakes.domain.values.asked_hint import MAX_HINTS, AskedHint
from core.mistakes.domain.values.difficulty import Difficulty
from core.mistakes.domain.values.layout import Layout
from core.mistakes.domain.values.mistake_exercise_id import MistakeExerciseId
from core.mistakes.domain.values.mistake_practice import MistakePractice
from core.mistakes.domain.values.mistake_work import MistakeWork
from core.shared.domain.ids import ParticipantId, SessionId
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import PageRequest, Period

# {source id: {difficulty: number of ready documents}}, only non-zero counts.
type Availability = dict[str, dict[str, int]]


class MistakeExerciseRepository(ABC):
    @abstractmethod
    async def save(self, exercise: MistakeDocument) -> None:
        """Insert, or replace the document with the same id."""

    @abstractmethod
    async def get(self, exercise_id: MistakeExerciseId) -> MistakeDocument:
        """Raises MistakeExerciseNotFoundException."""

    @abstractmethod
    async def of_source(
        self, source_id: str, difficulty: Difficulty, layout: Layout = "sencer"
    ) -> list[MistakeDocument]:
        """Ready documents of one source, difficulty and layout, ordered by id."""

    @abstractmethod
    async def availability(self, layout: Layout = "sencer") -> Availability:
        """Ready documents of one layout."""


class MistakeSessionRepository(ABC):
    @abstractmethod
    async def add(self, session: MistakeSession) -> None: ...

    @abstractmethod
    async def get(self, session_id: SessionId) -> MistakeSession:
        """With its grading, its part gradings and hinted parts, if any. Raises MistakeSessionNotFoundException."""

    @abstractmethod
    async def work_of(self, session_id: SessionId) -> MistakeWork:
        """The session with what the student handed in. Raises MistakeSessionNotFoundException."""

    @abstractmethod
    async def claim_grading(self, session_id: SessionId, now: float, stale_before: float) -> bool:
        """Marks the session as being graded, claimed at `now`, unless it is graded already or another claim newer
        than `stale_before` holds it. True when this caller got the claim."""

    @abstractmethod
    async def claim_part(self, session_id: SessionId, part: int, now: float, stale_before: float) -> bool:
        """The same claim for one part of a per-parts session (its grading, or recording its hint), unless the part
        is graded already or another claim newer than `stale_before` holds the session. True when this caller got
        it; `release_grading` drops it."""

    @abstractmethod
    async def release_grading(self, session_id: SessionId, claimed_at: float) -> None:
        """Drops the claim made at `claimed_at`, only if it is still that one: a claim taken over after it went
        stale belongs to another grading and stays."""

    @abstractmethod
    async def save_grading(
        self, session_id: SessionId, annotations: list[Annotation], grading: MistakeGrading, now: float
    ) -> None:
        """Raises MistakeSessionAlreadyGradedException when the session has a grading already: a session is
        graded once."""

    @abstractmethod
    async def save_part_grading(
        self, session_id: SessionId, annotations: list[Annotation], grading: PartGrading, now: float
    ) -> None:
        """Raises MistakePartAlreadyGradedException when the part has a grading already: a part is graded once."""

    @abstractmethod
    async def add_hint(self, session_id: SessionId, part: int, now: float) -> None:
        """Records that the student asked for a hint of the part. Recording it again changes nothing."""

    @abstractmethod
    async def work(self, scope: ReviewScope, request: PageRequest) -> list[MistakeWork]:
        """The sessions of the scope after the request's cursor, oldest first, read up to one past its limit."""

    @abstractmethod
    async def practice(self, scope: ReviewScope, period: Period) -> list[MistakePractice]:
        """How every session of the scope opened in the period went, without what the student wrote."""

    @abstractmethod
    async def generations_since(self, participant_id: ParticipantId | None, since: float) -> int:
        """The documents generated for the participant's sessions since then; None: for the anonymous sessions."""

    @abstractmethod
    async def gradings_since(self, participant_id: ParticipantId | None, since: float) -> int:
        """The gradings of the participant's sessions, each part by itself, since then; None: of the anonymous sessions."""


class AskedHintRepository(ABC):
    kept: ClassVar[bool] = True  # False: what is added is forgotten

    @abstractmethod
    async def add(self, session_id: SessionId, hint: AskedHint) -> None: ...

    @abstractmethod
    async def of_sessions(self, session_ids: list[SessionId]) -> dict[SessionId, list[AskedHint]]:
        """The hints of each session, oldest first; empty for one without any."""

    @abstractmethod
    async def live_since(self, participant_id: ParticipantId | None, since: float) -> int:
        """The live hints of the participant's sessions since then; None: of the anonymous sessions."""

    @property
    def per_part(self) -> int:
        """How many hints a part has. What is forgotten cannot be counted: only the stored one, once."""
        return MAX_HINTS if self.kept else 1

    async def of_session(self, session_id: SessionId) -> list[AskedHint]:
        return (await self.of_sessions([session_id]))[session_id]
