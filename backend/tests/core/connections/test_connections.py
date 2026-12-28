import pytest

from core.connections.domain.entities.material import Material, Piece
from core.connections.domain.services.connections import MAX_STEPS, Connections
from core.connections.domain.values.next_step import NextStep
from core.course.domain.services.course_map import CourseMap
from core.course.infra.graph_files import GRAPH_FILE, load_graph
from core.shared.domain.ids import TheoryItemId
from settings import BACKEND_DIR
from tests.fixtures.course import authored_course

COURSE = authored_course()
COURSE_MAP = CourseMap(COURSE, load_graph(BACKEND_DIR / "graf" / GRAPH_FILE))
SCHWARZ, WEIERSTRASS = TheoryItemId("T5.6"), TheoryItemId("T2.23")
CHALLENGE = Piece(id="schwarz-trencat", title="Creuades diferents", items=[TheoryItemId("T5.3"), SCHWARZ])
OTHER_CHALLENGE = Piece(id="schwarz-diferenciable", title="Una altra", items=[SCHWARZ])
PROOF = Piece(id="weierstrass", title="El màxim", items=[WEIERSTRASS])
OTHER_PROOF = Piece(id="weierstrass-minim", title="El mínim", items=[WEIERSTRASS])


def _connections(
    documents: tuple[str, ...] = (),
    quizzes: tuple[str, ...] = (),
    proofs: tuple[Piece, ...] = (),
    challenges: tuple[Piece, ...] = (),
) -> Connections:
    material = Material(
        documents=frozenset(documents), quizzes=frozenset(quizzes), proofs=proofs, challenges=challenges
    )
    return Connections(COURSE, COURSE_MAP, material)


def _where(steps: list[NextStep]) -> list[tuple[str, str, str]]:
    return [(s.activity, s.id, s.reason) for s in steps]


def test_what_there_is_about_a_result() -> None:
    about = _connections(("T5.6",), ("T2.23", "tema-5"), (PROOF,), (CHALLENGE, OTHER_CHALLENGE)).about(SCHWARZ)
    assert about.document and not about.quiz and about.proofs == []
    assert [c.id for c in about.challenges] == ["schwarz-trencat", "schwarz-diferenciable"]


def test_the_exercises_about_a_result_never_include_one_it_solves() -> None:
    for item in COURSE.theory:
        for exercise in _connections().about(item).exercises:
            assert item not in COURSE.reserved_ids(COURSE.exercise(exercise)), (item, exercise)
    assert "t2-15a" in _connections().about(TheoryItemId("T1.24")).exercises


def test_after_an_exercise_its_document_and_what_they_failed_on() -> None:
    all_ready = _connections(("t5-1", "T5.6"), ("T5.6",), (), (CHALLENGE,))
    assert _where(all_ready.after_exercise("t2-4c", [SCHWARZ])) == [
        ("afirmacions", "T5.6", "ha_fallat"),
        ("exercicis", "t2-4d", "seguent"),
    ]
    assert _where(_connections(("t2-4c",)).after_exercise("t2-4c", [])) == [
        ("errades", "t2-4c", "mateix_exercici"),
        ("exercicis", "t2-4d", "seguent"),
    ]
    with_both = _connections(("t2-4c",), (), (), (CHALLENGE,)).after_exercise("t2-4c", [SCHWARZ])
    assert _where(with_both) == [
        ("errades", "t2-4c", "mateix_exercici"),
        ("contraexemples", "schwarz-trencat", "ha_fallat"),
    ]
    assert with_both[1].item == SCHWARZ and with_both[1].title == "Creuades diferents"


def test_after_the_last_exercise_of_a_sheet_the_quiz_of_the_topic() -> None:
    last = COURSE.sheet("tema-2").exercise_ids[-1]
    assert _where(_connections((), ("tema-2",)).after_exercise(last, [])) == [("afirmacions", "tema-2", "fi_del_tema")]
    assert _connections().after_exercise(last, []) == []


def test_a_result_with_nothing_else_leads_to_the_exercises_of_its_topic() -> None:
    lonely = Piece(id="p", title="P", items=[TheoryItemId("T6.15")])
    assert _where(_connections((), (), (lonely,)).after_proof("p")) == [("exercicis", "tema-6", "tema")]


