"""Which plan answers the message: a list of rules, in order of priority. The first one that applies decides."""

from collections.abc import Callable

from core.tutoring.domain.services.turn_reading import (
    MAX_HINT_LEVEL,
    STUCK_INTENTS,
    WORK_INTENTS,
    TurnReading,
    hint_level,
)
from core.tutoring.domain.values.diagnosis import OTHER_MISTAKE
from core.tutoring.domain.values.plan import Plan

_NOT_CONFIRMED = "El diagnòstic donava l'exercici per resolt i el guardià no ho confirma: no es tanca."
STUCK_TURNS_AT_TOP_TO_SHOW = 2  # stuck turns at level 3 after which the step is shown without an explicit request


def choose_plan(turn: TurnReading) -> Plan:
    return next((plan for rule in _RULES if (plan := rule(turn)) is not None), None) or _hint(turn)


def choose_plan_without_closing(turn: TurnReading) -> Plan:
    """The guard does not confirm that the exercise is solved. The student is asked for the whole argument, with nothing
    said about whether it is right; asked already, the turn goes on like any other, unless there is no step left: what
    follows then is the conclusion."""
    if turn.target is None or turn.before.last_action != "demanar_justificacio":
        return _whole_argument(turn)
    rules = (rule for rule in _RULES if rule is not _closing)
    plan = next((plan for rule in rules if (plan := rule(turn)) is not None), None) or _hint(turn)
    return plan.model_copy(update={"reason": f"{_NOT_CONFIRMED} {plan.reason}"})


def _after_closing(turn: TurnReading) -> Plan | None:
    if not turn.before.closed:
        return None
    return Plan(
        action="despres_de_tancar",
        reason="L'exercici ja està tancat.",
        target_step=None,
        hint_level=0,
        may_state_result=True,
        requires_question=False,
    )


def _off_topic(turn: TurnReading) -> Plan | None:
    if turn.diagnosis.intent != "fora_de_tema":
        return None
    return Plan(action="redirigir", reason="Missatge fora de tema.", target_step=turn.target, hint_level=0)


def _closing(turn: TurnReading) -> Plan | None:
    d = turn.diagnosis
    if turn.has_mistake or d.intent not in WORK_INTENTS:
        return None
    all_resolved = turn.target is None
    right_now = d.proposed_result == "correcte" and (all_resolved or (d.result_justified and turn.reasoned))
    right_before = d.proposed_result == "cap" and all_resolved and turn.gave_result
    if not (right_now or right_before):
        return None
    return Plan(
        action="tancar",
        reason="Resultat correcte i justificat.",
        target_step=None,
        hint_level=0,
        may_state_result=True,
        requires_question=False,
    )


def _whole_argument(turn: TurnReading) -> Plan:
    return Plan(
        action="demanar_justificacio",
        reason=_NOT_CONFIRMED,
        target_step=turn.target,
        hint_level=turn.current,
        suggested_question=(
            "Abans de donar-lo per acabat, escriu-me en un sol missatge el resultat i tot el raonament que t'hi porta."
            " Com ho redactaries?"
        ),
    )


def _concept(turn: TurnReading) -> Plan | None:
    """A question is answered first; a mistake in the same message comes back when the student shows work. Most are not
    about a notion: «vaig bé?» is answered with what they wrote, and «per on començo?» with what the step is for."""
    if turn.diagnosis.intent != "pregunta_conceptual" or turn.target is None:
        return None
    extra = _concept_items(turn, turn.target)
    return Plan(
        action="explicar_concepte",
        reason="Pregunta conceptual." + (f" Teoria: {', '.join(extra)}." if extra else ""),
        target_step=turn.target,
        hint_level=max(turn.current, 1) if turn.diagnosis.disorientation in ("encallat", "perdut") else 0,
        extra_theory=extra,
    )


