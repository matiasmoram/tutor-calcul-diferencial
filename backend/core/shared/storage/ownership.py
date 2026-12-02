"""The columns `participant_id` and `activity_id` of a session table, both null for an anonymous session."""

from typing import TypedDict

from sqlalchemy import CheckConstraint

from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.domain.ownership import SessionOwner


class OwnerColumns(TypedDict):
    participant_id: str | None
    activity_id: str | None


def owner_check(table: str) -> CheckConstraint:
    """Both columns or none: half an owner would be nobody, whose sessions anyone reaches."""
    return CheckConstraint("(participant_id IS NULL) = (activity_id IS NULL)", name=f"ck_{table}_owner")


def owner_columns(owner: SessionOwner | None) -> OwnerColumns:
    if owner is None:
        return {"participant_id": None, "activity_id": None}
    return {"participant_id": owner.participant_id, "activity_id": owner.activity_id}


def stored_owner(participant_id: str | None, activity_id: str | None) -> SessionOwner | None:
    if participant_id is None and activity_id is None:
        return None
    if participant_id is None or activity_id is None:
        raise ValueError("a session with half an owner")
    return SessionOwner(participant_id=ParticipantId(participant_id), activity_id=ActivityId(activity_id))
