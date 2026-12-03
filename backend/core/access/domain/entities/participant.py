from pydantic import BaseModel

from core.shared.domain.ids import ParticipantId


class Participant(BaseModel):
    """A person who enters from a learning platform, known only by the platform's identifier."""

    id: ParticipantId
    platform: str
    platform_user_id: str
    created_at: float

    @classmethod
    def enrol(cls, platform: str, platform_user_id: str, now: float) -> "Participant":
        return cls(id=ParticipantId.generate(), platform=platform, platform_user_id=platform_user_id, created_at=now)
