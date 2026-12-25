"""Policy invariants that do not trust the diagnosis' word alone (see the docstring of core/tutoring/domain/services/policy.py):
steps need evidence, closing needs reasoning in the message, no oracle for guesses, the result gate only lifts on
the student's own words, and a repeated mistake has no dead end."""

import re

from core.tutoring.domain.services.fallback import fallback_message
from core.tutoring.domain.services.policy import decide
from core.tutoring.domain.values.diagnosis import Diagnosis
from core.tutoring.domain.values.session_state import SessionState
from tests.core.tutoring.builders import COURSE, EX4C, diagnosis, diagnosis_json

ALL_DONE = dict.fromkeys(EX4C.step_ids, "completat")
T53 = COURSE.exercise("t5-3")  # result 2.125: P_2(0.2,-0.1) = 2.125


def test_steps_marked_completed_without_work_are_not_completed() -> None:
    """Turn 1, "no sé per on començar", diagnosis marks every step completed: no conclusion, no result."""
    d = diagnosis(steps=ALL_DONE, intencio="demana_pista", nivell_desorientacio="encallat")
    plan, state = decide(EX4C, d, SessionState(), ["no sé per on començar"])
    assert state.completed == []
    assert plan.action == "pista" and plan.target_step == EX4C.step_ids[0]
    assert not plan.may_state_result
    assert EX4C.result.value.strip() not in fallback_message(EX4C, plan)


def test_work_completes_at_most_up_to_the_current_target() -> None:
    d = diagnosis(steps=ALL_DONE, intencio="mostra_treball", nivell_desorientacio="en_cami")
    plan, state = decide(EX4C, d, SessionState(), ["he trobat el candidat"])
    assert state.completed == [EX4C.step_ids[0]]
    assert plan.action == "validar_i_avancar" and plan.target_step == EX4C.step_ids[1]


def test_the_conclusion_is_not_stated_in_the_turn_the_last_step_is_completed() -> None:
    done = EX4C.step_ids[:-1]
    state = SessionState(completed=done, step_states=dict.fromkeys(done, "completat"))
    d = diagnosis(steps=ALL_DONE, intencio="mostra_treball", nivell_desorientacio="encallat")
    plan, state = decide(EX4C, d, state, ["fet"])
    assert state.completed == EX4C.step_ids
    assert plan.action == "demanar_conclusio" and not plan.may_state_result


def test_a_bare_guess_flagged_correct_and_justified_does_not_close() -> None:
    for intent in ("proposa_resultat", "demana_pista"):
        d = diagnosis(resultat_proposat="correcte", resultat_justificat=True, intencio=intent)
        plan, state = decide(EX4C, d, SessionState(), ["0?"])
        assert plan.action != "tancar" and not state.closed and not plan.may_state_result


def test_closing_needs_reasoning_in_the_message() -> None:
    d = diagnosis(
        steps={EX4C.step_ids[0]: "completat"},
        resultat_proposat="correcte",
        resultat_justificat=True,
        intencio="proposa_resultat",
        nivell_desorientacio="en_cami",
    )
    plan, state = decide(EX4C, d, SessionState(), ["Per camins dona 0 i la fita ho demostra: el límit és 0"])
    assert plan.action == "tancar" and state.closed


def test_earlier_work_does_not_make_later_guesses_answerable() -> None:
    """No oracle: after partial work, "és 2.2?", "és 2.1?", "és 2.125?" are neither confirmed nor denied."""
    texts = ["he calculat D1f = e^x"]
    _, state = decide(
        T53, diagnosis("t5-3", steps={"polinomi": "en_curs"}, nivell_desorientacio="en_cami"), SessionState(), texts
    )
    for guess, verdict in (("és 2.2?", "incorrecte"), ("és 2.1?", "incorrecte"), ("és 2.125?", "correcte")):
        texts.append(guess)
        d = diagnosis(
            "t5-3",
            steps={"polinomi": "en_curs"},
            intencio="proposa_resultat",
            nivell_desorientacio="en_cami",
            resultat_proposat=verdict,
        )
        plan, state = decide(T53, d, state, texts)
        assert plan.action not in ("questionar_resultat", "demanar_justificacio", "tancar"), guess
        assert not plan.result_stated_by_student and not state.result_confirmed