def test_after_the_document_of_an_exercise_it_is_the_students_turn() -> None:
    connections = _connections(("t2-4c",), ("T2.10",))
    assert _where(connections.after_exercise_document("t2-4c", [])) == [("exercicis", "t2-4c", "fes_lo")]
    assert _where(connections.after_exercise_document("t2-4c", [TheoryItemId("T2.10")])) == [
        ("exercicis", "t2-4c", "fes_lo"),
        ("afirmacions", "T2.10", "es_recolza"),
    ]


def test_after_the_document_of_a_result_the_order_depends_on_what_was_missed() -> None:
    connections = _connections(("T5.6",), ("T5.6",), (Piece(id="p", title="P", items=[SCHWARZ]),), (CHALLENGE,))
    missed = connections.after_result_document(SCHWARZ, missed_statement=True, missed_proof=False)
    assert _where(missed) == [("contraexemples", CHALLENGE.id, "ha_fallat"), ("afirmacions", "T5.6", "ha_fallat")]
    proof = connections.after_result_document(SCHWARZ, missed_statement=False, missed_proof=True)
    assert _where(proof) == [("ordena", "p", "ha_fallat"), ("afirmacions", "T5.6", "ha_fallat")]
    found = connections.after_result_document(SCHWARZ, missed_statement=False, missed_proof=False)
    assert _where(found) == [("ordena", "p", "mateix_resultat"), ("afirmacions", "T5.6", "mateix_resultat")]


def test_after_a_quiz_what_was_failed_goes_first() -> None:
    connections = _connections(("T2.23", "T5.6"), ("T2.23", "T5.6", "tema-5"), (PROOF,), (CHALLENGE,))
    assert _where(connections.after_quiz("tema-5", [SCHWARZ, WEIERSTRASS])) == [
        ("contraexemples", CHALLENGE.id, "ha_fallat"),
        ("errades", "T2.23", "ha_fallat"),
    ]
    assert connections.after_quiz("tema-5", [SCHWARZ, WEIERSTRASS, WEIERSTRASS])[0].item == WEIERSTRASS
    assert connections.after_quiz("T5.6", [WEIERSTRASS, WEIERSTRASS, SCHWARZ])[0].item == SCHWARZ
    assert _where(connections.after_quiz("T2.23", [])) == [
        ("errades", "T2.23", "mateix_resultat"),
        ("ordena", "weierstrass", "mateix_resultat"),
    ]
    assert _where(connections.after_quiz("tema-5", [])) == [("exercicis", "tema-5", "tema")]


def test_after_a_challenge_its_theorem_and_another_challenge() -> None:
    connections = _connections((), ("T5.6",), (), (CHALLENGE, OTHER_CHALLENGE))
    assert _where(connections.after_challenge(CHALLENGE.id)) == [
        ("afirmacions", "T5.6", "mateix_resultat"),
        ("contraexemples", OTHER_CHALLENGE.id, "mateix_resultat"),
    ]


def test_after_a_proof_the_other_half_and_the_same_proof_with_mistakes() -> None:
    connections = _connections(("T2.23",), (), (PROOF, OTHER_PROOF))
    assert _where(connections.after_proof(PROOF.id)) == [
        ("ordena", OTHER_PROOF.id, "altra_part"),
        ("errades", "T2.23", "mateix_resultat"),
    ]


@pytest.mark.parametrize("item", [i.id for i in COURSE.theory.values() if i.citable])
def test_never_more_than_two_steps_nor_two_to_the_same_activity(item: TheoryItemId) -> None:
    everything = _connections((item, "t2-4c"), (item, "tema-2"), (PROOF, OTHER_PROOF), (CHALLENGE, OTHER_CHALLENGE))
    for steps in (
        everything.after_exercise("t2-4c", [item, SCHWARZ]),
        everything.after_result_document(item, missed_statement=True, missed_proof=True),
        everything.after_quiz(item, [item, SCHWARZ, WEIERSTRASS]),
    ):
        assert len(steps) <= MAX_STEPS and len({s.activity for s in steps}) == len(steps)
