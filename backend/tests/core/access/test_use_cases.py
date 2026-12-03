"""A launch becomes an access, and an access token is resolved back to it, on the real database and signature."""

import pytest

from core.access.application.access_ender import AccessEnder
from core.access.application.access_resolver import AccessResolver
from core.access.application.export_key_issuer import ExportKeyIssuer
from core.access.application.launch_receiver import GrantedAccess, LaunchReceiver
from core.access.domain.entities.access import ACCESS_LIFETIME_S
from core.access.domain.exceptions import AccessEndedException, LaunchRejectedException
from core.access.domain.services.launch_rules import LAUNCH_WINDOW_S
from core.access.domain.values.launch_request import LaunchRequest
from core.access.infra.oauth1_launch_authenticator import OAuth1LaunchAuthenticator
from core.access.infra.sqlmodel_repository import (
    SQLModelAccessRepository,
    SQLModelActivityRepository,
    SQLModelExportKeyRepository,
    SQLModelLaunchNonceRepository,
    SQLModelParticipantRepository,
)
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.access.builders import CONSUMER_KEY, SECRET, FixedClock, launch_request


class _Tool:
    def __init__(self, sessions: SQLModelSessionProvider) -> None:
        self.clock = FixedClock()
        self.accesses = SQLModelAccessRepository(sessions)
        self.keys = SQLModelExportKeyRepository(sessions)
        self.receiver = LaunchReceiver(
            OAuth1LaunchAuthenticator(CONSUMER_KEY, [SECRET]),
            SQLModelParticipantRepository(sessions),
            SQLModelActivityRepository(sessions),
            self.accesses,
            SQLModelLaunchNonceRepository(sessions),
            self.keys,
            self.clock,
        )
        self.resolver = AccessResolver(self.accesses, SQLModelActivityRepository(sessions), self.clock)

    async def launch(self, **changes: str | None) -> GrantedAccess:
        return await self.receiver.receive(launch_request(**changes))


@pytest.fixture
def tool(session_provider: SQLModelSessionProvider) -> _Tool:
    return _Tool(session_provider)


async def test_a_launch_opens_an_access_that_its_token_resolves_to(tool: _Tool) -> None:
    granted = await tool.launch()
    entered = await tool.resolver.resolve(granted.token)
    assert entered.access == granted.access and entered.access.role == "student"
    assert entered.activity.title == "Tutor de Càlcul Diferencial"


async def test_a_student_who_comes_back_is_the_same_participant_in_the_same_activity(tool: _Tool) -> None:
    first, again = await tool.launch(), await tool.launch(oauth_nonce="n-2")
    assert first.token != again.token
    assert first.access.participant_id == again.access.participant_id
    assert first.access.activity_id == again.access.activity_id


async def test_the_same_person_in_two_activities_has_one_access_in_each(tool: _Tool) -> None:
    one, other = await tool.launch(), await tool.launch(oauth_nonce="n-2", resource_link_id="90211")
    assert one.access.participant_id == other.access.participant_id
    assert one.access.activity_id != other.access.activity_id


async def test_a_teacher_enters_as_a_professor_only_where_they_teach(tool: _Tool) -> None:
    teaching = await tool.launch(roles="Instructor")
    attending = await tool.launch(oauth_nonce="n-2", resource_link_id="90211", roles="Learner")
    assert (teaching.access.role, attending.access.role) == ("professor", "student")


async def test_whoever_comes_back_no_longer_a_professor_loses_their_export_key(tool: _Tool) -> None:
    """Removed from teaching the course, their program must not go on reading it."""
    teaching = await tool.launch(roles="Instructor")
    issued = await ExportKeyIssuer(tool.keys, tool.clock).issue(teaching.access)
    elsewhere = await tool.launch(oauth_nonce="n-2", resource_link_id="90211", roles="Learner")
    assert await tool.keys.find(issued.key.token_digest) is not None  # another activity says nothing of this one
    await tool.launch(oauth_nonce="n-3", roles="Learner")
    assert await tool.keys.find(issued.key.token_digest) is None
    assert elsewhere.access.role == "student"


async def test_a_launch_sent_twice_is_let_in_once(tool: _Tool) -> None:
    await tool.launch()
    with pytest.raises(LaunchRejectedException, match="verificar") as e:
        await tool.launch()
    assert "nonce" in e.value.reason


async def test_a_replay_after_the_nonce_is_forgotten_is_too_old_anyway(tool: _Tool) -> None:
    await tool.launch()
    tool.clock.time += LAUNCH_WINDOW_S + 1
    with pytest.raises(LaunchRejectedException):
        await tool.launch()


async def test_a_forged_launch_is_rejected_and_does_not_spend_the_nonce_of_the_real_one(tool: _Tool) -> None:
    real = launch_request()
    forged = LaunchRequest(url=real.url, fields=[(k, "Instructor" if k == "roles" else v) for k, v in real.fields])
    with pytest.raises(LaunchRejectedException):
        await tool.receiver.receive(forged)
    assert (await tool.receiver.receive(real)).access.role == "student"


async def test_a_launch_without_a_nonce_is_rejected(tool: _Tool) -> None:
    with pytest.raises(LaunchRejectedException):
        await tool.launch(oauth_nonce=None)


async def test_every_rejection_reads_the_same_outside(tool: _Tool) -> None:
    messages = set()
    for changes in ({"oauth_timestamp": "1"}, {"user_id": ""}, {"oauth_consumer_key": "x"}):
        with pytest.raises(LaunchRejectedException) as e:
            await tool.launch(**changes)
        messages.add((e.value.message, e.value.error_code))
    assert len(messages) == 1


async def test_whoever_leaves_ends_their_access_and_no_other(tool: _Tool) -> None:
    here, other_tab = await tool.launch(), await tool.launch(oauth_nonce="n-2")
    await AccessEnder(tool.accesses).end(here.access)
    with pytest.raises(AccessEndedException):
        await tool.resolver.resolve(here.token)
    assert await tool.resolver.resolve(other_tab.token)


async def test_an_access_ends_and_its_token_stops_working(tool: _Tool) -> None:
    granted = await tool.launch()
    tool.clock.time += ACCESS_LIFETIME_S
    with pytest.raises(AccessEndedException):
        await tool.resolver.resolve(granted.token)


@pytest.mark.parametrize("token", ["", "inventat", "A" * 43])
async def test_an_unknown_or_malformed_token_resolves_to_nothing(tool: _Tool, token: str) -> None:
    with pytest.raises(AccessEndedException):
        await tool.resolver.resolve(token)


async def test_a_launch_cleans_up_the_accesses_that_ended(tool: _Tool) -> None:
    granted = await tool.launch()
    tool.clock.time += ACCESS_LIFETIME_S
    await tool.launch(oauth_nonce="n-2", oauth_timestamp=str(int(tool.clock.time)))
    assert await tool.accesses.find(granted.access.token_digest) is None
