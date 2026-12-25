"""The parts of a "per_parts" document: which ones get an error, and the correct resolution with those errors in."""

import random
from collections.abc import Mapping
from dataclasses import dataclass

from core.mistakes.domain.entities.mistake_exercise import DeclaredMistake, Verification
from core.mistakes.domain.entities.parted_mistake_exercise import MistakePart
from core.mistakes.domain.values.difficulty import MISTAKES_PER_DIFFICULTY, Difficulty
from core.mistakes.domain.values.mistake_source import MistakeSource, TheorySource
from core.mistakes.domain.values.resolution import Resolution


@dataclass(frozen=True)
class FlawedPart:
    fragments: list[str]
    mistake: DeclaredMistake
    verification: Verification


def choose_parts(
    source: MistakeSource, n_parts: int, difficulty: Difficulty, rng: random.Random
) -> tuple[list[int], list[int]]:
    """The parts to corrupt, as many as the difficulty has errors, and the unused ones in the order a failing part is
    swapped for them. Theory's statement (part 1) is always corrupted."""
    k = min(MISTAKES_PER_DIFFICULTY[difficulty], n_parts)
    always = [1] if isinstance(source, TheorySource) else []
    others = [p for p in range(1, n_parts + 1) if p not in always]
    rng.shuffle(others)
    drawn = k - len(always)
    return [*always, *others[:drawn]], others[drawn:]


def parts_with(resolution: Resolution, flawed: Mapping[int, FlawedPart]) -> list[MistakePart]:
    """Every part of the resolution, those in `flawed` (by number) with their error; the errors are e1, e2… in order."""
    ids = {part: f"e{k}" for k, part in enumerate(sorted(flawed), 1)}
    parts: list[MistakePart] = []
    for number, p in enumerate(resolution.parts, 1):
        part = MistakePart(title=p.title, step=p.step, fragments=p.fragments)
        if number in flawed:
            f = flawed[number]
            part.flawed_fragments = f.fragments
            part.mistake = f.mistake.model_copy(update={"id": ids[number]})
            part.verification = f.verification
        parts.append(part)
    return parts
