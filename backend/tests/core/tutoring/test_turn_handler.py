"""One tutor turn end to end over the scripted LLM and a real database."""

import asyncio
import threading
from collections.abc import Sequence

import pytest

from core.shared.domain.clock import SystemClock
from core.shared.domain.ids import SessionId
from core.shared.llm.call_scope import current_scope
from core.shared.llm.client import CallMeta, JsonObject, LLMError, LLMProviderError, LLMRequest, Stage
from core.shared.llm.infra.logged_client import LoggedLLMClient
from core.shared.llm_calls.infra.sqlmodel_repository import SQLModelLLMCallRepository
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.application import turn_handler
from core.tutoring.application.turn_handler import GUARD_TIMEOUT_PROBLEM, TurnHandler, TurnHandlerInput, TurnResult
from core.tutoring.domain.exceptions import (
    ConcurrentTurnException,
    ModelOutputException,
    TurnTimeoutException,
    TutorSessionNotFoundException,
)
from core.tutoring.domain.services.guard import deterministic_check, tolerable
from core.tutoring.domain.values.guard_verdict import GuardVerdict
from core.tutoring.domain.values.plan import Plan
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.infra.llm_diagnoser import LLMDiagnoser
from core.tutoring.infra.llm_reply_judge import LLMReplyJudge
from core.tutoring.infra.llm_reply_writer import LLMReplyWriter
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository
from tests.core.tutoring.builders import COURSE, EX4C, OK, diagnosis_json, tutoring
from tests.fakes.llm import ScriptedLLMClient


def _users(llm: ScriptedLLMClient, stage: Stage) -> list[str]:
    return [r.user for r in llm.requests[stage]]


async def test_retries_after_rejection_and_the_writer_never_sees_the_solution(
    session_provider: SQLModelSessionProvider,
) -> None:
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(steps={"candidat": "completat"}, nivell_desorientacio="en_cami")],
            Stage.REPLY: [
                {"text": r"El límit és 0 perquè $\le |x|$. Ho veus?"},  # leaks, rejected by regex
                {"text": "Bona feina amb els camins. Com podries fitar el quocient per una cosa que tendeixi a 0?"},
            ],
            Stage.GUARD: [OK],
        }
    )
    t = tutoring(llm, session_provider)
    started = await t.starter.start(EX4C.id)
    out = await t.turns.handle(TurnHandlerInput(session_id=started.session.id, text="He provat y=kx i y=kx^2 i dona 0"))
    assert out.message.startswith("Bona feina")
    trace = out.trace.model_dump()
    assert len(trace["intents"]) == 2 and trace["intents"][0]["determinista"]
    assert not trace["fallback"]
    writer_inputs = _users(llm, Stage.REPLY)
    for u in writer_inputs:
        assert EX4C.step("acotar").detail not in u
        assert "RESULTAT CORRECTE" not in u
    assert "REBUTJAT" in writer_inputs[1]
    stored = await t.sessions.get(started.session.id)
    assert [m.role for m in stored.history] == ["alumne", "tutor"] and stored.version == 1


async def test_falls_back_when_every_draft_is_rejected(session_provider: SQLModelSessionProvider) -> None:
    bad: JsonObject = {"veredicte": "rebutjat", "infraccions": ["revela_pas_futur"], "explicacio": "avança la fita"}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(errors_detectats=["camins_com_a_prova"])],
            Stage.REPLY: [{"text": "Pensa-hi, d'acord?"}] * 3,
            Stage.GUARD: [bad] * 3,
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="dona 0 per tots els camins, per tant és 0"))
    assert out.trace.fallback and out.references == []
    assert out.message == EX4C.mistake("camins_com_a_prova").question


SOLVED_SAYS_THE_DIAGNOSIS = diagnosis_json(
    steps=dict.fromkeys(EX4C.step_ids, "completat"),
    intencio="mostra_treball",
    resultat_proposat="correcte",
    resultat_justificat=True,
)
REFUTED: JsonObject = {
    "veredicte": "rebutjat",
    "infraccions": ["diagnostic_equivocat"],
    "explicacio": "no ha fet la fita",
}
CONGRATULATION: JsonObject = {"text": "Molt bé, ja ho tens!"}


