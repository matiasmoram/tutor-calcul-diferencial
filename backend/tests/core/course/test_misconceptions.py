"""The shared catalogue of misconceptions: every common mistake of every sheet names one of it."""

import pytest

from core.course.domain.entities.misconception import Misconception
from core.course.domain.exceptions import InvalidCourseContentException
from core.tutoring.domain.services.policy import misconceptions_of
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
    with pytest.raises(InvalidCourseContentException, match="unknown misconceptions"):
        course.model_copy(update={"misconceptions": {}}).model_post_init(None)
    course.model_copy(update={"misconceptions": {"x": Misconception(id="x", name="x", description="")}})


def test_a_turns_mistakes_become_misconceptions() -> None:
    ex = authored_course().exercise("t2-4c")
    first, second = ex.common_mistakes[:2]
    found = misconceptions_of(ex, [first.id, "altre", second.id, first.id])
    assert found == list(dict.fromkeys([first.misconception, second.misconception]))
