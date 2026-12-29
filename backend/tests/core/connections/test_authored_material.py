"""Every step over the real course: that it opens something about the result it names, and where following them ends."""

import json
from collections.abc import Callable, Iterable
from functools import cache

import pytest

from core.connections.domain.entities.broken_results import BrokenResults
from core.connections.domain.entities.material import Material, Onward, Piece
from core.connections.domain.services.connections import Connections
from core.connections.domain.values.next_step import NextStep
from core.connections.infra.authored_files import (
    BROKEN_FILE,
    SHOWN_FILE,
    load_broken_results,
    load_shown_solutions,
)
from core.counterexamples.domain.values.spec_id import SpecId
from core.course.domain.services.course_map import CourseMap
from core.course.infra.graph_files import GRAPH_FILE, load_graph
from core.proofs.domain.values.ids import ProofId
from core.shared.domain.ids import TheoryItemId
from settings import BACKEND_DIR
from tests.fixtures.counterexamples import authored_challenges
from tests.fixtures.course import authored_course
from tests.fixtures.proofs import authored_proofs

COURSE = authored_course()
CHALLENGES, PROOFS = authored_challenges().specs, authored_proofs().proofs
GENERATED = BACKEND_DIR / "generats"
type Done = tuple[str, str]  # activity, id


@cache
def _documents() -> dict[str, str]:
    """{exercise or result: one of its documents in parts}."""
    found = {}
    for path in sorted((GENERATED / "errades").glob("*/*/*.json")):
        if json.loads(path.read_text(encoding="utf-8")).get("format") == "per_parts":
            found[path.parts[-3]] = path.stem
    return found


@cache
def _quizzes() -> dict[str, str]:
    return {p.parts[-3]: p.stem for p in sorted((GENERATED / "afirmacions").glob("*/*/*.json"))}


@cache
def _broken() -> BrokenResults:
    return load_broken_results(BACKEND_DIR / BROKEN_FILE)


@cache
def _connections() -> Connections:
    challenges = [
        Piece(
            id=c.id,
            title=c.title,
            items=[*(i for i in c.theory if not COURSE.theory[i].is_result), *([c.tested] if c.tested else [])],
        )
        for c in CHALLENGES.values()
    ]
    material = Material(
        documents=frozenset(_documents()),
        quizzes=frozenset(_quizzes()),
        proofs=[Piece(id=p.id, title=p.title, items=[p.theory]) for p in PROOFS.values()],
        challenges=challenges,
        shown=load_shown_solutions(BACKEND_DIR / SHOWN_FILE),
    )
    return Connections(COURSE, CourseMap(COURSE, load_graph(BACKEND_DIR / "graf" / GRAPH_FILE)), material)


@cache
def _finish(activity: str, id_: str, failed: bool) -> Onward:
    """What the reply that closes it says, for who did everything wrong or right."""
    c = _connections()
    match activity:
        case "exercicis":
            mistakes = _broken().by(COURSE.exercise(id_), COURSE.exercise(id_).mistake_ids) if failed else []
            return c.after_exercise(id_, [b.item for b in mistakes])
        case "errades" if id_ in COURSE.exercises:
            rested = [r.item_id for s in COURSE.exercise(id_).steps for r in s.theory] if failed else []
            return c.after_exercise_document(_documents()[id_], id_, rested)
        case "errades":
            item = TheoryItemId(id_)
            return c.after_result_document(_documents()[id_], item, missed_statement=failed, missed_proof=failed)
        case "afirmacions":
            quiz = _quizzes()[id_]
            wrong = [x.item for x in _broken().in_quiz(quiz).values()] if failed else []
            return c.after_quiz(quiz, id_, wrong)
        case "contraexemples":
            return c.after_challenge(id_)
        case _:
            return c.after_proof(id_)


def _everything() -> list[Done]:
    return [
        *(("exercicis", e) for e in COURSE.exercises),
        *(("errades", d) for d in _documents()),
        *(("afirmacions", q) for q in _quizzes()),
        *(("contraexemples", c) for c in CHALLENGES),
        *(("ordena", p) for p in PROOFS),
    ]