async def test_a_refuted_closing_leaves_nothing_of_the_diagnosis(session_provider: SQLModelSessionProvider) -> None:
    """The steps the mistaken diagnosis gave for done would open the result on the next «no ho sé»."""
    lost = diagnosis_json(intencio="demana_pista", nivell_desorientacio="encallat")
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [SOLVED_SAYS_THE_DIAGNOSIS, lost],
            Stage.REPLY: [CONGRATULATION, {"text": "Com ho redactaries tot?"}, {"text": "Què has provat?"}],
            Stage.GUARD: [REFUTED, OK, OK],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="crec que és fàcil i dona 0"))
    # Refuted, the plan changes at once: another congratulation is not even written.
    assert out.message == "Com ho redactaries tot?" and out.trace.plan.action == "demanar_justificacio"
    assert "RESULTAT" not in out.trace.allowed_content and not out.trace.plan.may_state_result
    state = (await t.sessions.get(sid)).state
    assert state.completed == [] and not state.closed and not state.result_given and not state.result_confirmed
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="no ho sé"))
    assert out.trace.plan.action == "pista" and not out.trace.plan.may_state_result
    assert not (await t.sessions.get(sid)).state.closed


async def test_asked_for_the_argument_already_a_refuted_closing_gets_a_hint(
    session_provider: SQLModelSessionProvider,
) -> None:
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [SOLVED_SAYS_THE_DIAGNOSIS] * 2,
            Stage.REPLY: [CONGRATULATION, {"text": "Com ho redactaries tot?"}, CONGRATULATION, {"text": "I la fita?"}],
            Stage.GUARD: [REFUTED, OK, REFUTED, OK],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    actions = [
        (await t.turns.handle(TurnHandlerInput(session_id=sid, text=text))).trace.plan.action
        for text in ("dona 0", "dona 0 i prou")
    ]
    assert actions == ["demanar_justificacio", "pista"]


async def test_with_every_step_done_a_refuted_closing_never_shows_the_conclusion(
    session_provider: SQLModelSessionProvider,
) -> None:
    # Each step needs words of its own that the student wrote.
    own_words = {s: f"{'abc'[i]} " * 9 for i, s in enumerate(EX4C.step_ids)}
    work = ". ".join(own_words.values())
    steps = [{"pas": s, "estat": "completat", "cita": words} for s, words in own_words.items()]
    done = diagnosis_json(estat_passos=steps, intencio="mostra_treball", nivell_desorientacio="en_cami")
    stuck = diagnosis_json(
        estat_passos=steps, intencio="proposa_resultat", resultat_proposat="correcte", resultat_justificat=True
    )
    asks: JsonObject = {"text": "Com ho redactaries tot?"}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [done, stuck, stuck],
            Stage.REPLY: [{"text": "Com ho conclouries?"}, CONGRATULATION, asks, CONGRATULATION, asks],
            Stage.GUARD: [OK, REFUTED, OK, REFUTED, OK],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    actions = [
        (await t.turns.handle(TurnHandlerInput(session_id=sid, text=text))).trace.plan.action
        for text in (work, "dona 0", "dona 0 i prou")
    ]
    assert actions == ["demanar_conclusio", "demanar_justificacio", "demanar_justificacio"]
    assert not (await t.sessions.get(sid)).state.closed


async def test_a_closing_no_draft_was_approved_for_does_not_close(session_provider: SQLModelSessionProvider) -> None:
    """With the guard out of order the student who did solve it waits for the next turn, and is told nothing."""
    unavailable: JsonObject = {"veredicte": "potser"}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [SOLVED_SAYS_THE_DIAGNOSIS] * 2,
            Stage.REPLY: [CONGRATULATION] * 3 + [{"text": "Com ho redactaries tot?"}] * 3 + [CONGRATULATION],
            Stage.GUARD: [unavailable] * 6 + [OK],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="crec que és fàcil i dona això"))
    assert out.trace.fallback and out.trace.plan.action == "demanar_justificacio"
    assert not out.trace.plan.may_state_result and "Molt bé" not in out.message and out.message.endswith("?")
    stored = await t.sessions.get(sid)
    assert not stored.state.closed and not stored.state.result_confirmed and stored.state.completed == []
    # Once the guard agrees, the same student can close it.
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="ara sí: ho acoto i dona 0"))
    assert out.trace.plan.action == "tancar" and (await t.sessions.get(sid)).state.closed


