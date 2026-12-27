import pytest

from core.course.domain.services.course_map import CourseMap
from core.course.infra.graph_files import GRAPH_FILE, load_graph
from settings import BACKEND_DIR
from tests.fixtures.course import authored_course


@pytest.fixture(scope="module")
def course_map() -> CourseMap:
    return CourseMap(authored_course(), load_graph(BACKEND_DIR / "graf" / GRAPH_FILE))


def test_a_result_with_what_is_behind_and_after(course_map: CourseMap) -> None:
    around = course_map.around("T1.26")
    needs = {n.id for n in around.needs if n.reasons}
    assert {"T1.24", "T1.28", "T1.29"} <= needs
    assert "T2.23" in {n.id for n in around.needed_by}
    assert "T1.26" not in {n.id for n in [*around.needs, *around.needed_by]}


def test_before_an_exercise_no_theory_of_its_steps_nor_the_item_that_solves_it(course_map: CourseMap) -> None:
    course = authored_course()
    for ex in course.exercises.values():
        around = course_map.around(ex.id)
        shown = {n.id for n in around.needs}
        assert not shown & course.reserved_ids(ex), ex.id
        assert all(e.part in ("enunciat", "fons") for n in around.needs for e in n.reasons), ex.id
        assert around.needed_by == [] == around.exercises
