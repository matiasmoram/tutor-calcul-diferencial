"""The shared catalogue of misconceptions: every common mistake of every sheet names one of it."""

import pytest

from core.course.domain.entities.course import Course
from core.course.domain.exceptions import InvalidCourseContentException
from tests.fixtures.course import authored_course


def test_every_common_mistake_names_a_misconception_of_the_catalogue() -> None:
    course = authored_course()
    mistakes = [m for ex in course.exercises.values() for m in ex.common_mistakes]
    assert len(course.misconceptions) >= 30
    assert all(m.misconception in course.misconceptions for m in mistakes)
    # Shared: most entries gather mistakes of several topics.
    topics = {
        name: {ex.topic for ex in course.exercises.values() for m in ex.common_mistakes if m.misconception == name}
        for name in course.misconceptions
    }
    assert sum(len(t) > 1 for t in topics.values()) * 2 > len(topics)


def test_an_unknown_misconception_does_not_load() -> None:
    course = authored_course()
    exercise = course.exercise("t2-4c")
    known = dict(course.misconceptions)
    del known[exercise.common_mistakes[0].misconception]
    with pytest.raises(InvalidCourseContentException, match="unknown misconceptions"):
        Course(
            topics=course.topics,
            theory=course.theory,
            sheets={},
            exercises={exercise.id: exercise},
            misconceptions=known,
        )


def test_a_turns_mistakes_become_misconceptions() -> None:
    ex = authored_course().exercise("t2-4c")
    first, second = ex.common_mistakes[:2]
    found = ex.misconceptions_of([first.id, "altre", second.id, first.id])
    assert found == list(dict.fromkeys([first.misconception, second.misconception]))
