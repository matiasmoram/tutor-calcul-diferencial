from pydantic import BaseModel

from core.mistakes.domain.entities.mistake_exercise import MistakeExercise, Verification
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.exceptions import OfflineDocumentRejectedException
from core.mistakes.domain.ports import PregeneratedMistakeStore, ReferenceHasher
from core.mistakes.domain.services.assembly import parted_document, whole_document
from core.mistakes.domain.services.generation_checks import validate_generation
from core.mistakes.domain.services.offline_review import parted_review_problems, whole_review_problems
from core.mistakes.domain.services.parted_document import FlawedPart
from core.mistakes.domain.values.difficulty import MISTAKES_PER_DIFFICULTY, Difficulty
from core.mistakes.domain.values.llm_outputs import GenerationDraft, ResolutionReport, VerificationReport
from core.mistakes.domain.values.mistake_source import MistakeSource, TheorySource
from core.mistakes.domain.values.resolution import Resolution
from core.mistakes.domain.values.reviewed_part import ReviewedPart
from core.shared.domain.clock import Clock

ORIGIN = "offline"


class OfflineWholeInput(BaseModel):
    """A "sencer" document as its writer gave it, and its independent review (None when there is none)."""

    source: MistakeSource
    difficulty: Difficulty
    draft: GenerationDraft
    report: VerificationReport | None
    batch: str  # the batch it came in, recorded with it


class OfflinePartedInput(BaseModel):
    """A "per_parts" document whose correct resolution and flawed parts passed the code gates (stages A and B), and
    the independent reviews of them."""

    source: MistakeSource
    difficulty: Difficulty
    resolution: Resolution
    resolution_report: ResolutionReport | None
    resolution_reviewed_in: str  # where its review was looked for: named when there is none
    parts: list[ReviewedPart]
    batch: str


class OfflineDocumentImporter:
    """Stores a document written and reviewed outside the app only if it passes the gates of the pipeline it stands
    for, put together as the live generators put theirs, with the hash of the reference it was reviewed against."""

    def __init__(self, store: PregeneratedMistakeStore, references: ReferenceHasher, clock: Clock) -> None:
        self._store = store
        self._references = references
        self._clock = clock

    async def import_whole(self, document: OfflineWholeInput) -> MistakeExercise:
        """The code gates of `MistakeExerciseGenerator` on the draft, then its verification gate on the review."""
        n = MISTAKES_PER_DIFFICULTY[document.difficulty]
        check = validate_generation(document.draft, n, isinstance(document.source, TheorySource))
        problems = whole_review_problems(check, document.report)
        if problems:
            raise OfflineDocumentRejectedException(problems)
        assert document.report is not None  # the gates reject a document without its review
        verification = self._verification(document.source, document.report, document.batch)
        exercise = whole_document(document.source, document.difficulty, check, verification, self._clock.now())
        self._store.save(exercise)
        return exercise

    async def import_parted(self, document: OfflinePartedInput) -> PartedMistakeExercise:
        """The verification gates of `PartedMistakeExerciseGenerator`'s stage A and of each flawed part."""
        problems = parted_review_problems(
            document.source,
            document.resolution,
            document.resolution_report,
            document.resolution_reviewed_in,
            document.parts,
        )
        if problems:
            raise OfflineDocumentRejectedException(problems)
        flawed: dict[int, FlawedPart] = {}
        for p in document.parts:
            assert p.report is not None  # the gates reject a part without its review
            flawed[p.part] = FlawedPart(
                p.fragments, p.mistake, self._verification(document.source, p.report, document.batch)
            )
        assert document.resolution_report is not None
        verification = self._verification(document.source, document.resolution_report, document.batch)
        exercise = parted_document(
            document.source, document.difficulty, document.resolution, flawed, verification, self._clock.now()
        )
        self._store.save(exercise)
        return exercise

    def _verification(self, source: MistakeSource, report: VerificationReport, batch: str) -> Verification:
        return Verification(
            origin=ORIGIN,
            batch=batch,
            assessment=report.assessment,
            findings=report.findings,
            reference_hash=self._references.reference_hash(source),
        )
