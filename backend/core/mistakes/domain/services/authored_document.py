"""A "Pas a pas" document built from a solution sheet alone: the parts are the sheet's steps as authored, the errors
are its catalogued mistakes that say how they read on paper (`Slip`). No model writes or checks anything, so the same
code gates as the model pipeline apply (part_checks), plus one only code can give: the error is not an equivalent
rewriting of the correct text."""

import hashlib
import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from core.course.domain.entities.exercise import CommonMistake, Exercise, Slip
from core.mistakes.domain.entities.mistake_exercise import DeclaredMistake, Verification
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.exceptions import AuthoredDocumentException
from core.mistakes.domain.services.locate import occurrences, selectable_span
from core.mistakes.domain.services.part_checks import MAX_FRAGMENTS_PER_PART, check_corruption, check_resolution
from core.mistakes.domain.services.parted_document import FlawedPart, parts_with
from core.mistakes.domain.values.difficulty import MISTAKES_PER_DIFFICULTY, Difficulty
from core.mistakes.domain.values.llm_outputs import (
    SEVERITY_ERROR,
    CorruptionDraft,
    DraftEdit,
    DraftPart,
    ResolutionDraft,
    VerifierFinding,
)
from core.mistakes.domain.values.mistake_exercise_id import MistakeExerciseId
from core.mistakes.domain.values.mistake_source import ProblemSource
from core.shared.math import latex_cas

ORIGIN = "autor"
# A sentence end outside formulas: a stop followed by a space and something that starts a sentence.
_FORMULA = re.compile(r"\$[^$]*\$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Þ$(])")
_ABBREVIATION = re.compile(r"\b(?:p\. ?ex|etc|vs|cf|pàg|núm|resp)\.$", re.IGNORECASE)


