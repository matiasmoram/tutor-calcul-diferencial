from pydantic import BaseModel, ConfigDict

from core.shared.domain.ids import ActivityId, ParticipantId


class SessionOwner(BaseModel):
    """Whose work a practice session is: a participant, inside the activity they entered from."""

    model_config = ConfigDict(frozen=True)

    participant_id: ParticipantId
    activity_id: ActivityId


class OwnedSession(BaseModel):
    """A practice session, reachable only by whoever opened it. One opened anonymously (no ``owner``) is reachable only
    anonymously: a caller that forgets to say who is asking reaches nobody's work."""

    owner: SessionOwner | None = None

    def belongs_to(self, requester: SessionOwner | None) -> bool:
        return self.owner == requester
