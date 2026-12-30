"""Which sources a "troba l'error" document can have (domain/services/sources): the one resolution the session
starter and the offline scripts share."""

import pytest

from core.course.domain.exceptions import ExerciseNotFoundException
from core.mistakes.domain.exceptions import MistakeSourceRequiredException, UnknownTheoryResultException
from core.mistakes.domain.services.sources import resolve_source, source_of, theory_results
from core.mistakes.domain.values.mistake_kind import THEORY_RESULT_KINDS
from core.mistakes.domain.values.mistake_source import ProblemSource, TheorySource
from tests.fixtures.course import authored_course

COURSE = authored_course()


def test_an_exercise_or_a_result_with_proof_is_a_source() -> None:
    problem = resolve_source(COURSE, "t2-4c", None)
    assert isinstance(problem, ProblemSource) and problem.id == "t2-4c"
    theory = resolve_source(COURSE, None, "T3.21")
    assert isinstance(theory, TheorySource) and theory.id == "T3.21"
    assert source_of(COURSE, "problema", "t2-4c") == problem
    assert source_of(COURSE, "teoria", "T3.21") == theory


def test_only_numbered_results_with_a_proof_are_theory_sources() -> None:
    eligible = {it.id for it in theory_results(COURSE)}
    assert eligible and all(
        COURSE.theory[i].kind in THEORY_RESULT_KINDS and COURSE.theory[i].proof.strip() for i in eligible
    )
    other = next(it for it in COURSE.theory.values() if it.id not in eligible)
    with pytest.raises(UnknownTheoryResultException):
        source_of(COURSE, "teoria", other.id)


@pytest.mark.parametrize(
    ("exercise_id", "theory_id", "error"),
    [
        ("nope", None, ExerciseNotFoundException),
        (None, "T9.99", UnknownTheoryResultException),
        ("t2-4c", "T3.21", MistakeSourceRequiredException),
        (None, None, MistakeSourceRequiredException),
        ("", None, MistakeSourceRequiredException),
    ],
)
def test_anything_but_one_known_source_is_refused(
    exercise_id: str | None, theory_id: str | None, error: type[Exception]
) -> None:
    with pytest.raises(error):
        resolve_source(COURSE, exercise_id, theory_id)