def split_fragments(text: str) -> list[str]:
    """The sentences of a step's detail, joined into at most as many fragments as a part may have."""
    flat = re.sub(r"\s+", " ", text).strip()
    masked = _FORMULA.sub(lambda m: "x" * len(m.group()), flat)
    cuts = [m for m in _SENTENCE_END.finditer(masked) if not _ABBREVIATION.search(masked[: m.start()])]
    bounds = [0, *(c.end() for c in cuts)]
    sentences = [flat[a:b].strip() for a, b in zip(bounds, [*bounds[1:], len(flat)], strict=True)]
    size = -(-len(sentences) // MAX_FRAGMENTS_PER_PART)  # sentences per fragment, rounded up
    return [" ".join(sentences[i : i + size]) for i in range(0, len(sentences), size)]


def slips(ex: Exercise) -> list[tuple[CommonMistake, Slip]]:
    return [(m, m.slip) for m in ex.common_mistakes if m.slip is not None]


def possible_difficulties(ex: Exercise) -> list[Difficulty]:
    """One error per part: a difficulty needs as many steps with a slip as it has errors."""
    steps = {slip.step_id for _, slip in slips(ex)}
    return [d for d, n in MISTAKES_PER_DIFFICULTY.items() if len(ex.steps) >= 2 and len(steps) >= n]


@dataclass(frozen=True)
class SheetDocuments:
    documents: list[PartedMistakeExercise]
    problems: list[str]  # why the sheet cannot make the others, each once


def authored_seed(exercise_id: str, difficulty: Difficulty) -> int:
    """The draw of a sheet's document: the same sheet always picks the same errors."""
    return int(hashlib.sha256(f"{exercise_id}:{difficulty}".encode()).hexdigest()[:8], 16)


def sheet_documents(source: ProblemSource, now: float, reference_hash: str) -> SheetDocuments:
    """Every document the sheet gives by itself, one for each of its `possible_difficulties`."""
    documents: list[PartedMistakeExercise] = []
    problems: list[str] = []
    for difficulty in possible_difficulties(source.exercise):
        rng = random.Random(authored_seed(source.exercise.id, difficulty))
        try:
            documents.append(authored_document(source, difficulty, rng, now, reference_hash))
        except AuthoredDocumentException as e:
            problems += e.reasons
    return SheetDocuments(documents, list(dict.fromkeys(problems)))


def authored_document(
    source: ProblemSource, difficulty: Difficulty, rng: random.Random, now: float, reference_hash: str
) -> PartedMistakeExercise:
    """Raises AuthoredDocumentException with every reason the sheet cannot make this document."""
    ex = source.exercise
    if difficulty not in possible_difficulties(ex):
        raise AuthoredDocumentException(ex.id, [f"no hi ha prou passos amb un error amb edició per a «{difficulty}»"])
    draft = ResolutionDraft(parts=[DraftPart(step=s.id, fragments=split_fragments(s.detail)) for s in ex.steps])
    check = check_resolution(draft, source)
    problems = list(check.problems)
    flawed = _flawed_parts(ex, difficulty, rng, check.resolution.first_fragment, draft.parts, problems)
    if problems:
        raise AuthoredDocumentException(ex.id, problems)

    def verification(findings: list[VerifierFinding]) -> Verification:
        return Verification(
            origin=ORIGIN, assessment="Error declarat a la fitxa.", findings=findings, reference_hash=reference_hash
        )

    def found(number: int, mistake: DeclaredMistake) -> VerifierFinding:
        return VerifierFinding(
            fragment=mistake.fragment - check.resolution.first_fragment(number) + 1,
            quote=mistake.quote,
            severity=SEVERITY_ERROR,
            explanation=mistake.explanation,
        )

    parts = parts_with(
        check.resolution,
        {
            number: FlawedPart(*flawed[p.step], verification([found(number, flawed[p.step][1])]))
            for number, p in enumerate(check.resolution.parts, 1)
            if p.step in flawed
        },
    )
    return PartedMistakeExercise(
        id=MistakeExerciseId.new([f for p in parts for f in (p.flawed_fragments or p.fragments)], now),
        source_id=ex.id,
        source_kind="problema",
        difficulty=difficulty,
        parts=parts,
        verification=verification([]),
        created_at=now,
    )


def _flawed_parts(
    ex: Exercise,
    difficulty: Difficulty,
    rng: random.Random,
    first_fragment: Callable[[int], int],
    parts: Sequence[DraftPart],
    problems: list[str],
) -> dict[str, tuple[list[str], DeclaredMistake]]:
    by_step: dict[str, list[tuple[CommonMistake, Slip]]] = {}
    for m, slip in slips(ex):
        by_step.setdefault(slip.step_id, []).append((m, slip))
    chosen = sorted(
        rng.sample(sorted(by_step), MISTAKES_PER_DIFFICULTY[difficulty]), key=lambda step: ex.step_ids.index(step)
    )
    out: dict[str, tuple[list[str], DeclaredMistake]] = {}
    for step in chosen:
        mistake, slip = rng.choice(by_step[step])
        number = ex.step_ids.index(step) + 1
        clean = parts[number - 1].fragments
        draft = _corruption(mistake, slip, clean)
        if draft is None:
            problems.append(f"l'error {mistake.id}: «{slip.original}» no cap dins d'una sola frase del pas {step}")
            continue
        if _equivalent(slip):
            problems.append(f"l'error {mistake.id}: «{slip.new}» és equivalent a «{slip.original}»: no és cap error")
            continue
        check = check_corruption(clean, draft, first_fragment(number), "e1", theory=False)
        if check.mistake is None:
            problems += [f"l'error {mistake.id}: {p}" for p in check.problems]
            continue
        out[step] = (check.flawed_fragments, check.mistake)
    return out


def _corruption(mistake: CommonMistake, slip: Slip, clean: Sequence[str]) -> CorruptionDraft | None:
    original, new = (re.sub(r"\s+", " ", t).strip() for t in (slip.original, slip.new))
    fragment = next((i for i, f in enumerate(clean, 1) if len(occurrences(f, original)) == 1), None)
    if fragment is None:
        return None
    text = clean[fragment - 1]
    start = text.index(original)
    flawed = text[:start] + new + text[start + len(original) :]
    # What a student can highlight: whole words and whole formulas, at least one when the error is a deletion.
    span = (
        selectable_span(flawed, start, start + len(new)) if new else selectable_span(flawed, max(0, start - 2), start)
    )
    return CorruptionDraft(
        fit=True,
        edits=[DraftEdit(fragment=fragment, original=original, new=new)],
        quote=flawed[span[0] : span[1]],
        kind=slip.kind,
        explanation=mistake.description.strip(),
        correction=slip.correction.strip() or f"Hauria de dir: {original}",
        hint=mistake.question.strip(),
    )


def _equivalent(slip: Slip) -> bool:
    def value(text: str) -> str:
        return text.strip().strip("$").strip()

    return latex_cas.equivalent(value(slip.original), value(slip.new)) is True
