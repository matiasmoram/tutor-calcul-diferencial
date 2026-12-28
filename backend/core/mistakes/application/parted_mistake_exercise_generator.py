import asyncio
import random
from dataclasses import dataclass

from loguru import logger

from core.mistakes.application.mistake_exercise_generator import GENERATION_DEADLINE_S, MAX_ATTEMPTS
from core.mistakes.domain.entities.mistake_exercise import DeclaredMistake, GenerationAttempt, Verification
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.exceptions import MistakeGenerationFailedException, MistakeGenerationTimeoutException
from core.mistakes.domain.ports import (
    MistakeJudge,
    PartCorrupter,
    PartVerifier,
    ResolutionVerifier,
    ResolutionWriter,
)
from core.mistakes.domain.services.corruption_plan import CorruptionPlan, plan_corruptions
from core.mistakes.domain.services.part_checks import (
    check_corruption,
    check_resolution,
    judgement_problems,
    part_verification_problems,
    require_parts,
    resolution_verification_problems,
)
from core.mistakes.domain.services.parted_document import FlawedPart, choose_parts, parts_with
from core.mistakes.domain.values.difficulty import Difficulty
from core.mistakes.domain.values.llm_outputs import PartReport
from core.mistakes.domain.values.mistake_exercise_id import MistakeExerciseId
from core.mistakes.domain.values.mistake_source import MistakeSource, TheorySource
from core.mistakes.domain.values.resolution import Resolution
from core.shared.domain.clock import Clock

PROPOSALS = 3  # errors proposed at once for a part: the most plausible one is kept


@dataclass(frozen=True)
class _Proposal:
    """One error proposed for a part, and what was said of it."""

    attempt: GenerationAttempt
    problems: list[str]  # why it is not a sound error of this part; none: it is verified
    weak: list[str]  # why it is not worth looking for
    fragments: list[str]
    mistake: DeclaredMistake | None = None
    report: PartReport | None = None
    plausibility: int = 0


@dataclass(frozen=True)
class _Chain:
    """One of the k parts after its swaps: its error, or the verified one that the judge would rather not see (`spare`),
    or why it has none."""

    part: int
    flawed: FlawedPart | None
    spare: FlawedPart | None
    failures: list[str]


