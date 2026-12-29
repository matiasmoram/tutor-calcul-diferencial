"""What there is about a result of the notes, and where to go after finishing something: only what is ready.

These steps name what an exercise uses, so they are only asked for once it is closed or corrected. A challenge that the
work just finished solves is never one of them."""

from collections.abc import Iterable, Iterator, Sequence
from itertools import chain, zip_longest

from core.connections.domain.entities.material import Material, Onward, Piece, Practice
from core.connections.domain.values.next_step import Activity, NextStep, Reason
from core.course.domain.entities.course import Course
from core.course.domain.services.course_map import CourseMap
from core.shared.domain.ids import TheoryItemId

_FEW = 5  # exercises offered at most: the page shows the first one that is not done


class Connections:
    def __init__(self, course: Course, course_map: CourseMap, material: Material) -> None:
        self._course = course
        self._map = course_map
        self._material = material

    def about(self, item: TheoryItemId) -> Practice:
        """Raises if the notes do not have it."""
        self._course.theory_item(item)
        return Practice(
            document=item in self._material.documents,
            quiz=item in self._material.quizzes,
            proofs=_about(self._material.proofs, item),
            challenges=_about(self._material.challenges, item),
            exercises=self._map.exercises_naming(item),
        )

    def after_exercise(self, exercise_id: str, failed: Sequence[TheoryItemId]) -> Onward:
        """Closed with the tutor. `failed`: what the mistakes made on the way break."""
        own = [NextStep(activity="errades", id=exercise_id, reason="mateix_exercici")]
        return self._onward(
            exercise_id,
            own if exercise_id in self._material.documents else [],
            self._by_turns(exercise_id, failed, "ha_fallat", ("afirmacions", "contraexemples", "errades")),
            self._rest_of_sheet(exercise_id),
        )

    def after_exercise_document(self, document_id: str, exercise_id: str, rested_on: Sequence[TheoryItemId]) -> Onward:
        """`rested_on`: the theory of the steps whose mistake was missed."""
        return self._onward(
            document_id,
            [NextStep(activity="exercicis", id=exercise_id, reason="fes_lo")],
            self._by_turns(document_id, rested_on, "es_recolza", ("afirmacions", "contraexemples", "errades")),
            self._rest_of_sheet(exercise_id),
        )

    def after_result_document(
        self, document_id: str, item: TheoryItemId, *, missed_statement: bool, missed_proof: bool
    ) -> Onward:
        """A wrong hypothesis is understood with a function that breaks it; a wrong step, by putting the proof together."""
        order: tuple[Activity, ...] = ("ordena", "afirmacions", "contraexemples")
        if missed_statement:
            order = ("contraexemples", "afirmacions", "ordena")
        reason: Reason = "ha_fallat" if missed_statement or missed_proof else "mateix_resultat"
        return self._onward(document_id, self._about_result(document_id, item, reason, order), self._in_problems(item))

    def after_quiz(self, quiz_id: str, source_id: str, failed: Sequence[TheoryItemId]) -> Onward:
        """`source_id`: a topic or a result. `failed`: what the statements they got wrong contradict, once for each. The
        result of the quiz goes first, and then the ones failed more times."""
        items = sorted(dict.fromkeys(failed), key=lambda i: (i != source_id, -failed.count(i)))
        steps = self._by_turns(quiz_id, items, "ha_fallat", ("contraexemples", "errades", "ordena"))
        if source_id not in self._course.theory:
            return self._onward(quiz_id, steps, [NextStep(activity="exercicis", id=source_id, reason="tema")])
        item = TheoryItemId(source_id)
        same = self._about_result(quiz_id, item, "mateix_resultat", ("errades", "ordena", "contraexemples"))
        return self._onward(quiz_id, steps, same, self._in_problems(item))

    def after_challenge(self, challenge_id: str) -> Onward:
        """The result it puts to the test in another activity, and other challenges about the same."""
        done = next(c for c in self._material.challenges if c.id == challenge_id)
        others = [
            NextStep(activity="contraexemples", id=c.id, reason="mateix_resultat", item=i, title=c.title)
            for i in reversed(done.items)  # the result, after the definitions
            for c in self._unsolved(challenge_id, i)
            if c.id != challenge_id
        ]
        return self._onward(
            challenge_id,
            self._by_turns(challenge_id, reversed(done.items), "mateix_resultat", ("afirmacions", "errades", "ordena")),
            others,
            [NextStep(activity="exercicis", id=f"tema-{done.topic}", reason="tema")],
        )

    def after_proof(self, proof_id: str) -> Onward:
        done = next(p for p in self._material.proofs if p.id == proof_id)
        [item] = done.items
        others = [
            NextStep(activity="ordena", id=p.id, reason="altra_part", item=item, title=p.title)
            for p in _about(self._material.proofs, item)
            if p.id != proof_id
        ]
        same = self._about_result(proof_id, item, "mateix_resultat", ("errades", "afirmacions", "contraexemples"))
        return self._onward(proof_id, others, same, self._in_problems(item))

    def _onward(self, finished: str, *groups: Iterable[NextStep]) -> Onward:
        steps: dict[tuple[Activity, str], NextStep] = {}  # each once, with the first reason
        for step in chain(*groups):
            steps.setdefault((step.activity, step.id), step)
        return Onward(steps=list(steps.values()), solved=self._material.shown.after(finished))

    def _unsolved(self, finished: str, item: TheoryItemId) -> list[Piece]:
        """The challenges about the item that the work just finished does not solve."""
        about = _about(self._material.challenges, item)
        return [c for c in about if not self._material.shown.may_solve(finished, c.id)]

    def _about_result(
        self, finished: str, item: TheoryItemId, reason: Reason, order: Iterable[Activity]
    ) -> Iterator[NextStep]:
        """What is ready about it, in that order."""
        about = self.about(item)
        pieces = {"ordena": about.proofs, "contraexemples": self._unsolved(finished, item)}
        for activity in order:
            if (activity == "errades" and about.document) or (activity == "afirmacions" and about.quiz):
                yield NextStep(activity=activity, id=item, reason=reason, item=item)
            for piece in pieces.get(activity, []):
                yield NextStep(activity=activity, id=piece.id, reason=reason, item=item, title=piece.title)

    def _by_turns(
        self, finished: str, items: Iterable[TheoryItemId], reason: Reason, order: tuple[Activity, ...]
    ) -> list[NextStep]:
        """The first thing about each item, then the second one…: two items deserve a step each before one gets two."""
        turns = zip_longest(*(self._about_result(finished, i, reason, order) for i in items))
        return [step for turn in turns for step in turn if step is not None]

    def _in_problems(self, item: TheoryItemId) -> list[NextStep]:
        """The problems that name it and where a step uses it, from their first part: the others often rest on it. After
        them, the exercises of its topic. Not a problem whose first part the item solves."""
        used = [e for e in self._map.exercises_naming(item) if self._course.exercise(e).uses(item)]
        first = dict.fromkeys(self._first_part(e) for e in used)
        open_ = [e for e in first if item not in self._course.reserved_ids(self._course.exercise(e))]
        return [
            *(NextStep(activity="exercicis", id=e, reason="mateix_resultat", item=item) for e in open_[:_FEW]),
            NextStep(activity="exercicis", id=f"tema-{self._course.theory_item(item).topic}", reason="tema"),
        ]

    def _first_part(self, exercise_id: str) -> str:
        sheet = self._course.sheet(self._course.exercise(exercise_id).sheet_id)
        return next(p.exercise_ids[0] for p in sheet.problems if exercise_id in p.exercise_ids)

    def _rest_of_sheet(self, exercise_id: str) -> list[NextStep]:
        """The exercises after it, and the quiz of the whole topic."""
        exercise = self._course.exercise(exercise_id)
        ids = self._course.sheet(exercise.sheet_id).exercise_ids
        rest = ids[ids.index(exercise.id) + 1 :]
        following = [NextStep(activity="exercicis", id=e, reason="seguent") for e in rest]
        sheet = str(exercise.sheet_id)
        quiz = [NextStep(activity="afirmacions", id=sheet, reason="fi_del_tema")] if not rest else []
        return [*following[:_FEW], *(q for q in quiz if sheet in self._material.quizzes)]


def _about(pieces: Iterable[Piece], item: TheoryItemId) -> list[Piece]:
    return [p for p in pieces if item in p.items]
