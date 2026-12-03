"""A tutor session belongs to whoever opened it: to anyone else it does not exist."""

import pytest

from core.shared.domain.ownership import SessionOwner
from core.shared.llm.client import Stage
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.application.photo_transcriber import PhotoTranscriberInput
from core.tutoring.application.turn_handler import TurnHandlerInput
from core.tutoring.domain.exceptions import TutorSessionNotFoundException
from core.tutoring.domain.values.photo import Photo
from tests.core.tutoring.builders import EX4C, OK, diagnosis_json, tutoring
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ANNA, STRANGERS


def _turn() -> ScriptedLLMClient:
    return ScriptedLLMClient(
        {Stage.DIAGNOSIS: [diagnosis_json()], Stage.REPLY: [{"text": "Què has provat?"}], Stage.GUARD: [OK]}
    )


async def test_a_started_session_is_stored_with_its_owner(session_provider: SQLModelSessionProvider) -> None:
    t = tutoring(_turn(), session_provider)
    started = await t.starter.start(EX4C.id, ANNA)
    assert (await t.sessions.get(started.session.id)).owner == ANNA
    anonymous = await t.starter.start(EX4C.id)
    assert (await t.sessions.get(anonymous.session.id)).owner is None


async def test_the_owner_goes_on_with_the_session(session_provider: SQLModelSessionProvider) -> None:
    t = tutoring(_turn(), session_provider)
    sid = (await t.starter.start(EX4C.id, ANNA)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola", requester=ANNA))
    assert out.message == "Què has provat?" and (await t.sessions.get(sid)).owner == ANNA


@pytest.mark.parametrize("stranger", STRANGERS)
async def test_a_strangers_message_is_refused_before_any_model_and_takes_no_turn(
    session_provider: SQLModelSessionProvider, stranger: SessionOwner | None
) -> None:
    llm = _turn()
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id, ANNA)).session.id
    with pytest.raises(TutorSessionNotFoundException):
        await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola", requester=stranger))
    assert llm.calls(Stage.DIAGNOSIS) == 0
    assert await t.sessions.claim_turn(sid, now=1.0, stale_before=0.0)  # nobody holds the owner's turn


@pytest.mark.parametrize("stranger", STRANGERS)
async def test_a_strangers_photo_is_refused_before_any_model(
    session_provider: SQLModelSessionProvider, stranger: SessionOwner | None
) -> None:
    llm = _turn()
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id, ANNA)).session.id
    photo = Photo(data=b"\x89PNG", media_type="image/png")
    with pytest.raises(TutorSessionNotFoundException):
        await t.transcriber.transcribe(PhotoTranscriberInput(session_id=sid, photo=photo, requester=stranger))
    assert llm.calls(Stage.TRANSCRIPTION) == 0
