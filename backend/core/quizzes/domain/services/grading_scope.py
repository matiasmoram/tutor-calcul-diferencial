"""What each grading call is for and what it may see, decided by code before any model is asked."""

import re

from core.course.domain.entities.course import Course
from core.course.domain.entities.theory_item import TheoryItem
from core.course.domain.services.citations import cited_items
from core.quizzes.domain.entities.grading import Answer
from core.quizzes.domain.values.grading_inputs import AnsweredStatement

MAX_STUDENT_CITATIONS = 4
# Anything sympy could be asked about states a value: a digit, an equality, a limit.
_COMPUTATION = re.compile(r"[\d=≠→]|\\(?:lim|to|neq|infty|frac)\b|\bl[ií]mits?\b|\bderivad", re.IGNORECASE)


def needs_grader(answer: Answer) -> bool:
    """With nothing written there is no argument to judge."""
    return bool(answer.justification.strip())


def may_state_computation(answer: Answer) -> bool:
    return _COMPUTATION.search(answer.justification) is not None


def grading_theory(course: Course, topic: int, answered: AnsweredStatement) -> list[TheoryItem]:
    """The items the model solution cites, then those the student names ("Teorema 23 del Tema 2"): what a judgement
    of this answer can depend on, instead of the notes of the whole topic."""
    numbered = [it for it in course.theory.values() if it.number is not None]
    named = cited_items(answered.answer.justification, numbered, topic)[:MAX_STUDENT_CITATIONS]
    ids = dict.fromkeys([*answered.statement.theory, *named])
    return [course.theory[i] for i in ids if i in course.theory]
