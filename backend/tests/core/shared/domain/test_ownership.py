from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.domain.ownership import OwnedSession, SessionOwner

ANNA = SessionOwner(participant_id=ParticipantId.generate(), activity_id=ActivityId.generate())


def test_a_session_is_its_owners_and_nobody_elses() -> None:
    session = OwnedSession(owner=ANNA)
    other = SessionOwner(participant_id=ParticipantId.generate(), activity_id=ANNA.activity_id)
    assert session.belongs_to(ANNA)
    assert not session.belongs_to(other) and not session.belongs_to(None)


def test_the_same_person_in_another_activity_does_not_reach_it() -> None:
    elsewhere = SessionOwner(participant_id=ANNA.participant_id, activity_id=ActivityId.generate())
    assert not OwnedSession(owner=ANNA).belongs_to(elsewhere)


def test_an_anonymous_session_is_reached_anonymously_only() -> None:
    assert OwnedSession().belongs_to(None) and not OwnedSession().belongs_to(ANNA)