def test_the_result_gate_lifts_only_on_the_students_own_words() -> None:
    d = diagnosis(
        "t5-3", steps={"polinomi": "en_curs"}, intencio="mostra_treball", nivell_desorientacio="en_cami"
    ).model_copy(update={"proposed_result": "correcte"})
    help_ = diagnosis("t5-3", steps={"polinomi": "en_curs"}, intencio="demana_pista")
    # The diagnosis says "correct", but the student never wrote the result.
    plan, state = decide(T53, d, SessionState(), ["he començat derivant"])
    assert plan.action == "demanar_justificacio" and not plan.result_stated_by_student and not state.result_confirmed
    plan, _ = decide(T53, help_, state, ["he començat derivant", "ajuda"])
    assert any(re.search(p, "el resultat és 2.125", re.IGNORECASE) for p in plan.forbidden_patterns)
    assert T53.result.value in plan.forbidden_texts
    # The student wrote it: it may be acknowledged from now on.
    plan, state = decide(T53, d, SessionState(), ["P2 = 2+x+y+(x^2+y^2)/2, i en el punt surt 2.125"])
    assert plan.result_stated_by_student and state.result_confirmed
    # In another notation than the regexes know: the CAS recognises it.
    plan, state = decide(T53, d, SessionState(), [r"en el punt surt $\frac{17}{8}$"])
    assert plan.result_stated_by_student and state.result_confirmed


def test_a_repeated_mistake_at_the_top_shows_the_step() -> None:
    mistake = T53.mistake_ids[0]
    state = SessionState()
    actions = []
    for i in range(5):
        d = diagnosis(
            "t5-3",
            steps={"polinomi": "erroni"},
            intencio="mostra_treball",
            nivell_desorientacio="encallat",
            errors_detectats=[mistake],
        )
        plan, state = decide(T53, d, state, [f"intent {i}"])
        actions.append((plan.action, plan.target_step))
    assert ("mostrar_pas", "polinomi") in actions
    assert actions.index(("mostrar_pas", "polinomi")) <= 3


def test_asking_for_the_solution_after_a_mistake_at_the_top_shows_the_step() -> None:
    mistake = T53.mistake_ids[0]
    state = SessionState(
        level_per_step={"polinomi": 3}, last_step="polinomi", last_action="questionar_error", student_attempts=1
    )
    d = diagnosis("t5-3", intencio="demana_solucio", nivell_desorientacio="encallat", errors_detectats=[mistake])
    plan, _ = decide(T53, d, state, ["dona'm la solució"])
    assert plan.action == "mostrar_pas" and plan.hint_level == 4


def test_a_mistake_without_any_attempt_never_bottoms_out() -> None:
    """Anti-gaming still holds: no attempt ever, no full step."""
    mistake = T53.mistake_ids[0]
    state = SessionState(level_per_step={"polinomi": 3}, last_step="polinomi", mistakes_seen={mistake: 3})
    d = diagnosis("t5-3", intencio="demana_solucio", nivell_desorientacio="encallat", errors_detectats=[mistake])
    plan, _ = decide(T53, d, state, ["dona'm la solució"])
    assert plan.action == "questionar_error"


def test_a_mistake_repeated_after_every_step_is_resolved_is_no_dead_end() -> None:
    """Seen live (t2-16c, a seeded misconception): with every step resolved, the same mistake was questioned at
    level 0 until the turn limit. It is questioned twice, then the conclusion is shown and the session closes."""
    mistake = EX4C.mistake_ids[0]
    state = SessionState(completed=EX4C.step_ids, step_states=ALL_DONE, student_attempts=3)
    actions = []
    for i in range(4):
        d = diagnosis(
            steps=ALL_DONE, intencio="mostra_treball", nivell_desorientacio="en_cami", errors_detectats=[mistake]
        )
        plan, state = decide(EX4C, d, state, [f"intent {i}"])
        actions.append(plan.action)
        if state.closed:
            break
    assert actions == ["questionar_error", "questionar_error", "mostrar_conclusio"]
    assert state.closed


def test_a_student_stuck_on_a_mistake_after_every_step_gets_the_conclusion() -> None:
    """Stuck, or asking for the solution, on a mistake already questioned once: the conclusion is shown."""
    mistake = EX4C.mistake_ids[0]
    for intent, disorientation in (("demana_solucio", "encallat"), ("mostra_treball", "perdut")):
        state = SessionState(completed=EX4C.step_ids, step_states=ALL_DONE, student_attempts=3)
        actions = []
        for _ in range(2):
            d = diagnosis(
                steps=ALL_DONE, intencio=intent, nivell_desorientacio=disorientation, errors_detectats=[mistake]
            )
            plan, state = decide(EX4C, d, state, ["no ho veig"])
            actions.append(plan.action)
        assert actions == ["questionar_error", "mostrar_conclusio"] and plan.may_state_result


def test_the_conclusion_is_not_shown_in_the_turn_the_last_step_is_completed_even_with_a_mistake() -> None:
    done = EX4C.step_ids[:-1]
    mistake = EX4C.mistake_ids[0]
    state = SessionState(completed=done, step_states=dict.fromkeys(done, "completat"), mistakes_seen={mistake: 5})
    d = diagnosis(steps=ALL_DONE, intencio="mostra_treball", nivell_desorientacio="perdut", errors_detectats=[mistake])
    plan, state = decide(EX4C, d, state, ["fet"])
    assert plan.action == "questionar_error" and not plan.may_state_result and not state.closed