async def test_the_guard_checks_a_closing_against_the_conversation(session_provider: SQLModelSessionProvider) -> None:
    solved = diagnosis_json(intencio="mostra_treball", resultat_proposat="correcte", resultat_justificat=True)
    ok: JsonObject = {"veredicte": "ok", "infraccions": [], "explicacio": ""}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(), solved],
            Stage.REPLY: [{"text": "Què has provat?"}, {"text": "Molt bé!"}],
            Stage.GUARD: [ok, ok],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    for text in ("hola", "ho acoto i dona 0"):
        await t.turns.handle(TurnHandlerInput(session_id=sid, text=text))
    hint, closing = _users(llm, Stage.GUARD)
    assert "diagnostic_equivocat" not in hint and "diagnostic_equivocat" in closing


async def test_guard_verdict_inconsistency_is_fail_closed(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json()],
            Stage.REPLY: [{"text": "Què has provat?"}] * 3,
            Stage.GUARD: [{"veredicte": "ok", "infraccions": ["revela_resultat"], "explicacio": ""}] * 3,
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    assert (await t.turns.handle(TurnHandlerInput(session_id=sid, text="no sé què fer"))).trace.fallback


async def test_an_unavailable_guard_or_writer_fails_closed(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json()],
            Stage.REPLY: [LLMError("reply: truncated"), {"text": "   "}, {"text": "Què has provat?"}],
            Stage.GUARD: [{"veredicte": "potser"}],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="no sé què fer"))
    attempts = out.trace.model_dump()["intents"]
    assert attempts[0] == {"missatge": None, "error": "reply: truncated"}
    assert attempts[1] == {"missatge": None, "error": "resposta: empty message"}
    assert attempts[2]["llm"]["veredicte"] == "rebutjat"
    assert attempts[2]["llm"]["explicacio"].startswith("guardià no disponible:")
    assert out.trace.fallback
    # Every call that answered is accounted for, even when its answer was unusable.
    assert [c.stage for c in out.trace.calls] == ["diagnosis", "reply", "reply", "guard"]


async def test_turn_is_atomic_on_any_failure(session_provider: SQLModelSessionProvider) -> None:
    """An exception in any stage leaves the stored session exactly as before."""
    llm = ScriptedLLMClient({Stage.DIAGNOSIS: [diagnosis_json()], Stage.REPLY: [LLMProviderError("rate limited", 429)]})
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    with pytest.raises(LLMProviderError):
        await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola"))
    stored = await t.sessions.get(sid)
    assert stored.history == [] and stored.state == SessionState() and stored.version == 0
    assert await t.sessions.turns(sid) == []


async def test_a_failed_diagnosis_does_not_record_the_turn(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient({Stage.DIAGNOSIS: [LLMError("diagnosis: invalid JSON from the model")]})
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    with pytest.raises(ModelOutputException) as e:
        await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola"))
    assert e.value.error_code == 502 and "JSON" not in e.value.message
    assert str(e.value) == "La diagnosi ha fallat: diagnosis: invalid JSON from the model"
    stored = await t.sessions.get(sid)
    assert stored.history == [] and stored.state.turns == 0


NUANCE, SERIOUS = ["excedeix_nivell_pista"], ["revela_resultat"]


async def _turn_with_verdicts(
    session_provider: SQLModelSessionProvider, verdicts: list[list[str]], **diagnosed: object
) -> TurnResult:
    """One turn whose drafts («Primer?», «Segon?», «Tercer?») get these violations; no violations approves the draft."""
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(**({"intencio": "demana_pista"} | diagnosed))],
            Stage.REPLY: [{"text": t} for t in ("Primer?", "Segon?", "Tercer?")[: len(verdicts)]],
            Stage.GUARD: [
                {"veredicte": "rebutjat" if v else "ok", "infraccions": v, "explicacio": "x"} for v in verdicts
            ],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    return await t.turns.handle(TurnHandlerInput(session_id=sid, text="no sé com seguir"))


