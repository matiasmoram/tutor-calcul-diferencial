from pydantic import BaseModel

from core.access.domain.entities.access import Access
from core.access.domain.exceptions import ProfessorsOnlyException
from core.access.domain.values.review_token import ReviewToken
from core.shared.domain.ids import ActivityId, ParticipantId

REVIEW_KEY_LIFETIME_S = 30 * 24 * 3600.0


class ReviewKey(BaseModel):
    """Lets a professor's program read the record of one activity, and do nothing else."""

    token_digest: str
    participant_id: ParticipantId
    activity_id: ActivityId
    created_at: float
    expires_at: float

    @classmethod
    def issue(cls, token: ReviewToken, access: Access, now: float) -> "ReviewKey":
        """Raises ProfessorsOnlyException unless the access is a professor's."""
        if not access.is_professor:
            raise ProfessorsOnlyException()
        return cls(
            token_digest=token.digest(),
            participant_id=access.participant_id,
            activity_id=access.activity_id,
            created_at=now,
            expires_at=now + REVIEW_KEY_LIFETIME_S,
        )

    def is_live(self, now: float) -> bool:
        return now < self.expires_at
