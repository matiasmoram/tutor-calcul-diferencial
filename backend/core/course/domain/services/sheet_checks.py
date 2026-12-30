"""What a solution sheet must keep beyond what the loader enforces: its id, at least 2 steps and 2 common mistakes,
leak regexes that match the step they guard and nothing a hint shows, balanced `$`, known theory, and the computations
it declares confirmed by sympy. Problems name the authored (Catalan) YAML fields. scripts/check_fitxes.py runs them over
the sheets of the repository and scripts/ingest.py over a package before importing it."""

import re
from collections.abc import Sequence

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.shared.math.latex_vocabulary import dollars_balanced
from core.shared.math.sympy_checks import CheckResult, MathCheck

MIN_STEPS = 2
MIN_COMMON_MISTAKES = 2
# Step fields as the YAML names them -> entity attribute.
STEP_FIELDS = {"titol": "title", "objectiu": "objective", "idea": "idea", "detall": "detail"}
HINT_FIELDS = ("objectiu", "idea")

type DeclaredCheck = tuple[str, MathCheck]  # exercise id, the computation


def _squashed(text: str) -> str:
    return re.sub(r"\W+", "", text)


def authoring_problems(ex: Exercise, course: Course) -> list[str]:
    """`sheet_problems`, and a sheet must cite some theory."""
    out = sheet_problems(ex, course)
    if not ex.all_refs():
        out.append("cites no theory at all (add the definitions/results it uses)")
    return out


def sheet_problems(ex: Exercise, course: Course) -> list[str]:
    """Everything but the theory, which a topic without notes does not have."""
    out: list[str] = []
    if ex.id != f"t{ex.topic}-{ex.problem}{ex.part or ''}":
        out.append(f"id must be t{ex.topic}-{ex.problem}{ex.part or ''}, got {ex.id!r}")
    if ex.preamble.strip() and _squashed(ex.statement) in _squashed(ex.preamble):
        out.append("preambul repeats enunciat: the student reads the statement twice")
    if len(ex.steps) < MIN_STEPS:
        out.append(f"needs at least {MIN_STEPS} steps")
    if len(ex.common_mistakes) < MIN_COMMON_MISTAKES:
        out.append(f"needs at least {MIN_COMMON_MISTAKES} common errors")
    texts = {"enunciat": ex.statement, "preambul": ex.preamble, "resultat": ex.result.value}
    for p in ex.steps:
        texts |= {f"{p.id}.{k}": getattr(p, attr) for k, attr in STEP_FIELDS.items()}
        if p.leak_patterns and not any(re.search(r, p.detail, re.IGNORECASE) for r in p.leak_patterns):
            out.append(f"step {p.id}: no leak regex matches its own detall")
        for r in p.leak_patterns + ex.result.leak_patterns:
            for field in HINT_FIELDS:
                if re.search(r, getattr(p, STEP_FIELDS[field]), re.IGNORECASE):
                    out.append(f"step {p.id}: {field} matches banned regex {r!r}")
    for m in ex.common_mistakes:
        texts |= {f"error {m.id}": m.description + " " + m.question}
        if m.misconception is None:
            out.append(f"error {m.id}: no concepcio (one of backend/concepcions.yaml)")
        for r in ex.result.leak_patterns:
            if re.search(r, m.question, re.IGNORECASE):
                out.append(f"error {m.id}: Socratic question reveals the result ({r!r})")
        # The question is the fallback reply when every draft is rejected: if it matches a step's
        # banned content, the guard blocks it whenever that step is not yet allowed.
        for p in ex.steps:
            for r in p.leak_patterns:
                if re.search(r, m.question, re.IGNORECASE):
                    out.append(f"error {m.id}: Socratic question matches banned regex of step {p.id} ({r!r})")
    for name, text in texts.items():
        if not dollars_balanced(text):
            out.append(f"{name}: unbalanced $")
    for r in ex.all_refs():
        if r.item_id not in course.theory:
            out.append(f"unknown theory reference {r}")
    return out


def declared_checks(exercises: Sequence[Exercise]) -> list[DeclaredCheck]:
    """Every computation the sheets declare, in order, with its exercise."""
    return [(ex.id, c) for ex in exercises for c in ex.checks]


def check_failures(checks: Sequence[DeclaredCheck], results: Sequence[CheckResult]) -> list[str]:
    """The declared computations sympy did not confirm, given its results in the same order. One sympy cannot decide
    is a problem too: it verifies nothing."""
    return [
        f"{ex_id}: check «{c.description or c.expression}»: {r.status}"
        f"{f', sympy gives {r.computed}' if r.computed else ''}{f' ({r.detail})' if r.detail else ''}"
        for (ex_id, c), r in zip(checks, results, strict=True)
        if r.status != "ok"
    ]
