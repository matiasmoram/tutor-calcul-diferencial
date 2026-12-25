"""Which parts of a document get an error, and how the errors enter the correct resolution."""

import random

import pytest

from core.mistakes.domain.services.parted_document import FlawedPart, choose_parts, parts_with
from tests.core.mistakes.builders import parted, problem_source, resolution, theory_source


@pytest.mark.parametrize(("difficulty", "errors"), [("facil", 1), ("normal", 2), ("dificil", 3)])
def test_as_many_parts_as_errors_and_the_rest_in_reserve(difficulty: str, errors: int) -> None:
    drawn = set()
    for seed in range(40):
        chosen, reserve = choose_parts(problem_source(), 5, difficulty, random.Random(seed))  # type: ignore[arg-type]
        assert len(chosen) == errors and sorted(chosen + reserve) == [1, 2, 3, 4, 5]
        drawn |= set(chosen)
        chosen, reserve = choose_parts(theory_source(), 5, difficulty, random.Random(seed))  # type: ignore[arg-type]
        assert chosen[0] == 1 and len(chosen) == errors and sorted(chosen + reserve) == [1, 2, 3, 4, 5]
    assert drawn == {1, 2, 3, 4, 5}


def test_a_short_document_has_an_error_in_every_part() -> None:
    assert sorted(choose_parts(problem_source(), 2, "dificil", random.Random(1))[0]) == [1, 2]


def test_the_errors_are_numbered_in_the_order_of_the_text() -> None:
    [done] = [p for p in parted().parts if p.mistake is not None][:1]
    assert done.flawed_fragments and done.mistake and done.verification
    flaw = FlawedPart(done.flawed_fragments, done.mistake, done.verification)
    parts = parts_with(resolution(), {3: flaw, 2: flaw})
    assert [p.mistake.id if p.mistake else None for p in parts] == [None, "e1", "e2"]
    assert parts[1].flawed_fragments == done.flawed_fragments and parts[1].fragments == resolution().parts[1].fragments
