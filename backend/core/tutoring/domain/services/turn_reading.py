"""The last message read against the session state: the facts the plan and the state transition are decided on."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

from core.course.domain.entities.exercise import Exercise
from core.shared.domain.quotes import quote_present, squash
from core.shared.math.latex_cas import explain
from core.tutoring.domain.values.diagnosis import OTHER_MISTAKE, Diagnosis, Disorientation, Intent, StepState
from core.tutoring.domain.values.plan import Action
from core.tutoring.domain.values.session_state import SessionState

MAX_HINT_LEVEL = 3  # 4 = show the full step
BASE_LEVEL: Mapping[Disorientation, int] = {"en_cami": 1, "dubte_puntual": 1, "encallat": 2, "perdut": 2}
REPEATS_WHILE_WORKING = 2  # an on-track student mid-step gets this many turns at a level before it rises
STUCK_INTENTS: tuple[Intent, ...] = ("demana_pista", "demana_solucio", "frustracio")
WORK_INTENTS: tuple[Intent, ...] = ("mostra_treball", "proposa_resultat")  # intents that count as an attempt
MAX_QUOTE = 400  # characters kept of one quote of the student
MAX_EVIDENCE = 1200  # and of all their words on a step
QUOTES_APART = " […] "
MIN_STEP_QUOTE = 8  # characters (squashed) of the student's words that can be the evidence of a step

# Actions that deliver content of the target step: they move the hint ladder and count for escalation.
HINT_ACTIONS: frozenset[Action] = frozenset(
    {"pista", "mostrar_pas", "questionar_error", "questionar_resultat", "demanar_justificacio", "validar_i_avancar"}
)
STATE_RANK: Mapping[StepState, int] = {"no_iniciat": 0, "erroni": 0, "en_curs": 1, "completat": 2}


@dataclass(frozen=True)
class TurnReading:
    exercise: Exercise
    diagnosis: Diagnosis
    before: SessionState
    student_texts: Sequence[str]
    known_mistakes: list[str]
    has_mistake: bool
    target: str | None  # the first step left
    mistake_step: str | None  # where the mistake of this message is: the target, or a later step
    completed: list[str]
    new_steps: list[str]
    states_now: dict[str, StepState]
    evidence: dict[str, str]
    current: int  # the hint level reached on the target
    repeats: int  # hints given at that level
    level: int  # the hint level of a hint on the target now
    asks_help: bool  # what the message says
    stuck: bool  # asks for help, and has earned more of it
    advancing: bool  # new work of the student inside the target step
    no_progress: bool
    attempt: bool
    reasoned: bool  # reasoning in THIS message: what was worked out earlier does not turn a bare guess into one
    proposes: bool
    gave_result: bool  # the last result the student gave is the right one, in this message or in an earlier one

    # Only worked out for the plans that depend on it: recognising a result takes computer algebra.
    @cached_property
    def states_result(self) -> bool:
        """The last message has the right result, whatever the diagnosis says."""
        return bool(self.student_texts) and _states_result(self.exercise, self.student_texts[-1])


def read_turn(ex: Exercise, diagnosis: Diagnosis, state: SessionState, student_texts: Sequence[str]) -> TurnReading:
    d = diagnosis
    known_mistakes = [m for m in d.detected_mistakes if m in ex.mistake_ids]
    has_mistake = bool(known_mistakes) or (OTHER_MISTAKE in d.detected_mistakes and bool(d.other_mistake.strip()))

    target_before = next((s for s in ex.step_ids if s not in state.completed and s not in state.shown), None)
    completed = _merge_completed(ex, state.completed, d, target_before, student_texts)
    new_steps = [s for s in completed if s not in state.completed]
    resolved = list(dict.fromkeys(completed + state.shown))  # a shown step no longer blocks the next one
    target = next((s for s in ex.step_ids if s not in resolved), None)
    mistake_step = _mistake_step(ex, d, target, student_texts) if has_mistake else target
    states_now: dict[str, StepState] = d.step_state_map()
    for s, st in list(states_now.items()):
        if st == "completat" and s not in completed:  # not accepted as completed: not progress either
            states_now[s] = state.step_states.get(s, "no_iniciat")
    states_now.update(dict.fromkeys(completed, "completat"))
    current = state.level_per_step.get(target, 0) if target else 0
    repeats = state.repetitions.get(target, 0) if target else 0

    asks_help = d.intent in STUCK_INTENTS or d.disorientation in ("encallat", "perdut")
    progress = bool(target) and STATE_RANK.get(states_now.get(target or "", "no_iniciat"), 0) > STATE_RANK.get(
        state.step_states.get(target or "", "no_iniciat"), 0
    )
    after_hint_here = state.last_step == target and state.last_action in HINT_ACTIONS
    working = d.disorientation == "en_cami" and states_now.get(target or "") == "en_curs"
    # A long step is done over several messages: while each one brings new work on it, the hints are enough. Without
    # that evidence, a student on track still gets some room before the level rises.
    advancing = working and d.intent in WORK_INTENTS and _new_words(d, target, student_texts)
    no_progress = (
        after_hint_here
        and not new_steps
        and not progress
        and not advancing
        and (not working or repeats >= REPEATS_WHILE_WORKING)
    )
    attempt = d.intent in WORK_INTENTS or bool(new_steps) or progress
    # Help abuse: without an attempt this turn, the level only climbs after repeating it once at the same level.
    earned = attempt or repeats >= 2 or current == 0
    stuck = asks_help and earned
    no_progress = no_progress and earned
    level = hint_level(current, d.disorientation, stuck or no_progress) if target else 0
    reasoned = d.intent == "mostra_treball" or bool(new_steps) or progress or target is None
    # A result only drives the turn when this message is about it: a request for help, a question or
    # frustration is answered as such even if the diagnosis also reports a result.
    proposes = d.proposed_result != "cap" and d.intent in ("proposa_resultat", "mostra_treball")
    return TurnReading(
        exercise=ex,
        diagnosis=d,
        before=state,
        student_texts=student_texts,
        known_mistakes=known_mistakes,
        has_mistake=has_mistake,
        target=target,
        mistake_step=mistake_step,
        completed=completed,
        new_steps=new_steps,
        states_now=states_now,
        evidence=_evidence(ex, d, state, student_texts),
        current=current,
        repeats=repeats,
        level=level,
        asks_help=asks_help,
        stuck=stuck,
        advancing=advancing,
        no_progress=no_progress,
        attempt=attempt,
        reasoned=reasoned,
        proposes=proposes,
        gave_result=state.result_given if d.proposed_result == "cap" else d.proposed_result == "correcte",
    )


def hint_level(current: int, disorientation: Disorientation, escalate: bool) -> int:
    """The single escalation rule shared by every step-targeted action."""
    level = current + 1 if (current > 0 and escalate) else current
    return min(MAX_HINT_LEVEL, max(BASE_LEVEL[disorientation], level, 1))


def _merge_completed(
    ex: Exercise, previous: Sequence[str], diagnosis: Diagnosis, upto: str | None, student_texts: Sequence[str]
) -> list[str]:
    """Steps completed after this message. A step the diagnosis marks completed is only accepted when the message
    shows work, up to `upto` (the target before this message) and past it while there is evidence: the diagnosis'
    word alone is not."""
    now = diagnosis.step_state_map()
    works = diagnosis.intent in WORK_INTENTS
    limit = len(ex.step_ids)
    if upto is not None:
        limit = _evidenced_limit(ex, previous, diagnosis, ex.step_ids.index(upto), student_texts)
    return [
        s
        for i, s in enumerate(ex.step_ids)
        if (s in previous and now.get(s) != "erroni") or (works and i <= limit and now.get(s) == "completat")
    ]


def _evidenced_limit(
    ex: Exercise, previous: Sequence[str], diagnosis: Diagnosis, upto: int, student_texts: Sequence[str]
) -> int:
    """The last of the steps after `upto` that the student did too: a run of steps marked completed, each with words
    of its own that the student really wrote. It ends at the first step without them."""
    now, quotes = diagnosis.step_state_map(), diagnosis.step_quotes()
    target = ex.step_ids[upto]
    if now.get(target) != "completat":
        return upto
    used = [squash(quotes.get(target, ""))]
    limit = upto
    for i in range(upto + 1, len(ex.step_ids)):
        step = ex.step_ids[i]
        if step in previous:
            limit = i
            continue
        quote = quotes.get(step, "")
        own = squash(quote)
        # The words kept from earlier messages come back joined as the prompt shows them: each part has its message.
        parts = quote.split(QUOTES_APART)
        written = all(any(quote_present(p, t, MIN_STEP_QUOTE) for t in student_texts) for p in parts)
        if now.get(step) != "completat" or not written or any(own in u or (u and u in own) for u in used):
            break
        used.append(own)
        limit = i
    return limit


def _mistake_step(ex: Exercise, diagnosis: Diagnosis, target: str | None, student_texts: Sequence[str]) -> str | None:
    """The step the mistake of the last message belongs to. The diagnosis marks steps wrong over the whole conversation,
    so one whose quote is in the last message comes first; with none marked wrong, the target."""
    if target is None:
        return None
    states, quotes = diagnosis.step_state_map(), diagnosis.step_quotes()
    wrong = [s for s in ex.step_ids if states.get(s) == "erroni"]
    last = student_texts[-1] if student_texts else ""
    now = [s for s in wrong if quote_present(quotes.get(s, ""), last, MIN_STEP_QUOTE)]
    return next(iter([*now, *wrong]), target)


def _new_words(diagnosis: Diagnosis, step: str | None, student_texts: Sequence[str]) -> bool:
    """Does the last message do part of the step in words the student had not written before?"""
    quote = diagnosis.step_quotes().get(step or "", "")
    return (
        bool(student_texts)
        and quote_present(quote, student_texts[-1], MIN_STEP_QUOTE)
        and not any(quote_present(quote, t, MIN_STEP_QUOTE) for t in student_texts[:-1])
    )


def _evidence(ex: Exercise, diagnosis: Diagnosis, state: SessionState, student_texts: Sequence[str]) -> dict[str, str]:
    """The student's own words on each step, kept for when the message that holds them is no longer in the prompt.
    Only words they really wrote. A long step is done in several messages: each diagnosis quotes its own part."""
    kept = dict(state.evidence)
    quotes = diagnosis.step_quotes()
    for step in ex.step_ids:
        for part in quotes.get(step, "").split(QUOTES_APART):
            quote = part.strip()[:MAX_QUOTE]
            if any(quote_present(quote, t, MIN_STEP_QUOTE) for t in student_texts):
                kept[step] = _with_quote(kept.get(step, ""), quote)
    return kept


def _with_quote(kept: str, quote: str) -> str:
    """The quotes of a step with one more, none inside another; without room for all, the oldest go."""
    own = squash(quote)
    parts = [p for p in kept.split(QUOTES_APART) if p]
    if any(own in squash(p) for p in parts):
        return kept
    parts = [p for p in parts if squash(p) not in own] + [quote]
    while len(QUOTES_APART.join(parts)) > MAX_EVIDENCE:
        parts.pop(0)
    return QUOTES_APART.join(parts)


def _states_result(ex: Exercise, text: str) -> bool:
    """Does the student's own text contain the expected result (its leak regexes, or a CAS-equivalent formula)?"""
    if any(re.search(p, text, re.IGNORECASE) for p in ex.result.leak_patterns):
        return True
    try:
        own = explain(ex.result.value, [ex.result.value], [])
        return bool(own) and len(explain(ex.result.value, [ex.result.value], [text])) < len(own)
    except Exception:
        # Any type: explain() lets every CAS error through. Not verified, so the result gate stays closed.
        return False
