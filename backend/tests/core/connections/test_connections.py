from core.connections.domain.entities.material import Material, Onward, Piece, ShownSolutions
from core.connections.domain.services.connections import Connections
from core.course.domain.services.course_map import CourseMap
from core.course.infra.graph_files import GRAPH_FILE, load_graph
from core.shared.domain.ids import TheoryItemId
from settings import BACKEND_DIR
from tests.fixtures.course import authored_course

COURSE = authored_course()
COURSE_MAP = CourseMap(COURSE, load_graph(BACKEND_DIR / "graf" / GRAPH_FILE))
SCHWARZ, WEIERSTRASS = TheoryItemId("T5.6"), TheoryItemId("T2.23")
CHALLENGE = Piece(id="schwarz-trencat", title="Creuades diferents", topic=3, items=[TheoryItemId("T3.31"), SCHWARZ])
OTHER_CHALLENGE = Piece(id="schwarz-diferenciable", title="Una altra", topic=3, items=[TheoryItemId("T3.8"), SCHWARZ])
PROOF = Piece(id="weierstrass", title="El màxim", topic=2, items=[WEIERSTRASS])
OTHER_PROOF = Piece(id="weierstrass-minim", title="El mínim", topic=2, items=[WEIERSTRASS])
# What these tests finish, that shows no solution of a challenge.
CLEAN = ("doc", "quiz", "t2-4c", CHALLENGE.id, PROOF.id)


def _connections(
    documents: tuple[str, ...] = (),
    quizzes: tuple[str, ...] = (),
    proofs: tuple[Piece, ...] = (),
    challenges: tuple[Piece, ...] = (),
    solved: dict[str, list[str]] | None = None,
    undecided: tuple[str, ...] = (),
) -> Connections:
    material = Material(
        documents=frozenset(documents),
        quizzes=frozenset(quizzes),
        proofs=proofs,
        challenges=challenges,
        shown=ShownSolutions(solved={i: [] for i in CLEAN} | (solved or {}), undecided=undecided),
    )
    return Connections(COURSE, COURSE_MAP, material)


def _first(onward: Onward, n: int = 2) -> list[tuple[str, str, str]]:
    return [(s.activity, s.id, s.reason) for s in onward.steps[:n]]


def test_what_there_is_about_a_result() -> None:
    about = _connections(("T5.6",), ("T2.23", "tema-5"), (PROOF,), (CHALLENGE, OTHER_CHALLENGE)).about(SCHWARZ)
    assert about.document and not about.quiz and about.proofs == []
    assert [c.id for c in about.challenges] == ["schwarz-trencat", "schwarz-diferenciable"]


def test_the_exercises_about_a_result_never_include_one_it_solves() -> None:
    for item in COURSE.theory:
        for exercise in _connections().about(item).exercises:
            assert item not in COURSE.reserved_ids(COURSE.exercise(exercise)), (item, exercise)
    assert "t2-15a" in _connections().about(TheoryItemId("T1.24")).exercises


def test_after_an_exercise_its_document_what_they_stumbled_on_and_the_next_one() -> None:
    everything = _connections(("t2-4c", "T5.6"), ("T5.6",), (), (CHALLENGE,)).after_exercise("t2-4c", [SCHWARZ])
    assert _first(everything, 5) == [
        ("errades", "t2-4c", "mateix_exercici"),
        ("afirmacions", "T5.6", "ha_fallat"),
        ("contraexemples", "schwarz-trencat", "ha_fallat"),
        ("errades", "T5.6", "ha_fallat"),
        ("exercicis", "t2-4d", "seguent"),
    ]
    assert everything.steps[2].item == SCHWARZ and everything.steps[2].title == "Creuades diferents"
    assert _first(_connections().after_exercise("t2-4c", [])) == [
        ("exercicis", "t2-4d", "seguent"),
        ("exercicis", "t2-4e", "seguent"),
    ]


def test_after_the_last_exercise_of_a_sheet_the_quiz_of_the_topic() -> None:
    last = COURSE.sheet("tema-2").exercise_ids[-1]
    assert _first(_connections((), ("tema-2",)).after_exercise(last, [])) == [("afirmacions", "tema-2", "fi_del_tema")]


def test_after_the_document_of_an_exercise_it_is_the_students_turn() -> None:
    connections = _connections(("t2-4c",), ("T2.10",))
    assert _first(connections.after_exercise_document("doc", "t2-4c", [TheoryItemId("T2.10")])) == [
        ("exercicis", "t2-4c", "fes_lo"),
        ("afirmacions", "T2.10", "es_recolza"),
    ]


def test_after_the_document_of_a_result_the_order_depends_on_what_was_missed() -> None:
    proof = Piece(id="p", title="P", topic=5, items=[SCHWARZ])
    connections = _connections(("T5.6",), ("T5.6",), (proof,), (CHALLENGE,))

    def after(statement: bool, in_proof: bool) -> list[tuple[str, str, str]]:
        onward = connections.after_result_document("doc", SCHWARZ, missed_statement=statement, missed_proof=in_proof)
        return _first(onward)

    assert after(True, False) == [("contraexemples", CHALLENGE.id, "ha_fallat"), ("afirmacions", "T5.6", "ha_fallat")]
    assert after(False, True) == [("ordena", "p", "ha_fallat"), ("afirmacions", "T5.6", "ha_fallat")]
    assert after(False, False) == [("ordena", "p", "mateix_resultat"), ("afirmacions", "T5.6", "mateix_resultat")]


