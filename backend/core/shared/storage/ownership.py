"""The columns `participant_id` and `activity_id` of a session table, both null for an anonymous session."""

from typing import TypedDict

from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.domain.ownership import SessionOwner


class OwnerColumns(TypedDict):
    participant_id: str | None
    activity_id: str | None


def owner_columns(owner: SessionOwner | None) -> OwnerColumns:
    if owner is None:
        return {"participant_id": None, "activity_id": None}
    return {"participant_id": owner.participant_id, "activity_id": owner.activity_id}


def stored_owner(participant_id: str | None, activity_id: str | None) -> SessionOwner | None:
    if participant_id is None or activity_id is None:
        return None
    return SessionOwner(participant_id=ParticipantId(participant_id), activity_id=ActivityId(activity_id))
