from pydantic import BaseModel

from core.access.domain.entities.access import Access
from core.access.domain.entities.review_key import ReviewKey
from core.access.domain.repository import ReviewKeyRepository
from core.access.domain.values.review_token import ReviewToken
from core.shared.domain.clock import Clock


class IssuedReviewKey(BaseModel):
    token: ReviewToken  # the only time it exists outside the professor's hands
    key: ReviewKey


class ReviewKeyIssuer:
    """A professor has one key per activity: a new one replaces the previous one."""

    def __init__(self, keys: ReviewKeyRepository, clock: Clock) -> None:
        self._keys = keys
        self._clock = clock

    async def issue(self, access: Access) -> IssuedReviewKey:
        token = ReviewToken.generate()
        key = ReviewKey.issue(token, access, self._clock.now())
        await self._keys.replace(key)
        return IssuedReviewKey(token=token, key=key)

    async def revoke(self, access: Access) -> None:
        await self._keys.revoke(access.owner)