@pytest.mark.parametrize(
    ("verdicts", "sent"),
    [
        ([NUANCE, NUANCE, []], 2),  # an approved draft is worth all the attempts
        ([NUANCE, ["no_respon_a_l_alumne"], ["no_segueix_l_accio"]], 2),  # the last one knows every objection
        ([NUANCE, SERIOUS, [*SERIOUS, *NUANCE]], 0),
        ([SERIOUS, ["afirmacio_matematica_falsa"], [*NUANCE, "fa_la_feina_de_l_alumne"]], None),
    ],
)
async def test_without_an_approved_draft_one_with_faults_of_degree_is_sent(
    session_provider: SQLModelSessionProvider, verdicts: list[list[str]], sent: int | None
) -> None:
    out = await _turn_with_verdicts(session_provider, verdicts)
    assert out.trace.fallback == (sent is None) and len(out.trace.attempts) == 3
    assert out.trace.tolerated == (sent if sent is not None and verdicts[sent] else None)
    if sent is not None:
        assert out.message == ("Primer?", "Segon?", "Tercer?")[sent]


async def test_a_second_refuted_closing_is_not_answered_with_objections_either(
    session_provider: SQLModelSessionProvider,
) -> None:
    """Asked already for the whole argument, the turn goes on as a hint, where faults of degree are usually tolerated."""
    steps = dict.fromkeys(EX4C.step_ids, "completat")
    closing = diagnosis_json(
        steps=steps,
        intencio="proposa_resultat",
        resultat_proposat="correcte",
        resultat_justificat=True,
        nivell_desorientacio="en_cami",
    )
    refuted: JsonObject = {"veredicte": "rebutjat", "infraccions": ["diagnostic_equivocat"], "explicacio": "x"}
    nuance: JsonObject = {"veredicte": "rebutjat", "infraccions": ["no_respon_a_l_alumne"], "explicacio": "x"}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [closing] * 2,
            Stage.REPLY: [{"text": "Molt bé!"}, {"text": "Com ho justifiques?"}, {"text": "Molt bé!"}]
            + [{"text": "I ara?"}] * 3,
            Stage.GUARD: [refuted, OK, refuted, nuance, nuance, nuance],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    first = await t.turns.handle(TurnHandlerInput(session_id=sid, text="El límit és 0"))
    second = await t.turns.handle(TurnHandlerInput(session_id=sid, text="El límit és 0, segur"))
    assert first.trace.plan.action == "demanar_justificacio"
    assert tolerable(second.trace.plan, GuardVerdict.model_validate(nuance)), second.trace.plan
    assert second.trace.fallback and second.trace.tolerated is None


async def test_the_level_already_reached_counts_in_a_question(session_provider: SQLModelSessionProvider) -> None:
    """The theory released with it can be cited, and too much help can be the whole step."""
    lost = diagnosis_json(intencio="demana_pista", nivell_desorientacio="perdut")
    question = diagnosis_json(intencio="pregunta_conceptual", nivell_desorientacio="en_cami")
    nuance: JsonObject = {"veredicte": "rebutjat", "infraccions": NUANCE, "explicacio": "x"}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [lost, lost, lost, question],
            Stage.REPLY: [{"text": "Com ho faries?"}] * 6,
            Stage.GUARD: [OK, OK, OK, nuance, nuance, nuance],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    for text in ("no sé res", "ho he provat amb x=0 i em dona 0", "continuo igual"):
        hint = await t.turns.handle(TurnHandlerInput(session_id=sid, text=text))
    target = hint.trace.plan.target_step
    assert target and hint.trace.state.level_per_step[target] == 3
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="vaig bé?"))
    assert out.trace.plan.hint_level == 0 and out.trace.fallback
    assert {r.item_id for r in EX4C.step(target).theory} <= set(out.trace.allowed_theory)


async def test_only_a_closing_can_be_refuted(session_provider: SQLModelSessionProvider) -> None:
    """The judge is not asked about any other plan: if it says so all the same, the draft is rewritten like any other."""
    out = await _turn_with_verdicts(session_provider, [["diagnostic_equivocat"], []])
    assert out.message == "Segon?"


async def test_a_rejection_without_reasons_is_not_a_fault_of_degree(session_provider: SQLModelSessionProvider) -> None:
    bad: JsonObject = {"veredicte": "rebutjat", "infraccions": [], "explicacio": ""}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(intencio="demana_pista")],
            Stage.REPLY: [{"text": "Pensa-hi?"}] * 3,
            Stage.GUARD: [bad] * 3,
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    assert (await t.turns.handle(TurnHandlerInput(session_id=sid, text="no sé com seguir"))).trace.fallback


