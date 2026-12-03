"""The use cases of a Troba l'error session on a stored document, wired together."""

from core.mistakes.application.annotations_grader import AnnotationsGrader
from core.mistakes.application.mistake_exercise_provider import MistakeExerciseProvider
from core.mistakes.application.mistake_session_starter import MistakeSessionStarter, MistakeSessionStarterInput
from core.mistakes.application.part_annotations_grader import PartAnnotationsGrader
from core.mistakes.application.part_hint_revealer import PartHintRevealer
from core.mistakes.domain.values.layout import Layout
from core.mistakes.infra.llm_annotation_grader import LLMAnnotationGrader
from core.mistakes.infra.sqlmodel_repository import SQLModelMistakeExerciseRepository, SQLModelMistakeSessionRepository
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.mistakes.builders import COURSE, FixedClock, exercise_generator, parted, solution
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ANNA


class Wiring:
    def __init__(self, provider: SQLModelSessionProvider, llm: ScriptedLLMClient | None = None) -> None:
        clock, llm = FixedClock(), llm or ScriptedLLMClient({})
        self.exercises = SQLModelMistakeExerciseRepository(provider)
        self.sessions = SQLModelMistakeSessionRepository(provider)
        documents = MistakeExerciseProvider(self.exercises, exercise_generator(llm, clock), may_generate=False)
        grader = LLMAnnotationGrader(llm)
        self.starter = MistakeSessionStarter(COURSE, documents, self.sessions, clock)
        self.whole = AnnotationsGrader(COURSE, self.sessions, self.exercises, grader, clock)
        self.parts = PartAnnotationsGrader(COURSE, self.sessions, self.exercises, grader, clock)
        self.hints = PartHintRevealer(self.sessions, self.exercises, clock)

    async def start(self, layout: Layout, owner: SessionOwner | None = ANNA) -> SessionId:
        await self.exercises.save(parted() if layout == "per_parts" else solution("aaaaaaaaaaaa"))
        request = MistakeSessionStarterInput(exercise_id="t2-4c", layout=layout, owner=owner)
        return (await self.starter.start(request)).session.id
