"""How much a tool is used: who practised and when, whatever they practised."""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Self

from pydantic import BaseModel, ConfigDict

from core.shared.domain.ids import ParticipantId


class Visit(BaseModel):
    """A practice session in which the student did something."""

    model_config = ConfigDict(frozen=True)

    at: float
    participant_id: ParticipantId | None  # None: an anonymous session


class Week(BaseModel):
    start: date  # a Monday, in UTC
    sessions: int


class Attendance(BaseModel):
    sessions: int
    students: int  # the known ones: nobody can tell how many people are behind the anonymous sessions
    anonymous_sessions: int
    weeks: list[Week]  # from the first with a session to the last, the empty ones between them included

    @classmethod
    def of(cls, visits: Sequence[Visit]) -> Self:
        per_week = Counter(_monday(v.at) for v in visits)
        weeks: list[Week] = []
        if per_week:
            start, last = min(per_week), max(per_week)
            while start <= last:
                weeks.append(Week(start=start, sessions=per_week[start]))
                start += timedelta(weeks=1)
        return cls(
            sessions=len(visits),
            students=students_in(visits),
            anonymous_sessions=sum(v.participant_id is None for v in visits),
            weeks=weeks,
        )


def students_in(visits: Sequence[Visit]) -> int:
    return len({v.participant_id for v in visits} - {None})


def _monday(at: float) -> date:
    day = datetime.fromtimestamp(at, UTC).date()
    return day - timedelta(days=day.weekday())