async def test_a_closing_is_never_sent_with_objections(session_provider: SQLModelSessionProvider) -> None:
    """Nor is the reply that takes its place: the judge has just refused what the diagnosis says."""
    done = [{"pas": s.id, "estat": "completat", "cita": f"aquí faig el pas {s.id} de la solució"} for s in EX4C.steps]
    nuance: JsonObject = {"veredicte": "rebutjat", "infraccions": NUANCE, "explicacio": "x"}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [
                diagnosis_json(
                    estat_passos=done,
                    pas_actual="cap",
                    intencio="proposa_resultat",
                    resultat_proposat="correcte",
                    resultat_justificat=True,
                    nivell_desorientacio="en_cami",
                )
            ],
            Stage.REPLY: [{"text": "Perfecte, resolt."}] * 3 + [{"text": "Bé, com ho veus?"}] * 3,
            Stage.GUARD: [nuance] * 6,
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    text = ". ".join(str(d["cita"]) for d in done)
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text=text))
    assert out.trace.fallback and not out.trace.state.closed and out.trace.plan.action == "demanar_justificacio"
    assert len(out.trace.attempts) == 6


async def test_fallback_delivers_the_planned_level(session_provider: SQLModelSessionProvider) -> None:
    """When every draft is rejected, the student still gets the content of the level the state records."""
    bad: JsonObject = {"veredicte": "rebutjat", "infraccions": ["revela_pas_futur"], "explicacio": "x"}
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(intencio="demana_pista", nivell_desorientacio="perdut")],
            Stage.REPLY: [{"text": "Pensa-hi."}] * 3,
            Stage.GUARD: [bad] * 3,
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="no sé res"))
    assert out.trace.fallback and out.trace.plan.hint_level == 2
    assert EX4C.step("candidat").idea.strip()[:30] in out.message


async def test_reply_references_are_the_allowed_items_it_cites(session_provider: SQLModelSessionProvider) -> None:
    background = EX4C.theory[0].item_id
    item = COURSE.theory_item(background)
    name = item.label.split(" (")[0]  # "Definició 6"
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(intencio="pregunta_conceptual", teoria_pregunta=[background])],
            # Cites the allowed item and one it was never shown (Teorema 4 del Tema 6): rejected, then rewritten.
            Stage.REPLY: [
                {"text": f"Recorda la {name} del Tema {item.topic} i el Teorema 4 del Tema 6. Com l'aplicaries aquí?"},
                {"text": f"Recorda la {name} del Tema {item.topic}. Com l'aplicaries aquí?"},
            ],
            Stage.GUARD: [OK],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="Què vol dir exactament que existeixi el límit?"))
    first = out.trace.model_dump()["intents"][0]["determinista"]
    assert first == ["cita teoria que no és a la llista permesa: «Teorema 4 del Tema 6»"]
    assert not out.trace.fallback and "Teorema 4" not in out.message
    assert [r.id for r in out.references] == [background]
    assert out.references[0] == item
    assert background in out.trace.allowed_theory
    assert item.statement.strip()[:40] in _users(llm, Stage.REPLY)[0]


async def test_static_context_is_identical_across_turns_for_caching(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(), diagnosis_json()],
            Stage.REPLY: [{"text": "Què has provat?"}] * 2,
            Stage.GUARD: [OK, OK],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    await t.turns.handle(TurnHandlerInput(session_id=sid, text="no sé per on començar"))
    await t.turns.handle(TurnHandlerInput(session_id=sid, text="he provat rectes"))
    diagnosis_ctx = [r.context for r in llm.requests[Stage.DIAGNOSIS]]
    guard_ctx = [r.context for r in llm.requests[Stage.GUARD]]
    assert diagnosis_ctx[0] == diagnosis_ctx[1] and guard_ctx[0] == guard_ctx[1]
    assert diagnosis_ctx[0] and EX4C.full_reference() in diagnosis_ctx[0]
    # The conversation is dynamic: it must not be part of the cached prefix.
    assert "he provat rectes" not in diagnosis_ctx[1]


