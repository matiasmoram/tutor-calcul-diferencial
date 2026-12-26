from pydantic import BaseModel, ConfigDict

from core.shared.domain.ids import ExerciseId, ParticipantId
from core.tutoring.domain.values.session_state import SessionState


class TutorPractice(BaseModel):
    """What the statistics need of a tutor session: how it ended, without the conversation."""

    model_config = ConfigDict(frozen=True)

    exercise_id: ExerciseId
    participant_id: ParticipantId | None
    opened_at: float
    state: SessionState
