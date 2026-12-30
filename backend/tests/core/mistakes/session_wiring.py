"""The use cases of a Troba l'error session on a stored document, wired together."""

from core.mistakes.application.annotations_grader import AnnotationsGrader
from core.mistakes.application.mistake_exercise_provider import MistakeExerciseProvider
from core.mistakes.application.mistake_session_starter import MistakeSessionStarter, MistakeSessionStarterInput
from core.mistakes.application.part_annotations_grader import PartAnnotationsGrader
from core.mistakes.application.part_hint_giver import PartHintGiver, PartHintGiverInput
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.values.asked_hint import AskedHint
from core.mistakes.domain.values.layout import Layout
from core.mistakes.infra.llm_annotation_grader import LLMAnnotationGrader
from core.mistakes.infra.llm_hint_writer import LLMHintWriter
from core.mistakes.infra.sqlmodel_repository import (
    SQLModelAskedHintRepository,
    SQLModelMistakeExerciseRepository,
    SQLModelMistakeSessionRepository,
)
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
        self.asked_hints = SQLModelAskedHintRepository(provider)
        self.giver = PartHintGiver(self.sessions, self.exercises, self.asked_hints, LLMHintWriter(llm), clock)

    async def start(self, layout: Layout, owner: SessionOwner | None = ANNA) -> SessionId:
        await self.exercises.save(parted() if layout == "per_parts" else solution("aaaaaaaaaaaa"))
        request = MistakeSessionStarterInput(exercise_id="t2-4c", layout=layout, owner=owner)
        return (await self.starter.start(request)).session.id

    async def hint(
        self,
        session_id: SessionId,
        part: int,
        *marks: Annotation,
        message: str = "",
        requester: SessionOwner | None = ANNA,
    ) -> AskedHint:
        """The last of the part's hints."""
        given = await self.giver.give(
            PartHintGiverInput(
                session_id=session_id, part=part, marks=list(marks), message=message, requester=requester
            )
        )
        return given[-1]
