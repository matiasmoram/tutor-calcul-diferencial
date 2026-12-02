from pydantic import BaseModel

from core.access.domain.entities.access import Access
from core.access.domain.entities.export_key import ExportKey
from core.access.domain.repository import ExportKeyRepository
from core.access.domain.values.export_token import ExportToken
from core.shared.domain.clock import Clock


class IssuedExportKey(BaseModel):
    token: ExportToken  # the only time it exists outside the professor's hands
    key: ExportKey


class ExportKeyIssuer:
    """A professor has one key per activity: a new one replaces the previous one."""

    def __init__(self, keys: ExportKeyRepository, clock: Clock) -> None:
        self._keys = keys
        self._clock = clock

    async def issue(self, access: Access) -> IssuedExportKey:
        token = ExportToken.generate()
        now = self._clock.now()
        key = ExportKey.issue(token, access, now)
        await self._keys.forget_ended(now)
        await self._keys.replace(key)
        return IssuedExportKey(token=token, key=key)

    async def revoke(self, access: Access) -> None:
        await self._keys.revoke(access.owner)