WORK = "Sobre les rectes y=mx surt 0, o sigui que el candidat és 0. A més |f| <= |x| perquè y^2 <= x^2+y^2."


def _quoting(quotes: dict[str, str], **kw: object) -> Diagnosis:
    """Every step marked completed, each with the words the diagnosis quotes for it."""
    states = [{"pas": s, "estat": "completat", "cita": quotes.get(s, "")} for s in EX4C.step_ids]
    return Diagnosis.model_validate(
        diagnosis_json(estat_passos=states, intencio="mostra_treball", nivell_desorientacio="en_cami", **kw)
    )


def test_work_the_student_really_wrote_completes_the_next_steps_too() -> None:
    """A student who writes two steps in one message is not asked again for the second one."""
    first, second = EX4C.step_ids[:2]
    d = _quoting({first: "Sobre les rectes y=mx surt 0", second: "|f| <= |x| perquè y^2 <= x^2+y^2"})
    plan, state = decide(EX4C, d, SessionState(), [WORK])
    assert state.completed == [first, second]
    assert plan.target_step != second


def test_evidence_written_in_an_earlier_message_counts() -> None:
    first, second = EX4C.step_ids[:2]
    d = _quoting({first: "Sobre les rectes y=mx surt 0", second: "|f| <= |x| perquè y^2 <= x^2+y^2"})
    _, state = decide(EX4C, d, SessionState(), [WORK, "Continuo: ara vull acabar-ho."])
    assert state.completed == [first, second]


def test_a_step_without_real_evidence_stops_the_credit() -> None:
    first, second = EX4C.step_ids[:2]
    for quote in ("", "la fita del sandvitx demostra el límit", "0", "Sobre les rectes y=mx surt 0"):
        # none; words the student never wrote; too short; the words that already prove the first step
        d = _quoting({first: "Sobre les rectes y=mx surt 0", second: quote})
        _, state = decide(EX4C, d, SessionState(), [WORK])
        assert state.completed == [first], quote


def test_evidence_does_not_count_in_a_message_that_shows_no_work() -> None:
    first, second = EX4C.step_ids[:2]
    d = _quoting({first: "Sobre les rectes y=mx surt 0", second: "|f| <= |x| perquè y^2 <= x^2+y^2"})
    d = d.model_copy(update={"intent": "demana_solucio"})
    _, state = decide(EX4C, d, SessionState(), [WORK, "dona'm la solució"])
    assert state.completed == []


def test_a_result_the_code_recognises_is_never_called_wrong() -> None:
    """The diagnosis says "incorrecte" but the student's own formula is the result: neither confirmed nor denied."""
    d = diagnosis(
        "t5-3", steps={"polinomi": "en_curs"}, intencio="mostra_treball", nivell_desorientacio="en_cami"
    ).model_copy(update={"proposed_result": "incorrecte"})
    plan, _ = decide(T53, d, SessionState(), ["he desenvolupat i en el punt surt 2.125"])
    assert plan.action != "questionar_resultat"
    plan, _ = decide(T53, d, SessionState(), ["he desenvolupat i en el punt surt 2.2"])
    assert plan.action == "questionar_resultat"


def _conversation(*results: str) -> str:
    """The action that answers the message completing the last step, after messages with these results (as diagnosed)."""
    *first, last = EX4C.step_ids
    before = dict.fromkeys(first, "completat")
    state = SessionState(completed=list(first), student_attempts=1)
    for result in results:
        d = diagnosis(steps=before | {last: "en_curs"}, resultat_proposat=result, nivell_desorientacio="en_cami")
        _, state = decide(EX4C, d, state, ["treball"])
    done = diagnosis(steps=before | {last: "completat"}, nivell_desorientacio="en_cami")
    return decide(EX4C, done, state, ["i per tant ja ho tinc justificat"]).plan.action


def test_a_right_result_given_before_its_justification_is_not_asked_for_again() -> None:
    assert _conversation("correcte") == "tancar"
    assert _conversation("correcte", "cap") == "tancar"


def test_the_exercise_never_closes_on_a_result_the_student_has_taken_back() -> None:
    assert _conversation() == "demanar_conclusio"
    assert _conversation("correcte", "incorrecte") == "demanar_conclusio"
    assert _conversation("incorrecte", "correcte") == "tancar"


def test_a_list_of_guesses_gives_no_credit() -> None:
    """The right one is in the text, but the diagnosis does not take it as the student's answer."""
    first = diagnosis(intencio="pregunta_conceptual")
    _, state = decide(EX4C, first, SessionState(), ["el límit és $0$? o és $1$?"])
    assert not state.result_given
