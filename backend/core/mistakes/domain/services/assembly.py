"""A verified document, put together the same way whoever wrote and checked it: the live generators, or the import of
the documents written outside the app."""

from collections.abc import Mapping

from core.mistakes.domain.entities.mistake_exercise import MistakeExercise, Verification
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.services.generation_checks import GenerationCheck
from core.mistakes.domain.services.parted_document import FlawedPart, parts_with
from core.mistakes.domain.values.difficulty import Difficulty
from core.mistakes.domain.values.mistake_exercise_id import MistakeExerciseId
from core.mistakes.domain.values.mistake_source import MistakeSource
from core.mistakes.domain.values.resolution import Resolution


def whole_document(
    source: MistakeSource, difficulty: Difficulty, check: GenerationCheck, verification: Verification, now: float
) -> MistakeExercise:
    """A "sencer" document from a generation that passed the code gates (`check`) and its verification."""
    return MistakeExercise(
        id=MistakeExerciseId.new(check.fragments, now),
        source_id=source.id,
        source_kind=source.kind,
        difficulty=difficulty,
        fragments=check.fragments,
        statement_fragments=check.statement_fragments,
        mistakes=check.mistakes,
        verification=verification,
        created_at=now,
    )


def parted_document(
    source: MistakeSource,
    difficulty: Difficulty,
    resolution: Resolution,
    flawed: Mapping[int, FlawedPart],
    verification: Verification,
    now: float,
) -> PartedMistakeExercise:
    """A "per_parts" document: the verified correct resolution (`verification` is its own) with the verified errors
    of its `flawed` parts, by number."""
    return PartedMistakeExercise(
        id=MistakeExerciseId.new(resolution.fragments, now),
        source_id=source.id,
        source_kind=source.kind,
        difficulty=difficulty,
        statement_fragments=resolution.statement_fragments,
        parts=parts_with(resolution, flawed),
        verification=verification,
        created_at=now,
    )
