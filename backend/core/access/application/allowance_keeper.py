import math
from collections import Counter
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

from core.access.domain.exceptions import AllowanceInUseException, AnswersSpentException, GenerationsSpentException
from core.access.domain.ports import UseCounter
from core.access.domain.services.day import day_of
from core.access.domain.values.viewer import Viewer
from core.shared.domain.clock import Clock
from core.shared.domain.ids import ParticipantId


class AllowanceKeeper:
    """How many times a day a student may use something that costs money. None: no limit, and nothing is counted.

    What is used is counted from the rows that a finished use stores, so it survives a restart and a failed use costs
    nothing. The uses in progress, which have stored nothing yet, are counted in process memory, like the rate limiter:
    enough for one server process. Visitors who did not enter from a platform cannot be told apart: together they are
    one more student."""

    def __init__(
        self,
        limit: int | None,
        counters: Sequence[UseCounter],
        refusal: type[GenerationsSpentException] | type[AnswersSpentException],
        clock: Clock,
    ) -> None:
        self._limit = limit
        self._counters = counters
        self._refusal = refusal
        self._clock = clock
        self._in_progress: Counter[ParticipantId | None] = Counter()

    @asynccontextmanager
    async def use(self, viewer: Viewer) -> AsyncIterator[None]:
        """One use, from before it costs anything until its row is stored. Raises AllowanceSpentException, or
        AllowanceInUseException when what is left is in progress."""
        if self._limit is None or not viewer.has_daily_limits:
            yield
            return
        student = viewer.access.participant_id if viewer.access else None
        # Read before the query: one that ends while this one counts may be counted twice, but never missed.
        ahead = self._in_progress[student]
        self._in_progress[student] += 1
        try:
            now = self._clock.now()
            start, end = day_of(now)
            stored = await self._stored(student, start)
            if ahead and stored + ahead >= self._limit:  # perhaps for one counted twice
                ahead = self._in_progress[student] - 1
                stored = await self._stored(student, start)
            if stored >= self._limit:
                raise self._refusal(self._limit, student is not None, math.ceil(end - now))
            if stored + ahead >= self._limit:
                raise AllowanceInUseException()
            yield
        finally:
            self._in_progress -= Counter([student])  # forgets whoever has none left

    async def _stored(self, student: ParticipantId | None, since: float) -> int:
        return sum([await count(student, since) for count in self._counters])
