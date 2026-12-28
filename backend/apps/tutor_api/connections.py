"""Builds the finder of connections from what each context has: the only place that knows all of them."""

from fastapi import Depends

from apps.tutor_api.dependencies import (
    AppState,
    get_counterexamples,
    get_course,
    get_course_map,
    get_proofs,
    get_session_provider,
    get_state,
)
from core.connections.application.connection_finder import ConnectionFinder
from core.connections.application.exercise_closer import ExerciseCloser
from core.connections.domain.entities.material import Piece
from core.connections.domain.ports import ReadyPool
from core.counterexamples.domain.entities.spec import SpecCatalog
from core.course.domain.entities.course import Course
from core.course.domain.services.course_map import CourseMap
from core.mistakes.infra.sqlmodel_repository import SQLModelMistakeExerciseRepository
from core.proofs.domain.entities.proof import ProofCatalog
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizRepository
from core.shared.storage.session_provider import SQLModelSessionProvider


class StoredPool(ReadyPool):
    def __init__(self, sessions: SQLModelSessionProvider) -> None:
        self._documents = SQLModelMistakeExerciseRepository(sessions)
        self._quizzes = SQLModelQuizRepository(sessions)

    async def documents(self) -> frozenset[str]:
        return frozenset(await self._documents.availability("per_parts"))  # the layout the page opens

    async def quizzes(self) -> frozenset[str]:
        return frozenset(await self._quizzes.availability())


def get_connection_finder(
    course: Course = Depends(get_course),
    course_map: CourseMap = Depends(get_course_map),
    proofs: ProofCatalog = Depends(get_proofs),
    challenges: SpecCatalog = Depends(get_counterexamples),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
) -> ConnectionFinder:
    return ConnectionFinder(
        course,
        course_map,
        proofs=[Piece(id=p.id, title=p.title, items=[p.theory]) for p in proofs.proofs.values()],
        # Not the reserved theory: a link from there would say where the notes solve the challenge.
        challenges=[Piece(id=c.id, title=c.title, items=c.theory) for c in challenges.specs.values()],
        pool=StoredPool(sessions),
    )


def get_exercise_closer(
    state: AppState = Depends(get_state), finder: ConnectionFinder = Depends(get_connection_finder)
) -> ExerciseCloser:
    return ExerciseCloser(state.sheet_mistakes, finder)
