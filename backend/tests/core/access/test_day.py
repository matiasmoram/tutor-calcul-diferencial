"""The day of a limit is the course's: from midnight to midnight in Barcelona, whatever the server's time zone."""

from datetime import datetime

import pytest

from core.access.domain.services.day import day_of


def _at(iso: str) -> float:
    return datetime.fromisoformat(iso).timestamp()


@pytest.mark.parametrize(
    ("now", "start", "end"),
    [
        ("2026-12-28T12:00+01:00", "2026-12-28T00:00+01:00", "2026-12-29T00:00+01:00"),
        ("2026-12-28T23:30+00:00", "2026-12-29T00:00+01:00", "2026-12-30T00:00+01:00"),  # tomorrow here already
        ("2026-12-28T00:00+01:00", "2026-12-28T00:00+01:00", "2026-12-29T00:00+01:00"),
        ("2027-03-28T12:00+02:00", "2027-03-28T00:00+01:00", "2027-03-29T00:00+02:00"),  # 23 hours
        ("2026-10-25T02:30+01:00", "2026-10-25T00:00+02:00", "2026-10-26T00:00+01:00"),  # 25, in the repeated one
    ],
)
def test_a_day_goes_from_midnight_to_midnight(now: str, start: str, end: str) -> None:
    assert day_of(_at(now)) == (_at(start), _at(end))
