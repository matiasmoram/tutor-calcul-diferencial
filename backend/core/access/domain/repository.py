from abc import ABC, abstractmethod

from core.access.domain.entities.access import Access
from core.access.domain.entities.activity import Activity
from core.access.domain.entities.participant import Participant
from core.shared.domain.ids import ActivityId


class ParticipantRepository(ABC):
    @abstractmethod
    async def known_as(self, participant: Participant) -> Participant:
        """The participant already stored with the same platform and user, or else this one, now stored."""


class ActivityRepository(ABC):
    @abstractmethod
    async def known_as(self, activity: Activity) -> Activity:
        """The activity already stored for the same platform and resource link, with its title and course brought up
        to date, or else this one, now stored."""

    @abstractmethod
    async def get(self, activity_id: ActivityId) -> Activity | None: ...


class AccessRepository(ABC):
    @abstractmethod
    async def add(self, access: Access) -> None: ...

    @abstractmethod
    async def find(self, token_digest: str) -> Access | None: ...

    @abstractmethod
    async def remove(self, token_digest: str) -> None: ...

    @abstractmethod
    async def forget_ended(self, now: float) -> None:
        """Deletes the accesses that ended by `now`."""


class LaunchNonceRepository(ABC):
    @abstractmethod
    async def use(self, nonce: str, now: float, forget_before: float) -> bool:
        """Records the nonce; False if it was recorded already. Nonces recorded before `forget_before` are dropped."""