class PartedMistakeExerciseGenerator:
    """A "per_parts" document: the correct resolution first (stage A: write, code gates, blind check), then k parts
    chosen by code, each given one local error (stage B: edits, code gates) checked blind and judged for plausibility
    (stage C). The k parts are corrupted in parallel, each from the correct text, so their errors never compound. Each
    gets several proposals at once and keeps the best: asking again with the reasons gives worse errors
    (docs/troba-l-error.md). A part with no good one is swapped for an unused part; theory's statement (part 1) is always
    one of the k and is never swapped. When no unused part is left the document goes out with fewer errors, at least one
    (theory: the statement's): every part says what it has, and a student is waiting."""

    def __init__(
        self,
        writer: ResolutionWriter,
        resolution_verifier: ResolutionVerifier,
        corrupter: PartCorrupter,
        part_verifier: PartVerifier,
        judge: MistakeJudge,
        clock: Clock,
        rng: random.Random | None = None,
        deadline_s: float = GENERATION_DEADLINE_S,
    ) -> None:
        self._writer = writer
        self._resolution_verifier = resolution_verifier
        self._corrupter = corrupter
        self._part_verifier = part_verifier
        self._judge = judge
        self._clock = clock
        self._rng = rng or random.Random()
        self._deadline_s = deadline_s

    async def generate(self, source: MistakeSource, difficulty: Difficulty) -> PartedMistakeExercise:
        require_parts(source)
        deadline = asyncio.timeout(self._deadline_s)
        try:
            async with deadline:
                return await self._generate(source, difficulty)
        except TimeoutError:
            if not deadline.expired():
                raise
            raise MistakeGenerationTimeoutException(self._deadline_s) from None

    async def _generate(self, source: MistakeSource, difficulty: Difficulty) -> PartedMistakeExercise:
        resolution, verification = await self._resolution(source)
        chosen, reserve = choose_parts(source, len(resolution.parts), difficulty, self._rng)
        # Decided before the chains run in parallel: each corrupter prefers a distinct kind.
        theory = isinstance(source, TheorySource)
        plans = [plan_corruptions(self._rng, chosen, theory) for _ in range(PROPOSALS)]
        try:
            async with asyncio.TaskGroup() as group:
                tasks = [
                    group.create_task(
                        self._flawed_part(
                            source,
                            resolution,
                            difficulty,
                            part,
                            reserve,
                            swappable=not _is_statement(source, part),
                            plans=[p[part] for p in plans],
                        )
                    )
                    for part in chosen
                ]
        except ExceptionGroup as e:
            # One chain failed and the others were cancelled: its exception is the generation's.
            raise e.exceptions[0] from None
        chains = [t.result() for t in tasks]
        flawed = {c.part: c.flawed for c in chains if c.flawed is not None}
        # Better a dull error than no exercise, or than a theory item whose statement has none.
        for c in chains:
            if c.spare is not None and (not flawed or _is_statement(source, c.part)):
                flawed.setdefault(c.part, c.spare)
        failures = [reason for c in chains if c.flawed is None for reason in c.failures]
        if not flawed or (theory and 1 not in flawed):
            raise MistakeGenerationFailedException(MAX_ATTEMPTS, failures)
        if failures:
            logger.warning(
                "mistakes: {} ({}) goes out with {} errors of {}:\n{}",
                source.id,
                difficulty,
                len(flawed),
                len(chosen),
                "\n".join(failures),
            )
        now = self._clock.now()
        return PartedMistakeExercise(
            id=MistakeExerciseId.new(resolution.fragments, now),
            source_id=source.id,
            source_kind=source.kind,
            difficulty=difficulty,
            statement_fragments=resolution.statement_fragments,
            parts=parts_with(resolution, flawed),
            verification=verification,
            created_at=now,
        )

    async def _resolution(self, source: MistakeSource) -> tuple[Resolution, Verification]:
        """Stage A, regenerating with the reasons."""
        rejections: list[str] = []
        attempts: list[GenerationAttempt] = []
        failures: list[str] = []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            draft, generation_call = await self._writer.write(source, rejections)
            check = check_resolution(draft, source)
            if not check.valid:
                attempts.append(
                    GenerationAttempt(attempt=attempt, generation=generation_call, validation=check.problems)
                )
                rejections = check.problems
                failures += _reasons("resolució", attempt, rejections)
                continue
            report, verification_call = await self._resolution_verifier.verify(source, check.resolution)
            issues = resolution_verification_problems(check.resolution, report, isinstance(source, TheorySource))
            attempts.append(
                GenerationAttempt(
                    attempt=attempt,
                    generation=generation_call,
                    validation=check.problems,
                    verification=verification_call,
                    verifier_findings=report.findings,
                    discrepancies=issues,
                )
            )
            if issues:
                rejections = issues
                failures += _reasons("resolució", attempt, rejections)
                continue
            return check.resolution, Verification(
                origin="llm", assessment=report.assessment, findings=report.findings, attempts=attempts
            )
        raise MistakeGenerationFailedException(MAX_ATTEMPTS, failures)

    async def _flawed_part(
        self,
        source: MistakeSource,
        resolution: Resolution,
        difficulty: Difficulty,
        part: int,
        reserve: list[int],
        swappable: bool,
        plans: list[CorruptionPlan],
    ) -> _Chain:
        """Rounds of proposals until one is good: each on another part of the reserve, which the k chains share, or on
        the statement again while it has no verified one."""
        failures: list[str] = []
        spare: tuple[int, FlawedPart] | None = None
        rounds = 0
        while True:
            rounds += 1
            proposals = await self._proposals(source, resolution, difficulty, part, plans)
            attempts = [p.attempt for p in proposals]
            verified = sorted((p for p in proposals if not p.problems), key=lambda p: (bool(p.weak), -p.plausibility))
            if verified and not verified[0].weak:
                return _Chain(part, _flawed(verified[0], attempts), None, failures)
            for p in proposals:
                failures += _reasons(f"part {part}", p.attempt.attempt, p.problems + p.weak)
            if verified and spare is None:
                spare = part, _flawed(verified[0], attempts)
            if swappable and reserve:
                logger.info("mistakes: part {} of {} failed, trying part {}", part, source.id, reserve[0])
                part = reserve.pop(0)
            elif swappable or spare is not None or rounds == MAX_ATTEMPTS:
                return _Chain(spare[0] if spare else part, None, spare[1] if spare else None, failures)

    async def _proposals(
        self,
        source: MistakeSource,
        resolution: Resolution,
        difficulty: Difficulty,
        part: int,
        plans: list[CorruptionPlan],
    ) -> list[_Proposal]:
        async with asyncio.TaskGroup() as group:
            tasks = [
                group.create_task(self._proposal(source, resolution, difficulty, part, plan, k))
                for k, plan in enumerate(plans, 1)
            ]
        return [t.result() for t in tasks]

    async def _proposal(
        self,
        source: MistakeSource,
        resolution: Resolution,
        difficulty: Difficulty,
        part: int,
        plan: CorruptionPlan,
        number: int,
    ) -> _Proposal:
        """Stages B and C, once."""
        clean = resolution.parts[part - 1]
        earlier = resolution.parts[: part - 1]
        first = resolution.first_fragment(part)
        theory = isinstance(source, TheorySource)
        draft, generation_call = await self._corrupter.corrupt(source, resolution, part, difficulty, [], plan)
        check = check_corruption(clean.fragments, draft, first, "e1", theory, required=True)
        if check.mistake is None:
            attempt = GenerationAttempt(attempt=number, generation=generation_call, validation=check.problems)
            return _Proposal(attempt, check.problems, [], check.flawed_fragments)
        shown = clean.model_copy(update={"fragments": check.flawed_fragments})
        (report, verification_call), (judgement, judgement_call) = await asyncio.gather(
            self._part_verifier.verify(source, earlier, shown),
            self._judge.judge(earlier, clean, check.flawed_fragments, check.mistake.quote),
        )
        problems, by_recall = (
            part_verification_problems(
                check.mistake,
                first,
                clean.fragments,
                check.flawed_fragments,
                report,
                statement=_is_statement(source, part),
                needs_reasoning=needs_reasoning,
            )
            for needs_reasoning in (False, difficulty != "facil")
        )
        # A sound error found by recall is weak, not wrong.
        weak = [p for p in by_recall if p not in problems]
        weak += judgement_problems(judgement, check.mistake.quote, difficulty != "facil")
        attempt = GenerationAttempt(
            attempt=number,
            generation=generation_call,
            validation=check.problems,
            verification=verification_call,
            verifier_findings=report.findings,
            judgement_call=judgement_call,
            judgement=judgement,
            discrepancies=problems + weak,
        )
        return _Proposal(attempt, problems, weak, check.flawed_fragments, check.mistake, report, judgement.plausibility)


def _flawed(proposal: _Proposal, attempts: list[GenerationAttempt]) -> FlawedPart:
    assert proposal.mistake is not None and proposal.report is not None  # verified
    return FlawedPart(
        fragments=proposal.fragments,
        mistake=proposal.mistake,
        verification=Verification(
            origin="llm", assessment=proposal.report.assessment, findings=proposal.report.findings, attempts=attempts
        ),
    )


def _reasons(stage: str, attempt: int, rejections: list[str]) -> list[str]:
    return [f"{stage}, intent {attempt}: {r}" for r in rejections]


def _is_statement(source: MistakeSource, part: int) -> bool:
    return isinstance(source, TheorySource) and part == 1
