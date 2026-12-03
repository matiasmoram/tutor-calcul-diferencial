"""Two students of one activity, for the tests of what each may reach."""

from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.domain.ownership import SessionOwner

ACTIVITY = ActivityId.generate()
ANNA = SessionOwner(participant_id=ParticipantId.generate(), activity_id=ACTIVITY)
BERNAT = SessionOwner(participant_id=ParticipantId.generate(), activity_id=ACTIVITY)
STRANGERS = [BERNAT, None]
