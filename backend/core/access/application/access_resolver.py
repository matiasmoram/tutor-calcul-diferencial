from pydantic import BaseModel

from core.access.domain.entities.access import Access
from core.access.domain.entities.activity import Activity
from core.access.domain.exceptions import AccessEndedException
from core.access.domain.repository import AccessRepository, ActivityRepository
from core.access.domain.values.access_token import AccessToken
from core.shared.domain.clock import Clock


class EnteredActivity(BaseModel):
    access: Access
    activity: Activity


class AccessResolver:
    """Who a browser's token stands for. Raises AccessEndedException for a token that opens nothing (any more)."""

    def __init__(self, accesses: AccessRepository, activities: ActivityRepository, clock: Clock) -> None:
        self._accesses = accesses
        self._activities = activities
        self._clock = clock

    async def resolve(self, token: str) -> EnteredActivity:
        try:
            digest = AccessToken(token).digest()
        except ValueError:
            raise AccessEndedException() from None
        access = await self._accesses.find(digest)
        if access is None or not access.is_live(self._clock.now()):
            raise AccessEndedException()
        activity = await self._activities.get(access.activity_id)
        if activity is None:
            raise AccessEndedException()
        return EnteredActivity(access=access, activity=activity)
