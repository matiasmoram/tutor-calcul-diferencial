"""Deterministic pedagogical policy: an explicit state machine over the session.

Takes the structured diagnosis of the LAST student message and the accumulated session state, and decides WHAT
the tutor may do this turn. The LLM that writes the reply never chooses the action or the hint level. It only
phrases the plan, and it only sees the content the plan allows.

The message is read (`turn_reading`), a plan is chosen (`plan_choice`), and what the plan opens is gated
(`content_gate`); here they are put together and the session moves on.

Invariants (each has a test):
- Progress: a student who neither completes nor advances a step after a hint gets a higher level next time;
  every step-targeted action uses the same escalation rule.
- No oracle: a guess without reasoning in the same message is neither confirmed nor denied, whatever was worked
  out earlier (until every step is resolved).
- Evidence: a step only becomes completed in a message that shows work, and only up to the current target, or past
  it while the words quoted for each step are really the student's; the conclusion is never stated in the turn in
  which the last steps were first completed, unless the student had already given the right result.
- A result the code recognises in the student's message is never called wrong.
- Closing needs a work intent and reasoning in the message (or every step resolved), and the right result in it, or
  given earlier and not contradicted since, when this message completes the last step: a result that only lacked its
  justification is not asked for again. It is terminal: after `tancar` the session stays closed.
- The result gate only lifts once the student's own text contains the result (regex or CAS), never on the
  diagnosis' word alone.
- No dead end: the same mistake repeated at the top of the ladder (or a request for the solution after an attempt)
  shows the step; with every step resolved, a mistake repeated (or one the student is stuck on) shows the conclusion.
- A mistake is questioned on its own step, not on the first one left: a plan that questions one step and aims at
  another cannot be written (every draft either opens a later step or ignores the mistake). Its ladder is that step's,
  and the unresolved steps before it stay closed. On a step already shown it is still questioned there, with the step in
  sight, until the student asks for help: then the hints go on with the first step left.
- Non-hint actions (concept questions, redirections) never move the hint ladder.
- A regex never vetoes content the plan allows (completed or shown steps, the target's detail from level 3,
  the student's own words).
- Anti-gaming (help abuse, as in Cognitive Tutors): bare requests for help without any attempt climb the ladder
  at half speed, and the full step is only shown after the student has tried something.
"""

from collections.abc import Sequence
from typing import NamedTuple

from core.course.domain.entities.exercise import Exercise
from core.tutoring.domain.services.content_gate import with_leak_gates
from core.tutoring.domain.services.plan_choice import choose_plan, choose_plan_without_closing
from core.tutoring.domain.services.turn_reading import HINT_ACTIONS, TurnReading, read_turn
from core.tutoring.domain.values.diagnosis import Diagnosis, StepState
from core.tutoring.domain.values.plan import TEACHER_MOVES, Action, Plan
from core.tutoring.domain.values.session_state import SessionState

CLOSING_ACTIONS: tuple[Action, ...] = ("tancar", "mostrar_conclusio")


class Decision(NamedTuple):
    plan: Plan
    state: SessionState


def decide(ex: Exercise, diagnosis: Diagnosis, state: SessionState, student_texts: Sequence[str] = ()) -> Decision:
    turn = read_turn(ex, diagnosis, state, student_texts)
    return _decision(turn, choose_plan(turn))


def decide_without_closing(
    ex: Exercise, diagnosis: Diagnosis, state: SessionState, student_texts: Sequence[str]
) -> Decision:
    """The decision for a message the diagnosis takes for the solution and the guard does not confirm. Nothing of that
    diagnosis counts: the steps it gave for done would open the result on the next request for help."""
    known: dict[str, StepState] = {**state.step_states, **{s: "completat" for s in state.completed}}
    turn = read_turn(ex, diagnosis.refuted(known), state, student_texts)
    return _decision(turn, choose_plan_without_closing(turn))


def _decision(turn: TurnReading, chosen: Plan) -> Decision:
    plan = _with_manner(chosen, turn.diagnosis)
    after = _next_state(turn, plan)
    return Decision(with_leak_gates(turn.exercise, plan, after, turn.student_texts), after)


def _with_manner(plan: Plan, diagnosis: Diagnosis) -> Plan:
    """The tone and the teacher move that go with the plan."""
    discouraged = diagnosis.intent == "frustracio" or diagnosis.disorientation == "perdut"
    tells = plan.action == "pista" and plan.hint_level >= 3
    return plan.model_copy(
        update={
            "tone": "empatic" if discouraged else plan.tone,
            "move": "Telling" if tells else TEACHER_MOVES[plan.action],
        }
    )


def _next_state(turn: TurnReading, plan: Plan) -> SessionState:
    state = turn.before
    closes = plan.action in CLOSING_ACTIONS
    now_shown = plan.target_step if plan.action == "mostrar_pas" else None
    shown = [*state.shown, *([now_shown] if now_shown and now_shown not in state.shown else [])]
    level_per_step = dict(state.level_per_step)
    repetitions = dict(state.repetitions)
    hint_step = plan.target_step if plan.action in HINT_ACTIONS else None
    if hint_step is not None:
        previous = level_per_step.get(hint_step, 0)
        same = state.last_step == hint_step and plan.hint_level == previous
        # A turn of new work is no failed hint: it does not bring the next level closer.
        given = repetitions.get(hint_step, 0) + (0 if turn.advancing else 1)
        repetitions[hint_step] = given if same else 1
        level_per_step[hint_step] = max(previous, plan.hint_level)
    mistakes_seen = dict(state.mistakes_seen)
    if plan.target_mistake:
        mistakes_seen[plan.target_mistake] = mistakes_seen.get(plan.target_mistake, 0) + 1

    return SessionState(
        completed=list(turn.exercise.step_ids) if closes else turn.completed,
        level_per_step=level_per_step,
        turns=state.turns + 1,
        closed=state.closed or closes,
        last_step=hint_step if hint_step is not None else state.last_step,
        last_action=plan.action,
        step_states=turn.states_now,
        shown=shown,
        mistakes_seen=mistakes_seen,
        repetitions=repetitions,
        result_confirmed=state.result_confirmed or plan.action == "tancar" or plan.result_stated_by_student,
        student_attempts=state.student_attempts + (1 if turn.attempt else 0),
        result_given=turn.gave_result,
        evidence=turn.evidence,
    )
