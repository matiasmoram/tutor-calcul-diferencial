import asyncio
from collections.abc import Awaitable, Callable, Hashable

from core.shared.domain.single_flight import SingleFlight


class FullFlight[K: Hashable, V](SingleFlight[K, V]):
    """The work starts once `callers` callers have arrived, so that they share it whatever each one's queries took."""

    def __init__(self, callers: int) -> None:
        super().__init__()
        self._missing = callers
        self._full = asyncio.Event()

    async def run(self, key: K, work: Callable[[], Awaitable[V]]) -> V:
        self._missing -= 1
        if self._missing == 0:
            self._full.set()

        async def full() -> V:
            await self._full.wait()
            return await work()

        return await super().run(key, full)
