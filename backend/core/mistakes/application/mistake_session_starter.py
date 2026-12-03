from pydantic import BaseModel, Field

from core.course.domain.entities.course import Course
from core.mistakes.application.mistake_exercise_provider import MistakeExerciseProvider
from core.mistakes.domain.entities.mistake_exercise import MistakeExercise
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.entities.parted_mistake_exercise import MistakeDocument
from core.mistakes.domain.exceptions import MistakeLayoutMismatchException
from core.mistakes.domain.repository import MistakeSessionRepository
from core.mistakes.domain.services.part_checks import require_parts
from core.mistakes.domain.services.sources import resolve_source
from core.mistakes.domain.values.difficulty import Difficulty
from core.mistakes.domain.values.layout import Layout
from core.mistakes.domain.values.mistake_source import MistakeSource
from core.shared.domain.clock import Clock
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner
from core.shared.llm.call_scope import call_scope


class MistakeSessionStarterInput(BaseModel):
    # Exactly one source. Plain strings: an id that is malformed or unknown is the same 404 for the student.
    exercise_id: str | None = None
    theory_id: str | None = None
    difficulty: Difficulty = "normal"
    fresh: bool = False  # generate a new document even if some are ready, when the provider may generate
    avoid_id: str | None = Field(default=None, max_length=40)  # document just seen: prefer another one
    layout: Layout = "sencer"
    owner: SessionOwner | None = None


class StartedMistakeSession(BaseModel):
    session: MistakeSession
    source: MistakeSource
    document: MistakeDocument  # of the session's layout
    generated_now: bool

    @property
    def exercise(self) -> MistakeExercise:
        """The document of a "sencer" session. Raises MistakeLayoutMismatchException for a per-parts one."""
        if not isinstance(self.document, MistakeExercise):
            raise MistakeLayoutMismatchException(self.session.id, self.session.layout)
        return self.document


class MistakeSessionStarter:
    def __init__(
        self, course: Course, provider: MistakeExerciseProvider, sessions: MistakeSessionRepository, clock: Clock
    ) -> None:
        self._course = course
        self._provider = provider
        self._sessions = sessions
        self._clock = clock

    async def needs_generation(self, request: MistakeSessionStarterInput) -> bool:
        """Whether `start(request)` will call the model (the API checks the provider key first)."""
        source = self._source(request)
        return await self._provider.needs_generation(source, request.difficulty, request.fresh, request.layout)

    async def start(self, request: MistakeSessionStarterInput) -> StartedMistakeSession:
        """Raises MistakePartsUnavailableException for "per_parts" on a source that cannot make 2 parts."""
        source = self._source(request)
        session_id = SessionId.generate()
        with call_scope(session_id):
            provided = await self._provider.get_or_generate(
                source, request.difficulty, request.fresh, request.avoid_id, request.layout
            )
        session = MistakeSession(
            id=session_id,
            source_kind=source.kind,
            source_id=source.id,
            exercise_id=provided.exercise.id,
            difficulty=request.difficulty,
            created_at=self._clock.now(),
            layout=request.layout,
            owner=request.owner,
        )
        await self._sessions.add(session)
        return StartedMistakeSession(
            session=session, source=source, document=provided.exercise, generated_now=provided.generated_now
        )

    def _source(self, request: MistakeSessionStarterInput) -> MistakeSource:
        source = resolve_source(self._course, request.exercise_id, request.theory_id)
        if request.layout == "per_parts":
            require_parts(source)
        return source
