"""What the tutor may say this turn: the content and the theory a plan opens, and the leaks that would give away more."""

import re
from collections.abc import Sequence

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.course.domain.entities.theory_item import TheoryItem
from core.course.domain.values.theory_ref import TheoryRef
from core.shared.domain.ids import TheoryItemId
from core.tutoring.domain.values.plan import Plan
from core.tutoring.domain.values.session_state import SessionState

# One side of a fraction typed with a slash: a number, a letter with its power, a root or a parenthesis. What goes on
# after it (x/2^3, 9/8.5, a date) is another value, so it is left as typed.
_SIDE = r"(\d+|[A-Za-z](?:\^(?:\d|\{\d+\}))?|\\sqrt\s*(?:\d|\{[^{}]*\})|\([^()]*\))"
_SLASH_FRACTION = re.compile(rf"(?<![\w}}^./]){_SIDE}\s*/\s*{_SIDE}(?!\s*[\^!/_({{]|\w|[.,]\d)")


def with_leak_gates(ex: Exercise, plan: Plan, after: SessionState, student_texts: Sequence[str]) -> Plan:
    """`after`: the state this turn leads to. What a higher level already told the student is not a leak."""
    allow_result = plan.may_state_result or after.result_confirmed
    opened = [*after.completed, *after.shown]
    level = max(plan.hint_level, after.level_per_step.get(plan.target_step or "", 0))
    return plan.model_copy(
        update={
            "forbidden_patterns": _forbidden_patterns(ex, plan.target_step, level, allow_result, opened, student_texts),
            "forbidden_texts": _forbidden_texts(ex, plan.target_step, level, allow_result, opened),
        }
    )


def _forbidden_patterns(
    ex: Exercise,
    target: str | None,
    level: int,
    allow_result: bool,
    opened: Sequence[str],
    student_texts: Sequence[str],
) -> list[str]:
    """Leak regexes for this turn, minus any that would veto content the plan allows."""
    patterns: list[str] = [] if allow_result else list(ex.result.leak_patterns)
    if target is not None:
        idx = ex.step_ids.index(target)
        for i, other in enumerate(ex.steps):
            if i > idx or (i < idx and other.id not in opened):
                patterns += other.leak_patterns
        if level < 3:
            patterns += ex.step(target).leak_patterns
    allowed = _allowed_texts(ex, target, level, opened, student_texts, allow_result)
    return [p for p in dict.fromkeys(patterns) if not any(re.search(p, t, re.IGNORECASE) for t in allowed)]


def _allowed_texts(
    ex: Exercise,
    target: str | None,
    level: int,
    opened: Sequence[str],
    student_texts: Sequence[str],
    allow_result: bool,
) -> list[str]:
    texts = [ex.step(s).detail for s in dict.fromkeys(opened)]
    if target is not None and level >= 3:
        texts.append(ex.step(target).detail)
    if allow_result:
        texts.append(ex.result.value)
    return [*texts, *student_texts, *map(_with_latex_fractions, student_texts)]


def _with_latex_fractions(text: str) -> str:
    """The student types 9/8 and the tutor writes \\frac{9}{8}: repeating it gives nothing away."""
    return _SLASH_FRACTION.sub(lambda m: rf"\frac{{{_unwrapped(m[1])}}}{{{_unwrapped(m[2])}}}", text)


def _unwrapped(side: str) -> str:
    return side[1:-1] if side.startswith("(") else side


def _forbidden_texts(
    ex: Exercise, target: str | None, level: int, allow_result: bool, opened: Sequence[str]
) -> list[str]:
    """Same gate as the regexes, as texts: their formulas are compared by value, not by spelling."""
    texts = [] if allow_result else [ex.result.value]
    if target is not None:
        texts += [s.detail for s in ex.steps if s.id != target and s.id not in opened]
        if level < 3:
            texts.append(ex.step(target).detail)
    return texts


def allowed_content(ex: Exercise, plan: Plan, completed: Sequence[str], shown: Sequence[str] = ()) -> str:
    """The ONLY solution content the reply stage gets to see."""
    parts: list[str] = []
    done = [ex.step(s) for s in dict.fromkeys([*completed, *shown])]
    if done:
        # A closing opens the whole solution, whoever did each step.
        closing = plan.action == "tancar"
        parts.append("Passos de la solució:" if closing else "Passos que l'alumne JA té resolts (pots referir-t'hi):")
        parts += [f"  - {s.title}: {s.detail}" for s in done]
    # To a student on track the question is answered with what they wrote: with the next step in sight, the writer steers
    # the answer to it.
    answers_only = plan.action == "explicar_concepte" and plan.hint_level == 0
    if plan.target_step and not answers_only:
        s = ex.step(plan.target_step)
        parts.append(f"PAS OBJECTIU: {s.title}")
        if plan.hint_level >= 1:
            parts.append(f"  objectiu: {s.objective}")
        if plan.hint_level >= 2:
            parts.append(f"  idea: {s.idea}")
        if plan.hint_level >= 3:
            parts.append(f"  detall: {s.detail}")
    if plan.mistake_text:
        parts.append(f"ERROR DE L'ALUMNE (no l'anomenis directament): {plan.mistake_text}")
    if plan.suggested_question:
        parts.append(f"Pregunta socràtica suggerida (pots adaptar-la): {plan.suggested_question}")
    if plan.may_state_result:
        parts.append(f"RESULTAT: {ex.result.value}")
    return "\n".join(parts) if parts else "(cap contingut de la solució)"


def allowed_theory(
    course: Course, ex: Exercise, plan: Plan, completed: Sequence[str], reached: int = 0
) -> list[TheoryItem]:
    """Theory items the reply stage may see and cite this turn. `reached`: the hint level already given on the step.

    Naming a theorem names the strategy, so a step's theory follows the same gate as its idea (hint level >= 2).
    Items that solve this very exercise are never included."""
    refs: list[TheoryRef] = list(ex.theory)
    if plan.action in ("tancar", "despres_de_tancar"):
        refs += [r for s in ex.steps for r in s.theory]
    else:
        refs += [r for s in completed for r in ex.step(s).theory]
        if plan.target_step and max(plan.hint_level, reached) >= 2:
            refs += ex.step(plan.target_step).theory
    refs += [TheoryRef(t) for t in plan.extra_theory]
    reserved = course.reserved_ids(ex)
    ids: list[TheoryItemId] = [
        i for i in dict.fromkeys(r.item_id for r in refs) if i in course.theory and i not in reserved
    ]
    return [course.theory[i] for i in ids]
