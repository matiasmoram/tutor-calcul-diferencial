"""Validate solution sheets: structure, theory references, leak regexes, LaTeX delimiters, and the computations the
sheets declare (`comprovacions`), which sympy must confirm.

    python scripts/check_fitxes.py   # every list in backend/exercicis/

Problems name the authored (Catalan) YAML fields. Exit code 1 if any problem is found, or if the content does
not load (the course loader rejects duplicate ids and unknown theory references outright).
"""

import sys
from collections.abc import Sequence

from pydantic import ValidationError

from core.course.domain.entities.exercise import Exercise
from core.course.domain.exceptions import InvalidCourseContentException
from core.course.domain.services.sheet_checks import authoring_problems as problems_of
from core.course.domain.services.sheet_checks import check_failures, declared_checks
from core.course.infra.yaml_course_source import YamlCourseSource
from core.shared.math.infra.sympy_pool import SympyCheckPool
from settings import BACKEND_DIR

EXERCISES_DIR = BACKEND_DIR / "exercicis"
THEORY_DIR = BACKEND_DIR / "teoria"
CHECK_TIMEOUT_S = 60.0


def run_checks(exercises: Sequence[Exercise]) -> list[str]:
    """Every declared computation, in sympy workers (`sheet_checks.check_failures` says which are problems)."""
    checks = declared_checks(exercises)
    if not checks:
        return []
    pool = SympyCheckPool(max_workers=4, timeout_s=CHECK_TIMEOUT_S, memory_limit_mb=0)
    try:
        results = pool.evaluate_blocking([c for _, c in checks])
    finally:
        pool.close()
    return check_failures(checks, results)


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
