"""The "troba l'error" documents a solution sheet gives by itself (domain/services/authored_document) and the use case
that writes them in place of those it gave before (application/authored_documents_importer)."""

import random
from pathlib import Path

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise, Slip
from core.mistakes.application.authored_documents_importer import AuthoredDocumentsImporter
from core.mistakes.domain.entities.mistake_exercise import Verification
from core.mistakes.domain.services.authored_document import (
    ORIGIN,
    authored_document,
    authored_seed,
    sheet_documents,
)
from core.mistakes.domain.values.mistake_source import ProblemSource
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from core.mistakes.infra.prompts import reference_hash
from core.mistakes.infra.reference_hasher import PromptReferenceHasher
from tests.core.mistakes.builders import COURSE, FixedClock, parted, solution

NOW = 1_700_000_000.0
# t2-4c with two of its mistakes said as they read on paper: in the steps "acotar" and "concloure".
SLIPS = {
    "fita_incorrecta": Slip(step_id="acotar", original="la funció val $0$", new="la funció val $1$", kind="calcul"),
    "conclou_no_existeix": Slip(
        step_id="concloure", original="El límit és $0$", new="El límit no existeix", kind="conclusio"
    ),
}
# An equivalent rewriting of the correct text: no error.
EQUIVALENT = Slip(step_id="acotar", original="$x=0$", new="$0=x$", kind="calcul")


def slipped(slips: dict[str, Slip] = SLIPS) -> tuple[Course, Exercise]:
    """The course with t2-4c given `slips`, and that sheet."""
    ex = COURSE.exercise("t2-4c")
    mistakes = [m.model_copy(update={"slip": slips.get(m.id)}) for m in ex.common_mistakes]
    sheet = ex.model_copy(update={"common_mistakes": mistakes})
    return COURSE.model_copy(update={"exercises": COURSE.exercises | {sheet.id: sheet}}), sheet


def test_the_seed_of_a_sheet_document_depends_only_on_the_sheet_and_the_difficulty() -> None:
    assert authored_seed("t2-4c", "normal") == authored_seed("t2-4c", "normal")
    assert (
        len({authored_seed("t2-4c", "normal"), authored_seed("t2-4c", "facil"), authored_seed("t2-5", "normal")}) == 3
    )


def test_a_sheet_gives_one_document_for_each_difficulty_it_can_make_always_the_same() -> None:
    course, sheet = slipped()
    source = ProblemSource.of(course, sheet)
    given = sheet_documents(source, NOW, "hash")
    assert given.problems == []
    assert [(d.difficulty, d.n_mistakes) for d in given.documents] == [("facil", 1), ("normal", 2)]
    for d in given.documents:
        rng = random.Random(authored_seed("t2-4c", d.difficulty))
        assert d == authored_document(source, d.difficulty, rng, NOW, "hash")
        assert d.verification.origin == ORIGIN and d.verification.reference_hash == "hash"
    assert sheet_documents(source, NOW, "hash") == given


def test_what_a_sheet_cannot_make_is_said_once_and_the_rest_is_made() -> None:
    course, sheet = slipped(SLIPS | {"fita_incorrecta": EQUIVALENT})
    given = sheet_documents(ProblemSource.of(course, sheet), NOW, "hash")
    assert [d.difficulty for d in given.documents] == ["facil"]
    (problem,) = given.problems
    assert "l'error fita_incorrecta" in problem and "és equivalent" in problem


def test_a_sheet_without_slips_gives_nothing_and_says_nothing() -> None:
    given = sheet_documents(ProblemSource.of(COURSE, COURSE.exercise("t2-4c")), NOW, "hash")
    assert given.documents == [] and given.problems == []


def test_the_store_lists_and_deletes_the_documents_of_a_source(tmp_path: Path) -> None:
    files = JsonFileMistakeSource(tmp_path)
    kept, other = solution(), parted()
    files.save(kept)
    files.save(other)
    files.save(solution().model_copy(update={"source_id": "t2-5"}))
    assert files.of_source("t2-4c") == [kept, other]
    files.delete(other)
    assert files.of_source("t2-4c") == [kept] and len(files.load_all()) == 2


async def test_importing_a_sheet_replaces_only_the_documents_it_gave_before(tmp_path: Path) -> None:
    course, _ = slipped()
    files = JsonFileMistakeSource(tmp_path)
    reviewed = solution()  # written and reviewed otherwise: stays
    before = parted("0000000000cc").model_copy(update={"verification": Verification(origin=ORIGIN)})
    files.save(reviewed)
    files.save(before)
    importer = AuthoredDocumentsImporter(course, files, PromptReferenceHasher(), FixedClock(NOW))
    written = await importer.replace("t2-4c")
    assert [(d.difficulty, d.n_mistakes) for d in written] == [("facil", 1), ("normal", 2)]
    source = ProblemSource.of(course, course.exercise("t2-4c"))
    assert written == sheet_documents(source, NOW, reference_hash(source)).documents
    stored = files.of_source("t2-4c")
    assert reviewed in stored and before not in stored and all(d in stored for d in written) and len(stored) == 3
    assert await importer.replace("t2-4c") == written and len(files.of_source("t2-4c")) == 3
