"""Every step and every link over the real course: that each one opens something about the result it names."""

from functools import cache

from core.connections.domain.entities.material import Material, Piece
from core.connections.domain.services.connections import Connections
from core.connections.domain.values.next_step import NextStep
from core.course.domain.services.course_map import CourseMap
from core.course.infra.graph_files import GRAPH_FILE, load_graph
from settings import BACKEND_DIR
from tests.fixtures.counterexamples import authored_challenges
from tests.fixtures.course import authored_course
from tests.fixtures.proofs import authored_proofs

COURSE = authored_course()
CHALLENGES, PROOFS = authored_challenges().specs, authored_proofs().proofs
RESULTS = [it.id for it in COURSE.theory.values() if it.is_result]


@cache
def _connections() -> Connections:
    generated = BACKEND_DIR / "generats"
    material = Material(
        documents=frozenset(p.name for p in (generated / "errades").iterdir()),
        quizzes=frozenset(p.name for p in (generated / "afirmacions").iterdir()),
        proofs=[Piece(id=p.id, title=p.title, items=[p.theory]) for p in PROOFS.values()],
        challenges=[Piece(id=c.id, title=c.title, items=c.theory) for c in CHALLENGES.values()],
    )
    return Connections(COURSE, CourseMap(COURSE, load_graph(BACKEND_DIR / "graf" / GRAPH_FILE)), material)


def _is_about_its_item(step: NextStep) -> bool:
    match step.activity:
        case "errades" | "afirmacions":
            return step.id == step.item
        case "ordena":
            return PROOFS[step.id].theory == step.item and step.title == PROOFS[step.id].title  # type: ignore[index]
        case "contraexemples":
            return step.item in CHALLENGES[step.id].theory and step.title == CHALLENGES[step.id].title  # type: ignore[index]
        case "exercicis":
            return step.id in _connections().about(COURSE.theory_item(step.item or "").id).exercises


def _steps() -> list[NextStep]:
    c = _connections()
    return [
        *(s for e in COURSE.exercises for s in c.after_exercise(e, RESULTS[:1])),
        *(s for i in RESULTS for s in c.after_quiz(i, [i])),
        *(s for i in RESULTS for s in c.after_result_document(i, missed_statement=True, missed_proof=False)),
        *(s for i in RESULTS for s in c.after_result_document(i, missed_statement=False, missed_proof=False)),
        *(s for e in COURSE.exercises for s in c.after_exercise_document(e, RESULTS[:1])),
        *(s for p in PROOFS for s in c.after_proof(p)),
        *(s for p in CHALLENGES for s in c.after_challenge(p)),
    ]


def test_a_step_that_names_a_result_opens_something_about_it() -> None:
    steps = _steps()
    assert not [s for s in steps if s.item and not _is_about_its_item(s)]
    # The others open an exercise or a sheet of the course.
    assert {s.id for s in steps if not s.item} <= {*COURSE.exercises, *COURSE.sheets}


def test_finishing_never_offers_the_same_thing_nor_leaves_a_dead_end() -> None:
    c = _connections()
    ends = {
        **{i: c.after_challenge(i) for i in CHALLENGES},
        **{i: c.after_proof(i) for i in PROOFS},
        **{i: c.after_result_document(i, missed_statement=False, missed_proof=False) for i in RESULTS},
        **{f"quiz {i}": c.after_quiz(i, []) for i in [*RESULTS, *COURSE.sheets]},
        **{f"exercise {i}": c.after_exercise(i, []) for i in COURSE.exercises},
    }
    assert not [i for i, steps in ends.items() if not steps]
    assert not [
        i for i, steps in ends.items() if i in {s.id for s in steps if s.activity in ("contraexemples", "ordena")}
    ]
