"""Validate solution sheets: structure, theory references, leak regexes, LaTeX delimiters, and the computations the
sheets declare (`comprovacions`), which sympy must confirm.

    python scripts/check_fitxes.py   # every list in backend/exercicis/

Problems name the authored (Catalan) YAML fields. Exit code 1 if any problem is found, or if the content does
not load (the course loader rejects duplicate ids and unknown theory references outright).
"""

import re
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.course.domain.exceptions import InvalidCourseContentException
from core.course.infra.yaml_course_source import YamlCourseSource
from core.shared.math.infra.sympy_pool import SympyCheckPool
from core.shared.math.latex_vocabulary import dollars_balanced
from settings import BACKEND_DIR

EXERCISES_DIR = BACKEND_DIR / "exercicis"
THEORY_DIR = BACKEND_DIR / "teoria"
CHECK_TIMEOUT_S = 60.0
# Step fields as the YAML names them -> entity attribute.
STEP_FIELDS = {"titol": "title", "objectiu": "objective", "idea": "idea", "detall": "detail"}
HINT_FIELDS = ("objectiu", "idea")


def problems_of(ex: Exercise, course: Course) -> list[str]:
    out = sheet_problems(ex, course)
    if not ex.all_refs():
        out.append("cites no theory at all (add the definitions/results it uses)")
    return out


def squashed(text: str) -> str:
    return re.sub(r"\W+", "", text)


def sheet_problems(ex: Exercise, course: Course) -> list[str]:
    """Everything but the theory, which a topic without notes does not have."""
    out: list[str] = []
    if ex.id != f"t{ex.topic}-{ex.problem}{ex.part or ''}":
        out.append(f"id must be t{ex.topic}-{ex.problem}{ex.part or ''}, got {ex.id!r}")
    if ex.preamble.strip() and squashed(ex.statement) in squashed(ex.preamble):
        out.append("preambul repeats enunciat: the student reads the statement twice")
    if len(ex.steps) < 2:
        out.append("needs at least 2 steps")
    if len(ex.common_mistakes) < 2:
        out.append("needs at least 2 common errors")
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


def run_checks(exercises: Sequence[Exercise]) -> list[str]:
    """Every declared computation, in sympy workers. One sympy cannot decide is a problem too: it verifies nothing."""
    checks = [(ex.id, c) for ex in exercises for c in ex.checks]
    if not checks:
        return []
    pool = SympyCheckPool(max_workers=4, timeout_s=CHECK_TIMEOUT_S, memory_limit_mb=0)
    try:
        results = pool.evaluate_blocking([c for _, c in checks])
    finally:
        pool.close()
    return [
        f"{ex_id}: check «{c.description or c.expression}»: {r.status}"
        f"{f', sympy gives {r.computed}' if r.computed else ''}{f' ({r.detail})' if r.detail else ''}"
        for (ex_id, c), r in zip(checks, results, strict=True)
        if r.status != "ok"
    ]


def main() -> int:
    try:
        course = YamlCourseSource(EXERCISES_DIR, THEORY_DIR).load()
    except (InvalidCourseContentException, ValidationError) as e:
        print(f"the content does not load: {e}")
        return 1

    bad = 0
    for ex in course.exercises.values():
        for p in problems_of(ex, course):
            print(f"{ex.id}: {p}")
            bad += 1
    for p in run_checks(list(course.exercises.values())):
        print(p)
        bad += 1
    n_checks = sum(len(ex.checks) for ex in course.exercises.values())
    print(f"{len(course.exercises)} exercises and {n_checks} computations checked, {bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