def _concept_items(turn: TurnReading, target: str) -> list[str]:
    """Concept answers may not name a later step's theory early (that names the strategy)."""
    ex = turn.exercise
    first_gated = ex.step_ids.index(target) + (1 if turn.current >= 2 else 0)
    gated = {r.item_id for s in ex.steps[first_gated:] for r in s.theory}
    background = {r.item_id for r in ex.theory}
    return [t for t in turn.diagnosis.question_theory if t not in gated or t in background]


def _mistake_in_the_conclusion(turn: TurnReading) -> Plan | None:
    """With no step left to climb a ladder on, questioning the same mistake again would loop until the turn limit. It is
    questioned once (twice when the student keeps working on it), then the conclusion is shown."""
    if not turn.has_mistake or turn.target is not None or turn.new_steps:
        return None
    if not _mistake_exhausted(turn, gives_up=turn.stuck and _times_seen(turn) > 0):
        return None
    return Plan(
        action="mostrar_conclusio",
        reason="Tots els passos resolts; l'error es repeteix a la conclusió.",
        target_step=None,
        hint_level=0,
        may_state_result=True,
    )


def _mistake_at_the_top(turn: TurnReading) -> Plan | None:
    level = _mistake_level(turn)
    if not turn.has_mistake or turn.mistake_step is None or _already_shown(turn) or level < MAX_HINT_LEVEL:
        return None
    if not _mistake_exhausted(turn, gives_up=turn.diagnosis.intent == "demana_solucio"):
        return None
    return Plan(
        action="mostrar_pas",
        reason=f"Error repetit al nivell màxim, o demana la solució després d'intentar-ho (nivell {level}).",
        target_step=turn.mistake_step,
        hint_level=4,
        max_sentences=6,
    )


def _mistake(turn: TurnReading) -> Plan | None:
    if not turn.has_mistake or (_already_shown(turn) and turn.asks_help):
        return None
    d, level = turn.diagnosis, _mistake_level(turn)
    known = turn.exercise.mistake(turn.known_mistakes[0]) if turn.known_mistakes else None
    mistake_id = known.id if known else OTHER_MISTAKE
    repeated = _times_seen(turn) > 0
    return Plan(
        action="questionar_error",
        reason=f"Error detectat: {mistake_id}" + (" (repetit: es puja el nivell)." if repeated else "."),
        target_step=turn.mistake_step,
        hint_level=hint_level(level, d.disorientation, True) if (turn.mistake_step and repeated) else level,
        target_mistake=mistake_id,
        mistake_text=known.description if known else d.other_mistake,
        # A repeated mistake gets new content (the step at a higher level), not the same question again.
        suggested_question=known.question if (known and not repeated) else None,
    )


def _mistake_level(turn: TurnReading) -> int:
    """The level reached on the step of the mistake. A step shown is past the ladder: it is spoken of at its top."""
    return min(turn.before.level_per_step.get(turn.mistake_step or "", 0), MAX_HINT_LEVEL)


def _already_shown(turn: TurnReading) -> bool:
    return turn.mistake_step in turn.before.shown


def _mistake_exhausted(turn: TurnReading, *, gives_up: bool) -> bool:
    """The same mistake already questioned twice, or the student giving up on it after trying: questioning it once
    more is a dead end, so the caller shows the content (only after an attempt, as the anti-gaming rule wants)."""
    tried = turn.attempt or turn.before.student_attempts > 0
    return tried and (_times_seen(turn) >= 2 or gives_up)


def _times_seen(turn: TurnReading) -> int:
    """How many times the mistake of this message was already questioned."""
    return turn.before.mistakes_seen.get(turn.known_mistakes[0] if turn.known_mistakes else OTHER_MISTAKE, 0)


def _bare_guess(turn: TurnReading) -> Plan | None:
    """Asked once; a second bare guess gets a hint on the step instead."""
    if not turn.proposes or turn.reasoned or turn.before.last_action == "demanar_raonament":
        return None
    return Plan(
        action="demanar_raonament",
        reason="Proposa un resultat sense raonament: no es confirma ni es desmenteix.",
        target_step=turn.target,
        hint_level=max(turn.current, 1) if turn.target else 0,
    )


