from core.access.domain.entities.review_key import ReviewKey
from core.access.domain.exceptions import ReviewKeyEndedException
from core.access.domain.repository import ReviewKeyRepository
from core.access.domain.values.review_token import ReviewToken
from core.shared.domain.clock import Clock


class ReviewKeyResolver:
    """Which activity a key opens. Raises ReviewKeyEndedException for one that opens nothing (any more)."""

    def __init__(self, keys: ReviewKeyRepository, clock: Clock) -> None:
        self._keys = keys
        self._clock = clock

    async def resolve(self, token: str) -> ReviewKey:
        try:
            digest = ReviewToken(token).digest()
        except ValueError:
            raise ReviewKeyEndedException() from None
        key = await self._keys.find(digest)
        if key is None or not key.is_live(self._clock.now()):
            raise ReviewKeyEndedException()
        return key