def test_after_a_quiz_what_was_failed_goes_first() -> None:
    connections = _connections(("T2.23", "T5.6"), ("T2.23", "T5.6", "tema-5"), (PROOF,), (CHALLENGE,))
    assert _first(connections.after_quiz("quiz", "tema-5", [SCHWARZ, WEIERSTRASS])) == [
        ("contraexemples", CHALLENGE.id, "ha_fallat"),
        ("errades", "T2.23", "ha_fallat"),
    ]
    assert connections.after_quiz("quiz", "tema-5", [SCHWARZ, WEIERSTRASS, WEIERSTRASS]).steps[0].item == WEIERSTRASS
    assert connections.after_quiz("quiz", "T5.6", [WEIERSTRASS, WEIERSTRASS, SCHWARZ]).steps[0].item == SCHWARZ
    assert _first(connections.after_quiz("quiz", "T2.23", [])) == [
        ("errades", "T2.23", "mateix_resultat"),
        ("ordena", "weierstrass", "mateix_resultat"),
    ]
    assert _first(connections.after_quiz("quiz", "tema-5", [])) == [("exercicis", "tema-5", "tema")]


def test_after_a_challenge_its_result_and_the_exercises_but_not_another_challenge() -> None:
    """The bar of the page already has «Repte següent»."""
    connections = _connections((), ("T5.6",), (), (CHALLENGE, OTHER_CHALLENGE))
    assert _first(connections.after_challenge(CHALLENGE.id), 9) == [
        ("afirmacions", "T5.6", "mateix_resultat"),
        ("exercicis", "tema-5", "tema"),
    ]


def test_after_a_proof_the_other_half_and_the_same_proof_with_mistakes() -> None:
    connections = _connections(("T2.23",), (), (PROOF, OTHER_PROOF))
    assert _first(connections.after_proof(PROOF.id)) == [
        ("ordena", OTHER_PROOF.id, "altra_part"),
        ("errades", "T2.23", "mateix_resultat"),
    ]


def test_a_challenge_solved_by_what_was_just_read_is_not_a_step() -> None:
    both = (CHALLENGE, OTHER_CHALLENGE)
    solved = {"quiz": [CHALLENGE.id], CHALLENGE.id: [OTHER_CHALLENGE.id]}
    connections = _connections((), ("T5.6",), (), both, solved)
    after_quiz = connections.after_quiz("quiz", "T5.6", [SCHWARZ])
    assert _first(after_quiz, 1) == [("contraexemples", OTHER_CHALLENGE.id, "ha_fallat")]
    assert after_quiz.solved == [CHALLENGE.id]  # and the page leaves it out from now on
    assert connections.after_challenge(CHALLENGE.id).solved == [OTHER_CHALLENGE.id]


def test_a_challenge_left_out_does_not_take_the_turn_of_its_result() -> None:
    connections = _connections(("T5.6", "T2.23"), (), (), (CHALLENGE,), {"quiz": [CHALLENGE.id]})
    assert _first(connections.after_quiz("quiz", "T5.6", [SCHWARZ, WEIERSTRASS])) == [
        ("errades", "T5.6", "ha_fallat"),
        ("errades", "T2.23", "ha_fallat"),
    ]


def test_nothing_is_known_of_a_new_document_so_it_may_solve_any_challenge() -> None:
    onward = _connections((), (), (), (CHALLENGE,)).after_quiz("generated-now", "T5.6", [SCHWARZ])
    assert "contraexemples" not in {s.activity for s in onward.steps}
    assert onward.solved == []  # but it is not said that it has been: another time it is offered


def test_what_the_checker_did_not_decide_offers_no_challenge_and_says_nothing_of_them() -> None:
    connections = _connections((), (), (), (CHALLENGE, OTHER_CHALLENGE), {"doc": [CHALLENGE.id]}, undecided=("doc",))
    onward = connections.after_result_document("doc", SCHWARZ, missed_statement=True, missed_proof=False)
    assert "contraexemples" not in {s.activity for s in onward.steps} and onward.solved == [CHALLENGE.id]


def test_a_result_leads_to_the_first_part_of_a_problem_that_practises_it() -> None:
    """17(c) says «comproveu directament els resultats de (b)»: it needs the other two."""
    steps = _connections().after_quiz("quiz", "T4.13", []).steps
    assert [(s.id, s.reason) for s in steps] == [
        ("t4-17a", "mateix_resultat"),
        ("t4-28a", "mateix_resultat"),
        ("tema-4", "tema"),
    ]


def test_after_a_challenge_of_a_topic_with_the_definitions_of_another_the_exercises_of_its_own() -> None:
    conditioned = Piece(id="condicionat", title="C", topic=6, items=[TheoryItemId("T6.12"), TheoryItemId("T5.25")])
    steps = _connections((), (), (), (conditioned,)).after_challenge("condicionat").steps
    assert steps[-1].id == "tema-6"
