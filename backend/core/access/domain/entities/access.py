from pydantic import BaseModel

from core.access.domain.values.access_token import AccessToken
from core.access.domain.values.role import Role
from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.domain.ownership import SessionOwner

ACCESS_LIFETIME_S = 8 * 3600.0


class Access(BaseModel):
    """The right a launch grants: one participant, in one activity, with one role, for a limited time."""

    token_digest: str
    participant_id: ParticipantId
    activity_id: ActivityId
    role: Role
    created_at: float
    expires_at: float

    @classmethod
    def grant(
        cls, token: AccessToken, participant_id: ParticipantId, activity_id: ActivityId, role: Role, now: float
    ) -> "Access":
        return cls(
            token_digest=token.digest(),
            participant_id=participant_id,
            activity_id=activity_id,
            role=role,
            created_at=now,
            expires_at=now + ACCESS_LIFETIME_S,
        )

    @property
    def owner(self) -> SessionOwner:
        """Whose the sessions opened with this access are."""
        return SessionOwner(participant_id=self.participant_id, activity_id=self.activity_id)

    @property
    def is_professor(self) -> bool:
        return self.role == "professor"

    def is_live(self, now: float) -> bool:
        return now < self.expires_at