async def test_a_photo_turn_is_traced_as_such(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient(
        {Stage.DIAGNOSIS: [diagnosis_json()], Stage.REPLY: [{"text": "Què has provat fins ara?"}], Stage.GUARD: [OK]}
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="  no sé seguir ", origin="foto"))
    assert out.trace.model_dump()["origen"] == "foto"
    [turn] = await t.sessions.turns(sid)
    assert turn.origin == "foto" and turn.student_text == "no sé seguir"


async def test_turns_are_persisted_logged_and_survive_a_restart(session_provider: SQLModelSessionProvider) -> None:
    """Session row, turn row, one log row per model call filed under its session and turn; a new handler
    over the same database (a restart, another worker) continues the session."""
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(), diagnosis_json()],
            Stage.REPLY: [{"text": "Què has provat?"}] * 2,
            Stage.GUARD: [OK, OK],
        }
    )
    calls = SQLModelLLMCallRepository(session_provider)
    logged = LoggedLLMClient(llm, calls)
    sid = (await tutoring(logged, session_provider).starter.start(EX4C.id)).session.id
    await tutoring(logged, session_provider).turns.handle(
        TurnHandlerInput(session_id=sid, text="no sé per on començar")
    )

    [turn] = await tutoring(logged, session_provider).sessions.turns(sid)
    assert turn.student_text == "no sé per on començar" and turn.tutor_text == "Què has provat?"
    assert turn.number == 1 and turn.trace.plan.action
    assert {(c.stage, c.turn) for c in await calls.of_session(sid)} == {
        ("diagnosis", 1),
        ("reply", 1),
        ("guard", 1),
    }

    again = tutoring(logged, session_provider)
    await again.turns.handle(TurnHandlerInput(session_id=sid, text="he provat rectes"))
    assert [t.number for t in await again.sessions.turns(sid)] == [1, 2]
    stored = await again.sessions.get(sid)
    assert len(stored.history) == 4 and stored.state.turns == 2 and stored.version == 2
    assert {c.turn for c in await calls.of_session(sid)} == {1, 2}


async def test_a_concurrent_turn_on_the_same_session_is_rejected(session_provider: SQLModelSessionProvider) -> None:
    """Two turns of one session in flight (two tabs): the second is refused with a 409 before any model call,
    and the first one completes."""
    refused: list[ConcurrentTurnException] = []

    class InterleavingLLM(ScriptedLLMClient):
        inner_turn: TurnHandlerInput | None = None

        async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
            pending, self.inner_turn = self.inner_turn, None
            if pending is not None:
                # While the first turn waits for its diagnosis, the second tab sends a message.
                assert current_scope().turn == 1
                with pytest.raises(ConcurrentTurnException) as e:
                    await t.turns.handle(pending)
                refused.append(e.value)
            return await super().structured(stage, request)

    llm = InterleavingLLM(
        {Stage.DIAGNOSIS: [diagnosis_json()], Stage.REPLY: [{"text": "Què has provat?"}], Stage.GUARD: [OK]}
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    llm.inner_turn = TurnHandlerInput(session_id=sid, text="segona pestanya")
    await t.turns.handle(TurnHandlerInput(session_id=sid, text="primera pestanya"))
    assert [e.error_code for e in refused] == [409] and llm.calls(Stage.DIAGNOSIS) == 1
    [turn] = await t.sessions.turns(sid)
    assert turn.student_text == "primera pestanya"
    stored = await t.sessions.get(sid)
    assert [m.text for m in stored.history] == ["primera pestanya", "Què has provat?"] and stored.version == 1
    # The claim is released: the next message goes through.
    llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "I ara?"}).then(Stage.GUARD, OK)
    assert (await t.turns.handle(TurnHandlerInput(session_id=sid, text="segona"))).trace.turn == 2


