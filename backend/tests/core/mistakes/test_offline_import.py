"""Documents written and reviewed outside the app (scripts/errades_offline.py): the review gates they pass
(domain/services/offline_review), how a verified document is put together (domain/services/assembly) and the use case
that stores them (application/offline_document_importer)."""

from pathlib import Path

import pytest

from core.mistakes.application.offline_document_importer import (
    OfflineDocumentImporter,
    OfflinePartedInput,
    OfflineWholeInput,
)
from core.mistakes.domain.entities.mistake_exercise import Verification
from core.mistakes.domain.exceptions import OfflineDocumentRejectedException
from core.mistakes.domain.services.assembly import parted_document, whole_document
from core.mistakes.domain.services.generation_checks import validate_generation
from core.mistakes.domain.services.offline_review import (
    NO_REVIEW,
    parted_review_problems,
    resolution_review_problems,
    whole_review_problems,
)
from core.mistakes.domain.services.part_checks import check_corruption
from core.mistakes.domain.services.parted_document import FlawedPart, parts_with
from core.mistakes.domain.values.llm_outputs import CorruptionDraft, PartReport, ResolutionReport, VerificationReport
from core.mistakes.domain.values.mistake_exercise_id import MistakeExerciseId
from core.mistakes.domain.values.reviewed_part import ReviewedPart
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from core.mistakes.infra.prompts import reference_hash
from core.mistakes.infra.reference_hasher import PromptReferenceHasher
from core.shared.llm.client import JsonObject
from tests.core.mistakes.builders import (
    PART2_ERROR,
    PART3_ERROR,
    FixedClock,
    draft,
    err,
    finding,
    gen,
    part_checked,
    problem_source,
    resolution,
    resolution_checked,
)

ERRORS = [err(2, "$x^4 \\ge x^4+y^2$"), err(3, "demostra que el límit existeix")]
FOUND = [finding(2, "$x^4 \\ge x^4+y^2$"), finding(3, "demostra que el límit existeix")]
PART_FOUND: dict[int, JsonObject] = {2: part_checked(finding(1, "x^4 \\ge")), 3: part_checked(finding(2, "és $1$"))}
NOW = 1_700_000_000.0


def report(findings: list[JsonObject], assessment: str = "bé") -> VerificationReport:
    return VerificationReport.model_validate({"problemes": findings, "valoracio": assessment})


def reviewed(
    part: int, error: JsonObject, found: JsonObject | None, reviewed_in: str = "lot.ver.1.json"
) -> ReviewedPart:
    clean = resolution()
    draft_ = CorruptionDraft.model_validate(error)
    check = check_corruption(clean.parts[part - 1].fragments, draft_, clean.first_fragment(part), "e1", False)
    assert check.mistake is not None, check.problems
    return ReviewedPart(
        part=part,
        fragments=check.flawed_fragments,
        mistake=check.mistake,
        report=None if found is None else PartReport.model_validate(found),
        reviewed_in=reviewed_in,
    )


def importer(directory: Path) -> OfflineDocumentImporter:
    return OfflineDocumentImporter(JsonFileMistakeSource(directory), PromptReferenceHasher(), FixedClock(NOW))


def whole_input(found: VerificationReport | None, errors: list[JsonObject] = ERRORS) -> OfflineWholeInput:
    return OfflineWholeInput(
        source=problem_source(), difficulty="normal", draft=draft(gen(errors)), report=found, batch="lot.json"
    )


def parted_input(
    resolution_report: JsonObject | None = None, parts: list[ReviewedPart] | None = None
) -> OfflinePartedInput:
    return OfflinePartedInput(
        source=problem_source(),
        difficulty="normal",
        resolution=resolution(),
        resolution_report=ResolutionReport.model_validate(resolution_report or resolution_checked()),
        resolution_reviewed_in="lot.net.ver.json",
        parts=parts
        or [reviewed(2, PART2_ERROR, PART_FOUND[2]), reviewed(3, PART3_ERROR, PART_FOUND[3], "lot.ver.2.json")],
        batch="lot.json",
    )


# The gates.


def test_a_whole_document_needs_its_code_gates_then_a_review_that_finds_every_error_and_nothing_else() -> None:
    check = validate_generation(draft(gen(ERRORS)), 2)
    assert whole_review_problems(check, report(FOUND)) == []
    assert whole_review_problems(check, None) == [NO_REVIEW]
    (missed,) = whole_review_problems(check, report(FOUND[:1]))
    assert "no l'ha detectat el verificador" in missed
    bad = validate_generation(draft(gen(ERRORS[:1])), 2)  # normal needs 2 errors
    problems = whole_review_problems(bad, None)
    assert problems[:-1] == bad.problems and bad.problems and problems[-1] == NO_REVIEW


def test_a_correct_resolution_needs_its_blind_check_and_names_where_it_was_looked_for() -> None:
    source, clean = problem_source(), resolution()
    assert resolution_review_problems(source, clean, ResolutionReport.model_validate(resolution_checked()), "x") == []
    assert resolution_review_problems(source, clean, None, "lot.net.ver.json") == [
        "no independent review of the correct resolution in lot.net.ver.json"
    ]
    failed = ResolutionReport.model_validate(resolution_checked(False))
    assert resolution_review_problems(source, clean, failed, "x")


