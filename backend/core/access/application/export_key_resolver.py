from core.access.domain.entities.export_key import ExportKey
from core.access.domain.exceptions import ExportKeyEndedException
from core.access.domain.repository import ExportKeyRepository
from core.access.domain.values.export_token import ExportToken
from core.shared.domain.clock import Clock


class ExportKeyResolver:
    """Which activity a key opens. Raises ExportKeyEndedException for one that opens nothing (any more)."""

    def __init__(self, keys: ExportKeyRepository, clock: Clock) -> None:
        self._keys = keys
        self._clock = clock

    async def resolve(self, token: str) -> ExportKey:
        try:
            digest = ExportToken(token).digest()
        except ValueError:
            raise ExportKeyEndedException() from None
        key = await self._keys.find(digest)
        if key is None or not key.is_live(self._clock.now()):
            raise ExportKeyEndedException()
        return key