def _is_about_its_item(step: NextStep) -> bool:
    match step.activity:
        case "errades" | "afirmacions":
            return step.id == step.item
        case "ordena":
            proof = PROOFS[ProofId(step.id)]
            return proof.theory == step.item and step.title == proof.title
        case "contraexemples":
            spec = CHALLENGES[SpecId(step.id)]
            definition = step.item in spec.theory and not COURSE.theory[step.item or ""].is_result
            return (definition or step.item == spec.tested) and step.title == spec.title
        case "exercicis":
            return COURSE.exercise(step.id).uses(TheoryItemId(step.item or ""))


def test_a_step_that_names_a_result_opens_something_about_it() -> None:
    steps = [s for activity, i in _everything() for failed in (True, False) for s in _finish(activity, i, failed).steps]
    assert not [s for s in steps if s.item and not _is_about_its_item(s)]
    # The others open an exercise or a sheet, or the quiz or the document of what was finished.
    assert {s.id for s in steps if not s.item} <= {*COURSE.exercises, *COURSE.sheets}


def test_after_a_challenge_its_reserved_theory_is_not_named() -> None:
    """Nor anywhere while it is open: what there is about an item (`about`) does not lead from there to the challenge."""
    c = _connections()
    for spec in CHALLENGES.values():
        reserved = set(spec.reserved_theory) - set(spec.theory)
        assert not {s.item for s in c.after_challenge(spec.id).steps} & reserved
        assert not [i for i in reserved if spec.id in {p.id for p in c.about(i).challenges}]


def _shown(onward: Onward, done: set[Done]) -> list[NextStep]:
    """What the page shows (triaPassos() of frontend/connexions.js)."""
    by_activity: dict[str, NextStep] = {}
    for step in onward.steps:
        if (step.activity, step.id) not in done:
            by_activity.setdefault(step.activity, step)
    return list(by_activity.values())[:2]


CHOICES: dict[str, Callable[[int], int]] = {
    "always the first": lambda _: 0,
    "always the second": lambda _: 1,
    "in turns": lambda hop: hop % 2,
}


@pytest.mark.parametrize("choice", CHOICES)
@pytest.mark.parametrize("failed", [True, False], ids=["all wrong", "all right"])
def test_following_the_steps_never_comes_back(choice: str, failed: bool) -> None:
    """From every end of an activity, eight hops: always a way on that is not done, until the exercises of a topic."""
    for start in _everything():
        done: set[Done] = set()
        here = start
        for hop in range(8):
            onward = _finish(*here, failed)
            done |= {here, *(("contraexemples", c) for c in onward.solved)}
            shown = _shown(onward, done)
            last = (
                here[0] == "exercicis" and here[1] == COURSE.sheet(COURSE.exercise(here[1]).sheet_id).exercise_ids[-1]
            )
            assert shown or hop or last, start
            if not shown:
                break
            step = shown[min(CHOICES[choice](hop), len(shown) - 1)]
            if step.id in COURSE.sheets and step.activity == "exercicis":
                break  # the whole list: the student chooses
            here = (step.activity, step.id)


def test_the_solutions_already_shown_are_the_ones_of_the_material() -> None:
    """A quiz, a document, an exercise, a proof or a challenge that is new has to go through the checker
    (`scripts/find_shown_solutions.py`): until then no challenge is offered after it."""
    known = load_shown_solutions(BACKEND_DIR / SHOWN_FILE).solved
    parted = [p.stem for p in (GENERATED / "errades").glob("*/*/*.json") if '"per_parts"' in p.read_text("utf-8")]
    finished: Iterable[str] = [*_quizzes().values(), *parted, *COURSE.exercises, *CHALLENGES, *PROOFS]
    assert not set(finished) - known.keys()
    assert {c for solved in known.values() for c in solved} <= set(CHALLENGES)


@pytest.mark.parametrize(
    ("finished", "challenge"),
    [
        ("56f624b4afbf", "schwarz-trencat"),  # the quiz on Schwarz prints xy(x²−y²)/(x²+y²)
        ("bbcb1e14bc89", "iterats-enganyosos"),
        ("68df7662a656", "diferenciable-no-c1"),
        ("rectes-enganyoses", "rectes-discontinua"),  # one function passes both
        ("rectes-discontinua", "rectes-enganyoses"),
        ("schwarz-trencat", "schwarz-diferenciable"),
    ],
)
def test_the_solutions_the_review_found(finished: str, challenge: str) -> None:
    assert challenge in load_shown_solutions(BACKEND_DIR / SHOWN_FILE).solved[finished]