async def test_a_failed_turn_releases_its_claim(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient({Stage.DIAGNOSIS: [LLMError("boom")]})
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    with pytest.raises(ModelOutputException):
        await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola"))
    llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "Què has provat?"}).then(Stage.GUARD, OK)
    assert (await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola"))).trace.turn == 1


async def test_a_turn_on_an_unknown_session_is_not_found(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient({})
    with pytest.raises(TutorSessionNotFoundException) as e:
        await tutoring(llm, session_provider).turns.handle(
            TurnHandlerInput(session_id=SessionId.generate(), text="hola")
        )
    assert e.value.error_code == 404 and llm.calls(Stage.DIAGNOSIS) == 0


async def test_a_turn_reads_the_session_after_claiming_it(session_provider: SQLModelSessionProvider) -> None:
    """Another tab's turn finishes between this request's arrival and its claim: this turn must run on the
    session that turn stored, not on an older read (which would pay every model call and then fail the save)."""

    class AnotherTabFinishesFirst(SQLModelTutorSessionRepository):
        other_turn: TurnHandlerInput | None = None

        async def claim_turn(self, session_id: SessionId, now: float, stale_before: float) -> bool:
            pending, self.other_turn = self.other_turn, None
            if pending is not None:
                await handler.handle(pending)
            return await super().claim_turn(session_id, now, stale_before)

    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(), diagnosis_json()],
            Stage.REPLY: [{"text": "Què has provat?"}, {"text": "I ara?"}],
            Stage.GUARD: [OK, OK],
        }
    )
    sessions = AnotherTabFinishesFirst(session_provider)
    handler = TurnHandler(
        COURSE, sessions, LLMDiagnoser(llm, COURSE), LLMReplyWriter(llm), LLMReplyJudge(llm, COURSE), SystemClock()
    )
    sid = (await tutoring(llm, session_provider).starter.start(EX4C.id)).session.id
    sessions.other_turn = TurnHandlerInput(session_id=sid, text="primera pestanya")
    out = await handler.handle(TurnHandlerInput(session_id=sid, text="segona pestanya"))
    assert out.trace.turn == 2
    stored = await sessions.get(sid)
    assert [m.text for m in stored.history] == ["primera pestanya", "Què has provat?", "segona pestanya", "I ara?"]
    assert stored.version == 2


async def test_a_turn_past_its_deadline_is_a_timeout_and_stores_nothing(
    session_provider: SQLModelSessionProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    class HungProvider(ScriptedLLMClient):
        hung = True

        async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
            if self.hung:
                await asyncio.sleep(30)
            return await super().structured(stage, request)

    monkeypatch.setattr(turn_handler, "TURN_DEADLINE_S", 0.05)
    llm = HungProvider({Stage.DIAGNOSIS: [diagnosis_json()], Stage.REPLY: [{"text": "Què has provat?"}]})
    llm.then(Stage.GUARD, OK)
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    with pytest.raises(TurnTimeoutException) as e:
        await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola"))
    assert e.value.error_code == 504 and e.value.message == "La resposta ha trigat massa. Torna-ho a provar."
    stored = await t.sessions.get(sid)
    assert stored.history == [] and stored.version == 0 and await t.sessions.turns(sid) == []
    # The claim is released: once the provider answers again, the student's resend goes through.
    llm.hung = False
    monkeypatch.setattr(turn_handler, "TURN_DEADLINE_S", 300.0)
    assert (await t.turns.handle(TurnHandlerInput(session_id=sid, text="hola"))).trace.turn == 1


async def test_a_cas_check_past_its_deadline_rejects_the_draft(
    session_provider: SQLModelSessionProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """sympy stuck on a draft: the draft counts as rejected by the deterministic check (fail closed), the LLM
    judge is never asked, and after the retries the student gets the authored fallback."""
    release = threading.Event()

    def stuck_check(message: str, plan: Plan, permitted: Sequence[str] = ()) -> list[str]:
        release.wait(5)
        return deterministic_check(message, plan, permitted)

    monkeypatch.setattr(turn_handler, "GUARD_DEADLINE_S", 0.05)
    monkeypatch.setattr(turn_handler, "deterministic_check", stuck_check)
    llm = ScriptedLLMClient({Stage.DIAGNOSIS: [diagnosis_json()], Stage.REPLY: [{"text": "Què has provat?"}] * 3})
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id)).session.id
    try:
        out = await t.turns.handle(TurnHandlerInput(session_id=sid, text="no sé què fer"))
    finally:
        release.set()
    attempts = out.trace.model_dump()["intents"]
    assert [a["determinista"] for a in attempts] == [[GUARD_TIMEOUT_PROBLEM]] * 3
    assert out.trace.fallback and llm.calls(Stage.GUARD) == 0
    assert out.message != "Què has provat?"
