"""What there is about a result of the notes, and where to go after finishing something. Only what is ready, at most
`MAX_STEPS`, and each to a different activity.

These steps name what an exercise uses, so they are only asked for once it is closed or corrected."""

from collections.abc import Iterable, Iterator, Sequence

from core.connections.domain.entities.material import Material, Piece, Practice
from core.connections.domain.values.next_step import Activity, NextStep, Reason
from core.course.domain.entities.course import Course
from core.course.domain.services.course_map import CourseMap
from core.shared.domain.ids import TheoryItemId

MAX_STEPS = 2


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

    def after_exercise(self, exercise_id: str, failed: Sequence[TheoryItemId]) -> list[NextStep]:
        """Closed with the tutor. `failed`: what the mistakes made on the way break."""
        own = [NextStep(activity="errades", id=exercise_id, reason="mateix_exercici")]
        return _chosen(
            [
                *(own if exercise_id in self._material.documents else []),
                *self._one_of_each(failed, "ha_fallat", ("afirmacions", "contraexemples", "errades")),
                *self._next_in_sheet(exercise_id),
            ]
        )

    def after_exercise_document(self, exercise_id: str, rested_on: Sequence[TheoryItemId]) -> list[NextStep]:
        """`rested_on`: the theory of the steps whose mistake was missed."""
        return _chosen(
            [
                NextStep(activity="exercicis", id=exercise_id, reason="fes_lo"),
                *self._one_of_each(rested_on, "es_recolza", ("afirmacions", "contraexemples", "errades")),
            ]
        )

    def after_result_document(
        self, item: TheoryItemId, *, missed_statement: bool, missed_proof: bool
    ) -> list[NextStep]:
        """A wrong hypothesis is understood with a function that breaks it; a wrong step, by putting the proof together."""
        order: tuple[Activity, ...] = ("ordena", "afirmacions", "contraexemples")
        if missed_statement:
            order = ("contraexemples", "afirmacions", "ordena")
        reason: Reason = "ha_fallat" if missed_statement or missed_proof else "mateix_resultat"
        return _chosen([*self._about_result(item, reason, order), self._in_problems(item)])

    def after_quiz(self, source_id: str, failed: Sequence[TheoryItemId]) -> list[NextStep]:
        """`source_id`: a topic or a result. `failed`: what the statements they got wrong contradict, once for each. The
        result of the quiz goes first, and then the ones failed more times."""
        order: tuple[Activity, ...] = ("contraexemples", "errades", "ordena")
        items = sorted(dict.fromkeys(failed), key=lambda i: (i != source_id, -failed.count(i)))
        steps = self._one_of_each(items, "ha_fallat", order)
        if source_id not in self._course.theory:
            return _chosen([*steps, NextStep(activity="exercicis", id=source_id, reason="tema")])
        item = TheoryItemId(source_id)
        same = self._about_result(item, "mateix_resultat", ("errades", "ordena", "contraexemples"))
        return _chosen([*steps, *same, self._in_problems(item)])

    def after_challenge(self, challenge_id: str) -> list[NextStep]:
        """Its theorem in another activity, and another challenge about the same."""
        done = next(c for c in self._material.challenges if c.id == challenge_id)
        results = [i for i in done.items if self._course.theory[i].is_result]
        others = [
            NextStep(activity="contraexemples", id=c.id, reason="mateix_resultat", item=i, title=c.title)
            for i in [*results, *done.items]
            for c in _about(self._material.challenges, i)
            if c.id != challenge_id
        ]
        same = self._one_of_each(results, "mateix_resultat", ("afirmacions", "errades", "ordena"))
        return _chosen([*same, *others])

    def after_proof(self, proof_id: str) -> list[NextStep]:
        done = next(p for p in self._material.proofs if p.id == proof_id)
        [item] = done.items
        others = [
            NextStep(activity="ordena", id=p.id, reason="altra_part", item=item, title=p.title)
            for p in _about(self._material.proofs, item)
            if p.id != proof_id
        ]
        same = self._about_result(item, "mateix_resultat", ("errades", "afirmacions", "contraexemples"))
        return _chosen([*others, *same, self._in_problems(item)])

    def _about_result(self, item: TheoryItemId, reason: Reason, order: Iterable[Activity]) -> Iterator[NextStep]:
        """What is ready about it, in that order."""
        about = self.about(item)
        for activity in order:
            if (activity == "errades" and about.document) or (activity == "afirmacions" and about.quiz):
                yield NextStep(activity=activity, id=item, reason=reason, item=item)
            for piece in {"ordena": about.proofs, "contraexemples": about.challenges}.get(activity, []):
                yield NextStep(activity=activity, id=piece.id, reason=reason, item=item, title=piece.title)

    def _one_of_each(
        self, items: Iterable[TheoryItemId], reason: Reason, order: tuple[Activity, ...]
    ) -> list[NextStep]:
        """The first thing there is about each item: two items deserve a step each before one gets two."""
        first = (next(self._about_result(i, reason, order), None) for i in items)
        return [step for step in first if step is not None]

    def _in_problems(self, item: TheoryItemId) -> NextStep:
        """The first exercise that names it or, without any, those of its topic."""
        for exercise_id in self._map.exercises_naming(item):
            return NextStep(activity="exercicis", id=exercise_id, reason="mateix_resultat", item=item)
        return NextStep(activity="exercicis", id=f"tema-{self._course.theory_item(item).topic}", reason="tema")

    def _next_in_sheet(self, exercise_id: str) -> list[NextStep]:
        """The next exercise or, at the end, the quiz of the whole topic."""
        exercise = self._course.exercise(exercise_id)
        ids = self._course.sheet(exercise.sheet_id).exercise_ids
        if exercise.id != ids[-1]:
            return [NextStep(activity="exercicis", id=ids[ids.index(exercise.id) + 1], reason="seguent")]
        sheet = str(exercise.sheet_id)
        return (
            [NextStep(activity="afirmacions", id=sheet, reason="fi_del_tema")]
            if sheet in self._material.quizzes
            else []
        )


def _about(pieces: Iterable[Piece], item: TheoryItemId) -> list[Piece]:
    return [p for p in pieces if item in p.items]


def _chosen(candidates: Iterable[NextStep]) -> list[NextStep]:
    by_activity: dict[Activity, NextStep] = {}
    for step in candidates:
        by_activity.setdefault(step.activity, step)
    return list(by_activity.values())[:MAX_STEPS]