def test_a_parted_document_says_what_each_review_lacks_in_order() -> None:
    source, clean = problem_source(), resolution()
    ok = [reviewed(2, PART2_ERROR, PART_FOUND[2]), reviewed(3, PART3_ERROR, PART_FOUND[3])]
    good = ResolutionReport.model_validate(resolution_checked())
    assert parted_review_problems(source, clean, good, "net", ok) == []
    parts = [reviewed(2, PART2_ERROR, None, "lot.ver.1.json"), reviewed(3, PART3_ERROR, part_checked())]
    problems = parted_review_problems(source, clean, None, "lot.net.ver.json", parts)
    assert problems[:2] == [
        "resolució: no independent review of the correct resolution in lot.net.ver.json",
        "part 2: no independent review in lot.ver.1.json",
    ]
    assert len(problems) > 2 and all(p.startswith("part 3: ") for p in problems[2:])  # the error was not found


# What a verified document is.


def test_a_whole_document_is_its_checked_generation_with_its_verification() -> None:
    check = validate_generation(draft(gen(ERRORS)), 2)
    verification = Verification(origin="x", assessment="bé")
    document = whole_document(problem_source(), "normal", check, verification, NOW)
    assert document.id == MistakeExerciseId.new(check.fragments, NOW) and document.created_at == NOW
    assert (document.source_id, document.source_kind, document.difficulty) == ("t2-4c", "problema", "normal")
    assert (document.fragments, document.mistakes) == (check.fragments, check.mistakes)
    assert document.verification == verification


def test_a_parted_document_is_the_resolution_with_its_flawed_parts_numbered_in_order() -> None:
    clean = resolution()
    parts = [reviewed(3, PART3_ERROR, None), reviewed(2, PART2_ERROR, None)]
    flawed = {p.part: FlawedPart(p.fragments, p.mistake, Verification(origin="x")) for p in parts}
    document = parted_document(problem_source(), "normal", clean, flawed, Verification(origin="y"), NOW)
    assert document.id == MistakeExerciseId.new(clean.fragments, NOW) and document.created_at == NOW
    assert document.parts == parts_with(clean, flawed)
    assert [p.mistake.id for p in document.parts if p.mistake] == ["e1", "e2"]
    assert document.verification.origin == "y" and document.source_kind == "problema"


# The use case.


async def test_a_reviewed_whole_document_is_stored_with_its_review_and_reference(tmp_path: Path) -> None:
    exercise = await importer(tmp_path).import_whole(whole_input(report(FOUND)))
    assert JsonFileMistakeSource(tmp_path).load_all() == [exercise]
    assert exercise.verification == Verification(
        origin="offline",
        batch="lot.json",
        assessment="bé",
        findings=report(FOUND).findings,
        reference_hash=reference_hash(problem_source()),
    )
    check = validate_generation(draft(gen(ERRORS)), 2)
    assert exercise == whole_document(problem_source(), "normal", check, exercise.verification, NOW)


@pytest.mark.parametrize(
    ("document", "problem"),
    [
        (whole_input(None), NO_REVIEW),
        (whole_input(report(FOUND[:1])), "no l'ha detectat el verificador"),
        (whole_input(report(FOUND[:1]), ERRORS[:1]), "calen exactament 2 errors"),
    ],
)
async def test_a_whole_document_that_fails_a_gate_is_not_stored(
    tmp_path: Path, document: OfflineWholeInput, problem: str
) -> None:
    with pytest.raises(OfflineDocumentRejectedException) as e:
        await importer(tmp_path).import_whole(document)
    assert any(problem in p for p in e.value.problems)
    assert JsonFileMistakeSource(tmp_path).load_all() == []


async def test_a_reviewed_parted_document_is_stored_with_each_review(tmp_path: Path) -> None:
    document = await importer(tmp_path).import_parted(parted_input())
    assert JsonFileMistakeSource(tmp_path).load_all() == [document]
    reference = reference_hash(problem_source())
    assert document.verification.origin == "offline" and document.verification.reference_hash == reference
    assert document.verification.assessment == "ok"
    flawed = [p for p in document.parts if p.verification is not None]
    assert [p.mistake.id for p in flawed if p.mistake] == ["e1", "e2"]
    assert all(p.verification and p.verification.batch == "lot.json" for p in flawed)
    assert [p.verification.findings for p in flawed if p.verification] == [
        PartReport.model_validate(PART_FOUND[2]).findings,
        PartReport.model_validate(PART_FOUND[3]).findings,
    ]


async def test_a_parted_document_missing_a_review_is_not_stored(tmp_path: Path) -> None:
    parts = [reviewed(2, PART2_ERROR, PART_FOUND[2]), reviewed(3, PART3_ERROR, None, "lot.ver.2.json")]
    with pytest.raises(OfflineDocumentRejectedException) as e:
        await importer(tmp_path).import_parted(parted_input(parts=parts))
    assert e.value.problems == ["part 3: no independent review in lot.ver.2.json"]
    assert JsonFileMistakeSource(tmp_path).load_all() == []