def _worked_result(turn: TurnReading) -> Plan | None:
    if not (turn.proposes and turn.reasoned):
        return None
    if turn.diagnosis.proposed_result == "correcte":
        return Plan(
            action="demanar_justificacio",
            reason="Resultat correcte amb raonament parcial.",
            target_step=turn.target,
            hint_level=turn.level,
            # Acknowledged only when the student's own words contain it, not on the diagnosis' word alone.
            result_stated_by_student=turn.states_result,
        )
    if turn.states_result:  # against the diagnosis, the student's formula is the result: neither confirmed nor denied
        return None
    return Plan(
        action="questionar_resultat",
        reason="Resultat incorrecte després d'haver treballat.",
        target_step=turn.target,
        hint_level=turn.level,
    )


def _only_the_conclusion_left(turn: TurnReading) -> Plan | None:
    if turn.target is not None:
        return None
    if turn.diagnosis.intent == "pregunta_conceptual":
        return Plan(
            action="explicar_concepte",
            reason="Pregunta conceptual amb tots els passos fets.",
            target_step=None,
            hint_level=0,
            extra_theory=list(turn.diagnosis.question_theory),
        )
    if not turn.new_steps and (turn.stuck or turn.before.last_action == "demanar_conclusio"):
        # Asked once already (or stuck): the conclusion follows from resolved steps, so the tutor states it.
        return Plan(
            action="mostrar_conclusio",
            reason="Tots els passos resolts; l'alumne no arriba a la conclusió.",
            target_step=None,
            hint_level=0,
            may_state_result=True,
        )
    return Plan(
        action="demanar_conclusio",
        reason="Tots els passos fets; falta la conclusió.",
        target_step=None,
        hint_level=0,
    )


def _help_abuse(turn: TurnReading) -> Plan | None:
    """At the top of the ladder, instead of repeating the same hint, a tiny concrete attempt is asked for."""
    before = turn.before
    never_tried = not turn.attempt and before.student_attempts == 0
    if turn.current < MAX_HINT_LEVEL or not never_tried or turn.repeats < 1 or before.last_action == "demanar_intent":
        return None
    return Plan(
        action="demanar_intent",
        reason="Demana ajuda al nivell màxim sense cap intent: es demana un intent concret.",
        target_step=turn.target,
        hint_level=turn.current,
    )


def _hints_exhausted(turn: TurnReading) -> Plan | None:
    tried = turn.attempt or turn.before.student_attempts > 0
    if turn.current < MAX_HINT_LEVEL or not tried:
        return None
    if turn.diagnosis.intent != "demana_solucio" and not (turn.stuck and turn.repeats >= STUCK_TURNS_AT_TOP_TO_SHOW):
        return None
    return Plan(
        action="mostrar_pas",
        reason=f"Pistes esgotades al pas (nivell {turn.current}).",
        target_step=turn.target,
        hint_level=4,
        max_sentences=6,
    )


def _progress(turn: TurnReading) -> Plan | None:
    d = turn.diagnosis
    if not turn.new_steps or d.disorientation not in ("en_cami", "dubte_puntual") or d.intent in STUCK_INTENTS:
        return None
    return Plan(
        action="validar_i_avancar",
        reason=f"Ha completat: {', '.join(turn.new_steps)}.",
        target_step=turn.target,
        hint_level=max(turn.current, 1),
    )


def _hint(turn: TurnReading) -> Plan:
    d = turn.diagnosis
    reason = f"Desorientació '{d.disorientation}', intenció '{d.intent}', nivell previ {turn.current}"
    reason += ", sense progrés des de l'última pista." if turn.no_progress else "."
    return Plan(action="pista", reason=reason, target_step=turn.target, hint_level=turn.level)


_RULES: tuple[Callable[[TurnReading], Plan | None], ...] = (
    _after_closing,
    _off_topic,
    _closing,
    _concept,
    _mistake_in_the_conclusion,
    _mistake_at_the_top,
    _mistake,
    _bare_guess,
    _worked_result,
    _only_the_conclusion_left,
    _help_abuse,
    _hints_exhausted,
    _progress,
)
