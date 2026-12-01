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


class ReviewScope(BaseModel):
    """Whose sessions a professor may review: those of their activity or, whoever runs the tool, everyone's."""

    model_config = ConfigDict(frozen=True)

    activity_id: ActivityId | None  # None: everyone's

    @classmethod
    def of_activity(cls, activity_id: ActivityId) -> "ReviewScope":
        return cls(activity_id=activity_id)

    @classmethod
    def everything(cls) -> "ReviewScope":
        return cls(activity_id=None)

    def covers(self, owner: SessionOwner | None) -> bool:
        if self.activity_id is None:
            return True
        return owner is not None and owner.activity_id == self.activity_id
