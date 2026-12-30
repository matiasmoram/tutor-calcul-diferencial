"""The verification gates of the live pipeline on the independent reviews of the documents written outside the app
(scripts/errades_offline.py): what keeps a document from being stored."""

from collections.abc import Sequence

from core.mistakes.domain.services.generation_checks import GenerationCheck, compare_verification
from core.mistakes.domain.services.part_checks import part_verification_problems, resolution_verification_problems
from core.mistakes.domain.values.llm_outputs import ResolutionReport, VerificationReport
from core.mistakes.domain.values.mistake_source import MistakeSource, TheorySource
from core.mistakes.domain.values.resolution import Resolution
from core.mistakes.domain.values.reviewed_part import ReviewedPart

NO_REVIEW = "no independent review for this document"


def whole_review_problems(check: GenerationCheck, report: VerificationReport | None) -> list[str]:
    """Of a "sencer" document: the problems of its code gates (`check`), then those of its blind check, which must
    find every declared error and nothing else."""
    if report is None:
        return [*check.problems, NO_REVIEW]
    return [*check.problems, *compare_verification(check.mistakes, report.findings, check.fragments)]


def resolution_review_problems(
    source: MistakeSource, resolution: Resolution, report: ResolutionReport | None, reviewed_in: str
) -> list[str]:
    """Stage A's blind check of a correct resolution, judged as the live pipeline judges it."""
    if report is None:
        return [f"no independent review of the correct resolution in {reviewed_in}"]
    return resolution_verification_problems(resolution, report, isinstance(source, TheorySource))


def parted_review_problems(
    source: MistakeSource,
    resolution: Resolution,
    report: ResolutionReport | None,
    reviewed_in: str,
    parts: Sequence[ReviewedPart],
) -> list[str]:
    """Of a "per_parts" document that passed the code gates: stage A's blind check of its correct resolution, then
    each flawed part's, in order."""
    problems = [f"resolució: {p}" for p in resolution_review_problems(source, resolution, report, reviewed_in)]
    theory = isinstance(source, TheorySource)
    for p in parts:
        if p.report is None:
            problems.append(f"part {p.part}: no independent review in {p.reviewed_in}")
            continue
        issues = part_verification_problems(
            p.mistake,
            resolution.first_fragment(p.part),
            resolution.parts[p.part - 1].fragments,
            p.fragments,
            p.report,
            statement=theory and p.part == 1,
        )
        problems += [f"part {p.part}: {i}" for i in issues]
    return problems
