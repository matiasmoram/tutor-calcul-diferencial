"""A Troba l'error session, whole or per parts, belongs to whoever opened it: to anyone else it does not exist."""

import pytest

from core.mistakes.domain.exceptions import MistakeSessionNotFoundException
from core.shared.domain.ownership import SessionOwner
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.mistakes.session_wiring import Wiring
from tests.owners import ANNA, STRANGERS


@pytest.fixture
def w(session_provider: SQLModelSessionProvider) -> Wiring:
    return Wiring(session_provider)


async def test_a_started_session_is_stored_with_its_owner(w: Wiring) -> None:
    assert (await w.sessions.get(await w.start("sencer"))).owner == ANNA
    assert (await w.sessions.get(await w.start("per_parts"))).owner == ANNA
    assert (await w.sessions.get(await w.start("sencer", None))).owner is None


async def test_the_owner_grades_a_whole_document_and_a_part(w: Wiring) -> None:
    assert (await w.whole.grade(await w.start("sencer"), [], ANNA)).grading is not None
    sid = await w.start("per_parts")
    assert (await w.hints.reveal(sid, 2, ANNA)).hint == "pista 2"
    assert (await w.parts.grade(sid, 2, [], ANNA)).graded.part == 2


@pytest.mark.parametrize("stranger", STRANGERS)
async def test_a_stranger_cannot_grade_a_whole_document(w: Wiring, stranger: SessionOwner | None) -> None:
    sid = await w.start("sencer")
    with pytest.raises(MistakeSessionNotFoundException):
        await w.whole.grade(sid, [], stranger)
    assert (await w.sessions.get(sid)).grading is None


@pytest.mark.parametrize("stranger", STRANGERS)
async def test_a_stranger_gets_no_hint_and_no_grading_of_a_part(w: Wiring, stranger: SessionOwner | None) -> None:
    sid = await w.start("per_parts")
    with pytest.raises(MistakeSessionNotFoundException):
        await w.hints.reveal(sid, 2, stranger)
    with pytest.raises(MistakeSessionNotFoundException):
        await w.parts.grade(sid, 2, [], stranger)
    stored = await w.sessions.get(sid)
    assert not stored.hinted_parts and not stored.part_gradings


async def test_a_stranger_does_not_read_a_grading_already_made(w: Wiring) -> None:
    sid = await w.start("sencer")
    await w.whole.grade(sid, [], ANNA)
    with pytest.raises(MistakeSessionNotFoundException):
        await w.whole.grade(sid, [], None)
