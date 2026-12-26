from core.shared.domain.ids import ActivityId, ExerciseId, ParticipantId
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.domain.paging import Period
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.application.statistics_reader import TutorStatisticsReader
from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.domain.services.statistics import HardStep, tutor_statistics
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.domain.values.tutor_practice import TutorPractice
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository
from tests.core.tutoring.builders import EX4C
from tests.fixtures.course import authored_course
from tests.owners import ACTIVITY, ANNA, BERNAT

COURSE = authored_course()
FIRST, SECOND = EX4C.step_ids[:2]
MISTAKE = next(m for m in EX4C.common_mistakes if m.misconception)


def _practice(state: SessionState, who: ParticipantId | None = ANNA.participant_id, exercise: str = EX4C.id):
    return TutorPractice(exercise_id=ExerciseId(exercise), participant_id=who, opened_at=1.0, state=state)


def test_a_session_without_a_word_is_not_practice() -> None:
    found = tutor_statistics([_practice(SessionState())], COURSE)
    assert found.visits == [] and found.exercises == []


def test_an_exercise_is_counted_over_its_sessions() -> None:
    every = tutor_statistics(
        [
            _practice(SessionState(turns=2, closed=True)),
            _practice(SessionState(turns=5, closed=True, shown=[FIRST])),
            _practice(SessionState(turns=2), BERNAT.participant_id),
        ],
        COURSE,
    )
    assert (every.solved, every.helped) == (2, 1)
    [found] = every.exercises
    assert (found.sessions, found.students, found.solved, found.helped, found.messages) == (3, 2, 2, 1, 3.0)


def test_the_hard_step_is_the_one_that_needed_most_help_in_most_sessions() -> None:
    """A step both hinted in detail and shown counts once in its session; light hints do not count."""
    states = [
        SessionState(turns=1, level_per_step={FIRST: 4, SECOND: 2}, shown=[FIRST]),
        SessionState(turns=1, level_per_step={SECOND: 3}),
        SessionState(turns=1, shown=[SECOND]),
    ]
    [found] = tutor_statistics([_practice(s) for s in states], COURSE).exercises
    assert found.hard_step == HardStep(step_id=SECOND, sessions=2)


def test_an_exercise_where_nobody_needed_help_has_no_hard_step() -> None:
    [found] = tutor_statistics([_practice(SessionState(turns=1, level_per_step={FIRST: 2}))], COURSE).exercises
    assert found.hard_step is None


def test_a_misconception_counts_once_per_session_and_unknown_mistakes_are_left_out() -> None:
    seen = SessionState(turns=3, mistakes_seen={MISTAKE.id: 4, "altre": 2})
    found = tutor_statistics([_practice(seen), _practice(seen), _practice(seen, exercise="t9-99")], COURSE)
    assert [(m.misconception_id, m.sessions, m.exercises) for m in found.misconceptions] == [
        (MISTAKE.misconception, 2, 1)
    ]
    assert [e.exercise_id for e in found.exercises] == [EX4C.id, "t9-99"]  # the most practised first


async def test_only_the_scope_and_the_period_are_read(session_provider: SQLModelSessionProvider) -> None:
    repository = SQLModelTutorSessionRepository(session_provider)
    elsewhere = SessionOwner(participant_id=ANNA.participant_id, activity_id=ActivityId.generate())
    for at, owner in ((1.0, ANNA), (2.0, ANNA), (3.0, BERNAT), (2.0, elsewhere), (2.0, None)):
        session = TutorSession.start(EX4C.id, at, owner)
        session.state = SessionState(turns=1, shown=[FIRST])
        await repository.add(session)
    reader = TutorStatisticsReader(COURSE, repository)
    here = ReviewScope.of_activity(ACTIVITY)
    assert len((await reader.read(here, Period())).visits) == 3
    [visit] = (await reader.read(here, Period(since=2.0, until=3.0))).visits
    assert visit.participant_id == ANNA.participant_id
    everyone = await reader.read(ReviewScope.everything(), Period())
    assert len(everyone.visits) == 5 and everyone.helped == 5
