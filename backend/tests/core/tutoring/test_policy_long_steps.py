"""Long conversations: work inside one step, mistakes on another step, and what is remembered."""

from core.tutoring.domain.services.policy import decide
from core.tutoring.domain.services.turn_reading import MAX_EVIDENCE, QUOTES_APART
from core.tutoring.domain.values.chat_message import ChatMessage
from core.tutoring.domain.values.diagnosis import Diagnosis
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.infra import prompts
from tests.core.tutoring.builders import EX4C, diagnosis_json

FIRST, SECOND = EX4C.step_ids[:2]
WORK = [
    "Provo primer les rectes y=mx i el quocient em queda acotat",
    "Ara miro les paràboles y=mx^2 i el numerador va més de pressa",
    "També he mirat l'eix de les y, on la funció val zero sempre",
    "I finalment les corbes x=my^2, que tampoc no donen cap problema",
]


def _in_step(step: str, quote: str, state: str = "en_curs", **kw: object) -> Diagnosis:
    states = [
        {"pas": s, "estat": state if s == step else "no_iniciat", "cita": quote if s == step else ""}
        for s in EX4C.step_ids
    ]
    base: dict[str, object] = {"intencio": "mostra_treball", "nivell_desorientacio": "en_cami"}
    return Diagnosis.model_validate(diagnosis_json(estat_passos=states, **(base | kw)))


def test_new_work_inside_a_long_step_keeps_the_hint_level() -> None:
    state, levels = SessionState(), []
    for i, text in enumerate(WORK):
        plan, state = decide(EX4C, _in_step(FIRST, text), state, WORK[: i + 1])
        levels.append(plan.hint_level)
    assert levels == [1, 1, 1, 1]


def test_repeating_the_same_work_still_raises_the_level() -> None:
    state, levels = SessionState(), []
    for i in range(5):
        plan, state = decide(EX4C, _in_step(FIRST, WORK[0]), state, [WORK[0]] * (i + 1))
        levels.append(plan.hint_level)
    assert levels[-1] > levels[0]


def test_a_mistake_on_another_step_is_questioned_on_its_own_step() -> None:
    """With the plan on the current step and the mistake elsewhere, no draft could satisfy the guard."""
    d = _in_step(SECOND, WORK[1], "erroni", errors_detectats=["camins_com_a_prova"], pas_actual=FIRST)
    plan, _ = decide(EX4C, d, SessionState(), WORK[:2])
    assert plan.action == "questionar_error" and plan.target_step == SECOND


def test_a_mistake_repeated_after_showing_its_step_never_climbs_the_ladder_of_another() -> None:
    d = _in_step(FIRST, WORK[1], "erroni", errors_detectats=["camins_com_a_prova"])
    state = SessionState()
    seen = []
    for i in range(9):
        plan, state = decide(EX4C, d, state, WORK[:2] * (i + 1))
        seen.append((plan.action, plan.target_step))
    shown = seen.index(("mostrar_pas", FIRST))
    assert set(seen[shown + 1 :]) == {("questionar_error", FIRST)}
    assert SECOND not in state.level_per_step and state.shown == [FIRST]
    asked = []  # asking for help goes on to the next step, and up its ladder, however often the mistake is diagnosed
    for _ in range(12):
        plan, state = decide(EX4C, d.model_copy(update={"intent": "demana_pista"}), state, WORK[:2])
        asked.append((plan.action, plan.target_step))
    assert ("mostrar_pas", SECOND) in asked and "questionar_error" not in [action for action, _ in asked]


def test_turns_of_new_work_do_not_count_as_failed_hints() -> None:
    state = SessionState(completed=[], level_per_step={FIRST: 3}, last_step=FIRST, last_action="pista")
    state = state.model_copy(update={"repetitions": {FIRST: 1}, "student_attempts": 1})
    for i, text in enumerate(WORK[:3]):
        _, state = decide(EX4C, _in_step(FIRST, text), state, WORK[: i + 1])
    stuck = _in_step(FIRST, "", intencio="demana_pista", nivell_desorientacio="encallat")
    plan, _ = decide(EX4C, stuck, state, [*WORK[:3], "dona'm una pista"])
    assert plan.action == "pista"


def test_the_students_words_are_kept_only_if_they_wrote_them() -> None:
    _, state = decide(EX4C, _in_step(FIRST, WORK[0]), SessionState(), WORK[:1])
    assert state.evidence == {FIRST: WORK[0]}
    _, state = decide(EX4C, _in_step(FIRST, "una frase que l'alumne no ha escrit mai"), state, WORK[:2])
    assert state.evidence == {FIRST: WORK[0]}


def test_each_part_of_a_long_step_is_remembered() -> None:
    state = SessionState()
    for i, text in enumerate([*WORK, WORK[0], WORK[1][:30]]):
        _, state = decide(EX4C, _in_step(FIRST, text), state, WORK[: i + 1])
    assert state.evidence == {FIRST: QUOTES_APART.join(WORK)}
    for i in range(20):
        text = f"pas {i}: " + "x" * 150
        _, state = decide(EX4C, _in_step(FIRST, text), state, [text])
    assert len(state.evidence[FIRST]) <= MAX_EVIDENCE and state.evidence[FIRST].endswith(text)


def test_the_transcript_keeps_the_latest_messages_whole_and_counts_the_rest() -> None:
    size = prompts.MAX_TRANSCRIPT // 4
    history = [ChatMessage.from_student(f"{i}" + "x" * size) for i in range(10)]
    text = prompts.transcript(history)
    assert text.startswith("(7 missatges anteriors omesos)") and text.endswith("9" + "x" * size)
    assert len(text) < prompts.MAX_TRANSCRIPT + 100


def test_a_single_message_over_the_budget_is_still_sent_whole() -> None:
    long = "x" * (prompts.MAX_TRANSCRIPT + 1)
    assert long in prompts.transcript([ChatMessage.from_student("abans"), ChatMessage.from_student(long)])


def _completed_with(quotes: dict[str, str], texts: list[str]) -> list[str]:
    states = [
        {"pas": s, "estat": "completat" if s in quotes else "no_iniciat", "cita": quotes.get(s, "")}
        for s in EX4C.step_ids
    ]
    d = diagnosis_json(estat_passos=states, intencio="mostra_treball", nivell_desorientacio="en_cami")
    return decide(EX4C, Diagnosis.model_validate(d), SessionState(), texts)[1].completed


def test_the_words_kept_from_several_messages_prove_a_step_when_quoted_together() -> None:
    texts = [*WORK[:2], "i amb això ja ho tinc tot, per tant el límit és zero"]
    assert _completed_with({FIRST: texts[2], SECOND: QUOTES_APART.join(WORK[:2])}, texts) == [FIRST, SECOND]
    invented = QUOTES_APART.join([WORK[0], "això no ho ha escrit ningú enlloc"])
    assert _completed_with({FIRST: texts[2], SECOND: invented}, texts) == [FIRST]
