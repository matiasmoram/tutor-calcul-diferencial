from core.access.domain.entities.access import Access
from core.access.domain.repository import AccessRepository


class AccessEnder:
    """Whoever leaves ends their access, before it ends by itself."""

    def __init__(self, accesses: AccessRepository) -> None:
        self._accesses = accesses

    async def end(self, access: Access) -> None:
        await self._accesses.remove(access.token_digest)
