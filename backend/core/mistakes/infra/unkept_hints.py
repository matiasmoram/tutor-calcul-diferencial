from core.mistakes.domain.repository import AskedHintRepository
from core.mistakes.domain.values.asked_hint import AskedHint
from core.shared.domain.ids import ParticipantId, SessionId


class UnkeptHints(AskedHintRepository):
    """For a database that has no table for the hints yet: they are given but not remembered."""

    async def add(self, session_id: SessionId, hint: AskedHint) -> None:
        pass

    async def of_sessions(self, session_ids: list[SessionId]) -> dict[SessionId, list[AskedHint]]:
        return {session_id: [] for session_id in session_ids}

    async def live_since(self, participant_id: ParticipantId | None, since: float) -> int:
        return 0
