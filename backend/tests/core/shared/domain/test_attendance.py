from datetime import UTC, date, datetime

from core.shared.domain.attendance import Attendance, Visit
from core.shared.domain.ids import ParticipantId

ANNA, BERNAT = ParticipantId.generate(), ParticipantId.generate()


def _visit(day: str, who: ParticipantId | None = ANNA) -> Visit:
    return Visit(at=datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp(), participant_id=who)


def test_a_student_counts_once_and_anonymous_sessions_count_as_nobody() -> None:
    use = Attendance.of(
        [_visit("2026-12-01"), _visit("2026-12-02"), _visit("2026-12-02", BERNAT), _visit("2026-12-02", None)]
    )
    assert (use.sessions, use.students, use.anonymous_sessions) == (4, 2, 1)


def test_weeks_start_on_monday_and_the_empty_ones_between_stay() -> None:
    use = Attendance.of(
        [_visit("2026-12-20T23:59:59"), _visit("2026-12-21"), _visit("2026-12-01"), _visit("2026-12-06")]
    )
    assert [(w.start, w.sessions) for w in use.weeks] == [
        (date(2026, 11, 30), 2),
        (date(2026, 12, 7), 0),
        (date(2026, 12, 14), 1),
        (date(2026, 12, 21), 1),
    ]


def test_without_visits_there_is_nothing() -> None:
    assert Attendance.of([]) == Attendance(sessions=0, students=0, anonymous_sessions=0, weeks=[])
