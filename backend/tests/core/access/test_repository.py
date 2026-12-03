import asyncio

from core.access.domain.entities.access import Access
from core.access.domain.entities.activity import Activity
from core.access.domain.entities.participant import Participant
from core.access.domain.values.access_token import AccessToken
from core.access.infra.sqlmodel_repository import (
    SQLModelAccessRepository,
    SQLModelActivityRepository,
    SQLModelLaunchNonceRepository,
    SQLModelParticipantRepository,
)
from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.access.builders import NOW


async def test_a_participant_keeps_its_identity_between_launches(session_provider: SQLModelSessionProvider) -> None:
    participants = SQLModelParticipantRepository(session_provider)
    first = await participants.known_as(Participant.enrol("atenea", "4821", NOW))
    again = await participants.known_as(Participant.enrol("atenea", "4821", NOW + 5))
    assert again == first and first.created_at == NOW


async def test_the_same_user_number_in_two_platforms_is_two_people(session_provider: SQLModelSessionProvider) -> None:
    participants = SQLModelParticipantRepository(session_provider)
    one = await participants.known_as(Participant.enrol("atenea", "4821", NOW))
    other = await participants.known_as(Participant.enrol("un altre campus", "4821", NOW))
    assert one.id != other.id


async def test_two_first_launches_at_once_make_one_participant(session_provider: SQLModelSessionProvider) -> None:
    participants = SQLModelParticipantRepository(session_provider)
    found = await asyncio.gather(
        *(participants.known_as(Participant.enrol("atenea", "4821", NOW + i)) for i in range(5))
    )
    assert len({p.id for p in found}) == 1


async def test_an_activity_keeps_its_identity_and_takes_its_new_title(
    session_provider: SQLModelSessionProvider,
) -> None:
    activities = SQLModelActivityRepository(session_provider)
    first = await activities.known_as(Activity.open("atenea", "90210", "771", "Tutor", NOW))
    again = await activities.known_as(Activity.open("atenea", "90210", "772", "Tutor (grup 2)", NOW + 5))
    assert again.id == first.id and (again.title, again.context_id) == ("Tutor (grup 2)", "772")
    assert await activities.get(first.id) == again
    assert await activities.get(ActivityId.generate()) is None


async def _known(provider: SQLModelSessionProvider) -> tuple[ParticipantId, ActivityId]:
    participant = await SQLModelParticipantRepository(provider).known_as(Participant.enrol("atenea", "4821", NOW))
    activity = await SQLModelActivityRepository(provider).known_as(
        Activity.open("atenea", "90210", "771", "Tutor", NOW)
    )
    return participant.id, activity.id


async def test_an_access_is_found_by_the_digest_of_its_token(session_provider: SQLModelSessionProvider) -> None:
    accesses = SQLModelAccessRepository(session_provider)
    token = AccessToken.generate()
    access = Access.grant(token, *await _known(session_provider), "professor", NOW)
    await accesses.add(access)
    assert await accesses.find(token.digest()) == access
    assert await accesses.find(AccessToken.generate().digest()) is None


async def test_ended_accesses_are_forgotten(session_provider: SQLModelSessionProvider) -> None:
    accesses = SQLModelAccessRepository(session_provider)
    old, new = AccessToken.generate(), AccessToken.generate()
    ended = Access.grant(old, *await _known(session_provider), "student", NOW)
    await accesses.add(ended)
    await accesses.add(Access.grant(new, ended.participant_id, ended.activity_id, "student", NOW + 60))
    await accesses.forget_ended(ended.expires_at)
    assert await accesses.find(old.digest()) is None and await accesses.find(new.digest()) is not None


async def test_a_nonce_is_used_once(session_provider: SQLModelSessionProvider) -> None:
    nonces = SQLModelLaunchNonceRepository(session_provider)
    assert await nonces.use("n-1", NOW, NOW - 300)
    assert not await nonces.use("n-1", NOW + 1, NOW - 299)
    assert await nonces.use("n-2", NOW + 1, NOW - 299)


async def test_a_nonce_used_by_two_launches_at_once_lets_one_in(session_provider: SQLModelSessionProvider) -> None:
    nonces = SQLModelLaunchNonceRepository(session_provider)
    used = await asyncio.gather(*(nonces.use("n-1", NOW, NOW - 300) for _ in range(5)))
    assert used.count(True) == 1


async def test_old_nonces_are_dropped(session_provider: SQLModelSessionProvider) -> None:
    nonces = SQLModelLaunchNonceRepository(session_provider)
    await nonces.use("n-1", NOW, NOW - 300)
    assert await nonces.use("n-1", NOW + 1000, NOW + 700)
