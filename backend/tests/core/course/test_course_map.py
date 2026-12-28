import pytest

from apps.tutor_api.schemas.course import NeighbourResponse
from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.services.course_map import CourseMap, Neighbour
from core.course.domain.values.edge import Edge, Part
from core.course.domain.values.theory_ref import TheoryRef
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


def test_the_whole_map_has_every_pair_of_the_notes_once_and_no_exercise(course_map: CourseMap) -> None:
    theory = authored_course().theory
    pairs = [(a, b) for items in course_map.links().values() for a, needed in items.items() for b in needed]
    assert len(pairs) == len(set(pairs)) and {i for pair in pairs for i in pair} <= set(theory)
    for item in ("T2.23", "T4.5"):
        assert {b for a, b in pairs if a == item} == {n.id for n in course_map.around(item).needs if n.reasons}


def test_a_pair_is_in_its_surest_layer() -> None:
    used = _edge("T2.23", "T1.24")
    cited = used.model_copy(update={"layer": "cita", "part": "demostracio"})
    guessed = _edge("T2.23", "T1.26").model_copy(update={"layer": "proposada"})
    links = CourseMap(authored_course(), KnowledgeGraph(edges=[guessed, used, cited])).links()
    assert links == {"cita": {"T2.23": ["T1.24"]}, "usa": {}, "proposada": {"T2.23": ["T1.26"]}}


def test_before_an_exercise_no_theory_of_its_steps_nor_the_item_that_solves_it(course_map: CourseMap) -> None:
    course = authored_course()
    for ex in course.exercises.values():
        around = course_map.around(ex.id)
        shown = {n.id for n in around.needs}
        assert not shown & course.reserved_ids(ex), ex.id
        steps = {ref.item_id for step in ex.steps for ref in step.theory}
        assert not {n.id for n in around.needs if not n.reasons} & steps, ex.id
        assert all(course.theory[n.id].kind == "definicio" for n in around.needs if not n.reasons), ex.id
        assert around.needed_by == [] == around.exercises


def test_what_solves_an_exercise_is_never_shown() -> None:
    """Made-up edges, and an exercise that keeps two definitions in reserve: T1.20 is named in its statement, T2.6 is not."""
    course = authored_course()
    exercise = course.exercise("t4-18").model_copy(update={"reserved_theory": [TheoryRef("T1.20"), TheoryRef("T2.6")]})
    course = course.model_copy(update={"exercises": course.exercises | {"t4-18": exercise}})
    graph = KnowledgeGraph(
        edges=[
            _edge("t4-18", "T1.24"),
            _edge("t4-18", "T1.20"),
            _edge("T1.24", "T2.6"),
            _edge("T1.24", "T4.13"),  # a theorem, of one of its steps
            _edge("T1.24", "T1.18"),
            _edge("T1.24", "T2.14", part="demostracio"),
            _edge("t4-18", "T4.12", part="fons"),
        ]
    )
    course_map = CourseMap(course, graph)
    assert {n.id for n in course_map.around("t4-18").needs} == {"T1.24", "T1.18", "T4.12"}
    assert course_map.around("T1.20").exercises == []
    assert [n.id for n in course_map.around("T1.24").exercises] == ["t4-18"]


def test_a_proposal_is_marked_only_if_nothing_else_says_so() -> None:
    said = _edge("T2.23", "T1.24")
    guessed = said.model_copy(update={"layer": "proposada"})
    assert NeighbourResponse.from_entity(Neighbour(id="T1.24", reasons=[guessed])).proposta
    assert not NeighbourResponse.from_entity(Neighbour(id="T1.24", reasons=[said, guessed])).proposta


def _edge(source: str, target: str, part: Part = "enunciat") -> Edge:
    return Edge(source=source, target=target, layer="usa", part=part, evidence="x")
