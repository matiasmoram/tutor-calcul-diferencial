"""A professor's key to read the record of their activity from outside the browser: one at a time, for a while, and
good for nothing else."""

import asyncio

import pytest

from core.access.application.export_key_issuer import ExportKeyIssuer
from core.access.application.export_key_resolver import ExportKeyResolver
from core.access.domain.entities.access import Access
from core.access.domain.entities.activity import Activity
from core.access.domain.entities.export_key import EXPORT_KEY_LIFETIME_S
from core.access.domain.entities.participant import Participant
from core.access.domain.exceptions import ExportKeyEndedException, ProfessorsOnlyException
from core.access.domain.values.access_token import AccessToken
from core.access.domain.values.export_token import EXPORT_PREFIX, ExportToken
from core.access.domain.values.role import Role
from core.access.infra.sqlmodel_repository import (
    SQLModelActivityRepository,
    SQLModelExportKeyRepository,
    SQLModelParticipantRepository,
)
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.access.builders import NOW, FixedClock


class _Keys:
    def __init__(self, provider: SQLModelSessionProvider) -> None:
        self.provider = provider
        self.clock = FixedClock()
        self.repository = SQLModelExportKeyRepository(provider)
        self.issuer = ExportKeyIssuer(self.repository, self.clock)
        self.resolver = ExportKeyResolver(self.repository, self.clock)

    async def access(self, user: str = "prof", link: str = "90210", role: Role = "professor") -> Access:
        participant = await SQLModelParticipantRepository(self.provider).known_as(
            Participant.enrol("atenea", user, NOW)
        )
        activity = await SQLModelActivityRepository(self.provider).known_as(
            Activity.open("atenea", link, "771", "Tutor", NOW)
        )
        return Access.grant(AccessToken.generate(), participant.id, activity.id, role, NOW)


@pytest.fixture
def keys(session_provider: SQLModelSessionProvider) -> _Keys:
    return _Keys(session_provider)


def test_a_review_token_is_told_apart_from_an_access_token() -> None:
    assert ExportToken.generate().startswith("exp.")
    for other in (AccessToken.generate(), "", "exp.", "exp.curt", "exp." + "x" * 44):
        with pytest.raises(ValueError):
            ExportToken(other)
    with pytest.raises(ValueError):
        AccessToken(ExportToken.generate())


def test_no_access_token_can_look_like_a_key() -> None:
    """Their alphabets differ: a professor's browser is never taken for their program."""
    with pytest.raises(ValueError):
        AccessToken((EXPORT_PREFIX + "A" * 43)[:43])


async def test_two_keys_asked_for_at_once_leave_the_last_one(keys: _Keys) -> None:
    access = await keys.access()
    issued = await asyncio.gather(*(keys.issuer.issue(access) for _ in range(4)))
    working = 0
    for one in issued:
        try:
            await keys.resolver.resolve(one.token)
            working += 1
        except ExportKeyEndedException:
            pass
    assert working == 1


async def test_a_professor_gets_a_key_to_their_activity(keys: _Keys) -> None:
    access = await keys.access()
    issued = await keys.issuer.issue(access)
    key = await keys.resolver.resolve(issued.token)
    assert key.activity_id == access.activity_id and key.expires_at == NOW + EXPORT_KEY_LIFETIME_S
    assert issued.token not in key.model_dump_json()


async def test_a_student_gets_none(keys: _Keys) -> None:
    with pytest.raises(ProfessorsOnlyException):
        await keys.issuer.issue(await keys.access(role="student"))


async def test_a_new_key_replaces_the_professors_previous_one_in_that_activity_only(keys: _Keys) -> None:
    here = await keys.access()
    first = await keys.issuer.issue(here)
    elsewhere = await keys.issuer.issue(await keys.access(link="90211"))
    colleague = await keys.issuer.issue(await keys.access(user="another professor"))
    second = await keys.issuer.issue(here)
    with pytest.raises(ExportKeyEndedException):
        await keys.resolver.resolve(first.token)
    for valid in (second, elsewhere, colleague):
        assert await keys.resolver.resolve(valid.token)


async def test_a_professor_revokes_their_key(keys: _Keys) -> None:
    access = await keys.access()
    issued = await keys.issuer.issue(access)
    await keys.issuer.revoke(access)
    with pytest.raises(ExportKeyEndedException):
        await keys.resolver.resolve(issued.token)
    await keys.issuer.revoke(access)  # nothing to revoke is no failure


async def test_a_key_ends(keys: _Keys) -> None:
    issued = await keys.issuer.issue(await keys.access())
    keys.clock.time += EXPORT_KEY_LIFETIME_S
    with pytest.raises(ExportKeyEndedException):
        await keys.resolver.resolve(issued.token)


@pytest.mark.parametrize("token", ["", "exp.", "exp." + "A" * 43, "A" * 43])
async def test_an_unknown_or_malformed_key_opens_nothing(keys: _Keys, token: str) -> None:
    with pytest.raises(ExportKeyEndedException):
        await keys.resolver.resolve(token)


async def test_keys_that_ended_are_forgotten_when_another_is_issued(keys: _Keys) -> None:
    old = await keys.issuer.issue(await keys.access(user="gone"))
    keys.clock.time += EXPORT_KEY_LIFETIME_S
    await keys.issuer.issue(await keys.access())
    assert await keys.repository.find(old.key.token_digest) is None
