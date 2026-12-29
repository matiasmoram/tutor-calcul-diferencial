"""A hint on the part under review: written for the student's work, checked, remembered, and charged once."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest

from core.access.domain.exceptions import AnswersSpentException
from core.mistakes.application import part_hint_giver as hint_giver_module
from core.mistakes.application.mistake_session_resumer import MistakeSessionResumer
from core.mistakes.application.part_hint_giver import PartHintGiver, PartHintGiverInput
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.exceptions import (
    GradingInProgressException,
    HintUnavailableException,
    InvalidAnnotationsException,
    MistakeLayoutMismatchException,
    MistakePartAlreadyGradedException,
    MistakePartOutOfOrderException,
    NoHintsLeftException,
    UnknownMistakePartException,
)
from core.mistakes.infra.llm_hint_writer import LLMHintWriter
from core.mistakes.infra.sqlmodel_repository import SQLModelMistakeSessionRepository
from core.mistakes.infra.unkept_hints import UnkeptHints
from core.shared.domain.ids import SessionId
from core.shared.llm.client import CallMeta, JsonObject, LLMError, LLMRequest, Stage
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.mistakes.builders import COURSE, FixedClock, parted
from tests.core.mistakes.session_wiring import Wiring
from tests.fakes.llm import ScriptedLLMClient, SlowLLM
from tests.owners import ANNA, BERNAT

MISTAKE = parted().mistakes[0]
ON_IT = Annotation(id="a1", fragment=MISTAKE.fragment, start=MISTAKE.start, end=MISTAKE.end, comment="surt de Heine")
NOW = FixedClock().now()
FIRST = "Què diu el resultat que anomenes, i en quin moment d'aquest pas es faria servir?"
SECOND = "Dona tu dos valors a $x$ i a $y$, i calcula a banda cada costat del que has marcat."
THIRD = "Escriu el terme que té un costat i no té l'altre, i mira quin signe pot tenir."


def says(hint: str, *giveaways: str) -> JsonObject:
    reading = "Cita un resultat que no hi té res a veure."
    return {"lectura": reading, "delaten": list(giveaways) or ["desigualtat girada"], "pista": hint}


def scripted(*answers: JsonObject | Exception) -> ScriptedLLMClient:
    return ScriptedLLMClient({Stage.MISTAKES_HINT: answers})


async def hints_on_reload(w: Wiring, sid: SessionId) -> dict[int, list[tuple[str, str]]]:
    resumed = await MistakeSessionResumer(COURSE, w.sessions, w.exercises, w.asked_hints).resume(sid, ANNA)
    return {part: [(h.message, h.text) for h in hints] for part, hints in resumed.hints.items()}


async def test_the_model_gets_the_students_work_and_the_error(session_provider: SQLModelSessionProvider) -> None:
    llm = scripted(says(FIRST))
    w = Wiring(session_provider, llm)
    given = await w.hint(await w.start("per_parts"), 2, ON_IT, message=" vaig bé? ")
    assert given.text == FIRST and given.live
    [request] = llm.requests[Stage.MISTAKES_HINT]
    assert '"surt de Heine"' in request.user and '"vaig bé?"' in request.user
    assert MISTAKE.explanation in request.user and "n'ha escrit una raó" in request.user
    assert request.context is None and "surt de Heine" not in request.system


async def test_with_nothing_marked_nor_written_the_hint_starts_from_the_stored_one(
    session_provider: SQLModelSessionProvider,
) -> None:
    llm = scripted(says(SECOND), says(SECOND))
    w = Wiring(session_provider, llm)
    sid = await w.start("per_parts")
    assert (await w.hint(sid, 2)).text == SECOND
    await w.hint(await w.start("per_parts"), 2, ON_IT)
    blank, marked = (r.user for r in llm.requests[Stage.MISTAKES_HINT])
    assert "Pista preparada" in blank and "No ha marcat res." in blank
    assert "Pista preparada" not in marked  # whoever has found the place is not helped to look for it


async def test_a_part_has_three_hints_kept_with_their_questions_and_charged_once(
    session_provider: SQLModelSessionProvider,
) -> None:
    llm = scripted(says(FIRST), says(SECOND), says(THIRD))
    w = Wiring(session_provider, llm)
    sid = await w.start("per_parts")
    for said in ("", "no ho veig", "encara no"):
        await w.hint(sid, 2, ON_IT, message=said)
    with pytest.raises(NoHintsLeftException) as e:
        await w.hint(sid, 2)
    assert e.value.error_code == 409
    assert await hints_on_reload(w, sid) == {2: [("", FIRST), ("no ho veig", SECOND), ("encara no", THIRD)]}
    assert (await w.asked_hints.of_session(sid))[0].marks == [ON_IT]
    assert f"1. {FIRST}\n2. {SECOND}" in llm.requests[Stage.MISTAKES_HINT][2].user

    llm.then(
        Stage.MISTAKES_GRADING,
        {
            "avaluacions": [{"anotacio": "a1", "error": "e1", "explicacio": "correcta", "feedback": ""}],
            "resum": "",
        },
    )
    assert (await w.parts.grade(sid, 2, [ON_IT], ANNA)).graded.grading.score == 85


async def test_a_draft_that_names_what_it_should_keep_is_not_shown(session_provider: SQLModelSessionProvider) -> None:
    llm = scripted(says("Mira el sandvitx.", "sandvitx"), says(FIRST, "sandvitx"))
    w = Wiring(session_provider, llm)
    assert (await w.hint(await w.start("per_parts"), 2, ON_IT)).text == FIRST
    assert "delata l'error: «sandvitx»" in llm.requests[Stage.MISTAKES_HINT][1].user


async def test_a_draft_that_cannot_be_shown_is_asked_again_with_the_reason(
    session_provider: SQLModelSessionProvider,
) -> None:
    llm = scripted(says("L'error és en el signe."), says(FIRST))
    w = Wiring(session_provider, llm)
    assert (await w.hint(await w.start("per_parts"), 2, ON_IT)).text == FIRST
    again = llm.requests[Stage.MISTAKES_HINT][1].user
    assert "L'error és en el signe." in again and "on és l'error" in again


@pytest.mark.parametrize(
    "answers",
    [
        [LLMError("down")],
        [says("L'error és en el signe.")] * 3,
        [{"lectura": "", "pista": ""}, {"lectura": ""}],
        [says(FIRST) | {"delaten": []}] * 3,
    ],
)
async def test_without_a_hint_to_show_the_student_gets_the_stored_one(
    session_provider: SQLModelSessionProvider, answers: list[JsonObject | Exception]
) -> None:
    w = Wiring(session_provider, scripted(*answers))
    sid = await w.start("per_parts")
    given = await w.hint(sid, 2, ON_IT)
    assert given.text == "pista 2" and not given.live
    assert await hints_on_reload(w, sid) == {2: [("", "pista 2")]}


async def test_a_model_that_takes_too_long_is_not_waited_for(
    session_provider: SQLModelSessionProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hint_giver_module, "HINT_DEADLINE_S", 0.05)
    w = Wiring(session_provider, SlowLLM({Stage.MISTAKES_HINT: [says(FIRST)]}, delay=30))
    assert (await w.hint(await w.start("per_parts"), 2, ON_IT)).text == "pista 2"


async def test_a_failure_after_the_stored_hint_costs_nothing(session_provider: SQLModelSessionProvider) -> None:
    w = Wiring(session_provider, scripted(LLMError("down"), LLMError("down"), says(FIRST)))
    sid = await w.start("per_parts")
    await w.hint(sid, 2, ON_IT)
    with pytest.raises(HintUnavailableException) as e:
        await w.hint(sid, 2, ON_IT)
    assert e.value.error_code == 503
    assert (await w.hint(sid, 2, ON_IT)).text == FIRST
    assert len(await w.asked_hints.of_session(sid)) == 2


async def test_only_the_part_under_review_has_hints(session_provider: SQLModelSessionProvider) -> None:
    w = Wiring(session_provider)
    sid = await w.start("per_parts")
    with pytest.raises(MistakePartOutOfOrderException):
        await w.hint(sid, 3)
    with pytest.raises(UnknownMistakePartException):
        await w.hint(sid, 1)
    await w.parts.grade(sid, 2, [], ANNA)
    with pytest.raises(MistakePartAlreadyGradedException):
        await w.hint(sid, 2)
    with pytest.raises(MistakeLayoutMismatchException):
        await w.hint(await w.start("sencer"), 2)
    assert (await w.sessions.get(sid)).hinted_parts == []


async def test_a_running_grading_blocks_the_hint_and_a_bad_mark_is_refused(
    session_provider: SQLModelSessionProvider,
) -> None:
    w = Wiring(session_provider)
    sid = await w.start("per_parts")
    with pytest.raises(InvalidAnnotationsException):
        await w.hint(sid, 2, ON_IT, ON_IT)
    assert await w.sessions.claim_part(sid, 2, NOW, 0.0)
    with pytest.raises(GradingInProgressException) as e:
        await w.hint(sid, 2)
    assert "corregint" not in e.value.message  # what is running may be another hint
    assert (await w.sessions.get(sid)).hinted_parts == []


async def test_a_part_cannot_be_handed_in_while_its_hint_is_being_written(
    session_provider: SQLModelSessionProvider,
) -> None:
    class HandsIn(ScriptedLLMClient):
        async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
            with pytest.raises(GradingInProgressException):
                await w.parts.grade(sid, 2, [ON_IT], ANNA)
            return await super().structured(stage, request)

    w = Wiring(session_provider, HandsIn({Stage.MISTAKES_HINT: [says(FIRST)]}))
    sid = await w.start("per_parts")
    assert (await w.hint(sid, 2, ON_IT)).text == FIRST
    assert (await w.parts.grade(sid, 2, [], ANNA)).graded.hint_used


async def test_a_hint_given_while_this_one_waited_for_its_turn_counts(
    session_provider: SQLModelSessionProvider,
) -> None:
    """Two tabs: the session is read, another hint is given, and then this one gets the claim."""

    class LateClaim(SQLModelMistakeSessionRepository):
        overtaken = False

        async def claim_part(self, session_id: SessionId, part: int, now: float, stale_before: float) -> bool:
            if not self.overtaken:
                self.overtaken = True
                await w.hint(session_id, part, ON_IT)
            return await super().claim_part(session_id, part, now, stale_before)

    llm = scripted(says(FIRST), says(SECOND))
    w = Wiring(session_provider, llm)
    sid = await w.start("per_parts")
    late = PartHintGiver(LateClaim(session_provider), w.exercises, w.asked_hints, LLMHintWriter(llm), FixedClock())
    given = await late.give(PartHintGiverInput(session_id=sid, part=2, marks=[ON_IT], requester=ANNA))
    assert [h.text for h in given] == [FIRST, SECOND]


async def test_where_the_hints_are_not_kept_a_part_has_the_stored_one_only(
    session_provider: SQLModelSessionProvider,
) -> None:
    """Without memory there would be no limit of hints, nor of the day."""
    llm = scripted(says(FIRST))
    w = Wiring(session_provider, llm)
    sid = await w.start("per_parts")
    asked = PartHintGiverInput(session_id=sid, part=2, marks=[ON_IT], requester=ANNA)
    giver = PartHintGiver(w.sessions, w.exercises, UnkeptHints(), LLMHintWriter(llm), FixedClock(), spent_day())
    [given] = await giver.give(asked)
    assert given.text == "pista 2" and llm.calls(Stage.MISTAKES_HINT) == 0
    with pytest.raises(NoHintsLeftException):
        await giver.give(asked)


async def test_a_session_hinted_before_the_hints_were_kept_shows_the_stored_one(
    session_provider: SQLModelSessionProvider,
) -> None:
    llm = scripted(says(FIRST))
    w = Wiring(session_provider, llm)
    sid = await w.start("per_parts")
    await w.sessions.add_hint(sid, 2, 1.0)
    assert await hints_on_reload(w, sid) == {2: [("", "pista 2")]}
    await w.hint(sid, 2, ON_IT)
    assert "1. pista 2" in llm.requests[Stage.MISTAKES_HINT][0].user  # it counts as the first one


@asynccontextmanager
async def spent_day() -> AsyncIterator[None]:
    raise AnswersSpentException(3, True, 60)
    yield


async def test_with_the_day_spent_the_stored_hint_comes_out_and_then_the_refusal(
    session_provider: SQLModelSessionProvider,
) -> None:
    llm = scripted(says(FIRST))
    w = Wiring(session_provider, llm)
    sid = await w.start("per_parts")
    giver = PartHintGiver(w.sessions, w.exercises, w.asked_hints, LLMHintWriter(llm), FixedClock(), spent_day())
    asked = PartHintGiverInput(session_id=sid, part=2, marks=[ON_IT], requester=ANNA)
    [given] = await giver.give(asked)
    assert given.text == "pista 2" and not given.live and llm.calls(Stage.MISTAKES_HINT) == 0

    giver = PartHintGiver(w.sessions, w.exercises, w.asked_hints, LLMHintWriter(llm), FixedClock(), spent_day())
    with pytest.raises(AnswersSpentException):
        await giver.give(asked)
    assert len(await w.asked_hints.of_session(sid)) == 1


async def test_a_use_is_held_until_the_live_hint_is_stored(session_provider: SQLModelSessionProvider) -> None:
    llm = scripted(says(FIRST), LLMError("down"))
    w = Wiring(session_provider, llm)
    sid = await w.start("per_parts")
    stored: list[int] = []

    @asynccontextmanager
    async def use() -> AsyncIterator[None]:
        yield
        stored.append(await w.asked_hints.live_since(ANNA.participant_id, 0.0))

    asked = PartHintGiverInput(session_id=sid, part=2, marks=[ON_IT], requester=ANNA)
    for _ in range(2):  # the second one is the stored hint, which is no use
        await PartHintGiver(w.sessions, w.exercises, w.asked_hints, LLMHintWriter(llm), FixedClock(), use()).give(asked)
    assert stored == [1, 1]
    assert await w.asked_hints.live_since(ANNA.participant_id, NOW + 1) == 0
    assert await w.asked_hints.live_since(None, 0.0) == await w.asked_hints.live_since(BERNAT.participant_id, 0.0) == 0
