from collections import Counter

import pytest

from core.course.domain.services.practice import PracticeMap
from core.course.infra.graph_files import GRAPH_FILE, NOTIONS_FILE, load_graph, load_groups
from settings import BACKEND_DIR
from tests.fixtures.course import authored_course

FOLDER = BACKEND_DIR / "graf"


@pytest.fixture(scope="module")
def practice() -> PracticeMap:
    return PracticeMap(authored_course(), load_graph(FOLDER / GRAPH_FILE), load_groups(FOLDER / NOTIONS_FILE))


def test_a_step_practises_the_theory_of_its_sheet(practice: PracticeMap) -> None:
    assert practice.notions_of("T1.16") == {"1.2-posicio"}
    assert practice.notions_of("t6-9/recinte") == {"1.4"}


def test_without_theory_what_its_objective_names_and_else_nothing(practice: PracticeMap) -> None:
    assert practice.notions_of("t2-5a/restriccio") == {"2.2"}  # «calcular el límit de f sobre cadascuna»
    assert practice.notions_of("t4-24b/resoldre") == set()  # «calcular x'(0) i y'(0)»


def test_an_exercise_practises_what_its_steps_do(practice: PracticeMap) -> None:
    steps = authored_course().exercise("t6-9").steps
    assert practice.notions_of("t6-9") == set().union(*(practice.notions_of(f"t6-9/{s.id}") for s in steps))


def test_the_notions_are_coarse_enough_and_none_swallows_the_course(practice: PracticeMap) -> None:
    course = authored_course()
    steps = [f"{ex.id}/{s.id}" for ex in course.exercises.values() for s in ex.steps]
    count = Counter(n for s in steps for n in practice.notions_of(s))
    assert sum(bool(practice.notions_of(s)) for s in steps) > 0.85 * len(steps)
    assert max(count.values()) < 0.12 * len(steps)
    assert sum(n >= 10 for n in count.values()) >= 25
