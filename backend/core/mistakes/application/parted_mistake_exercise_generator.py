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


@dataclass(frozen=True)
class _Chain:
    """What became of one chosen part: its error, or why neither it nor the unused parts gave one."""

    part: int  # the one chosen, or the last it was swapped for
    flawed: FlawedPart | None
    failures: list[str]


@dataclass(frozen=True)
class _Candidate:
    """A verified error that the judge would rather not see: better than none."""

    fragments: list[str]
    mistake: DeclaredMistake
    report: PartReport
    plausibility: int

    def flawed_part(self, attempts: list[GenerationAttempt]) -> FlawedPart:
        return FlawedPart(
            fragments=self.fragments,
            mistake=self.mistake,
            verification=Verification(
                origin="llm", assessment=self.report.assessment, findings=self.report.findings, attempts=attempts
            ),
        )


class PartedMistakeExerciseGenerator:
    """A "per_parts" document: the correct resolution first (stage A: write, code gates, blind check), then k parts
    chosen by code, each given one local error (stage B: edits, code gates) checked blind and judged for plausibility
    (stage C). The k parts are corrupted in parallel, each from the correct text, so their errors never compound. A part
    that gives no verified error is swapped for an unused one; theory's statement (part 1) is always one of the k and is never swapped. When no unused
    part is left the document goes out with the errors that were verified, at least one (theory: the statement's): every
    part says what it has, and a student is waiting."""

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
        plans = plan_corruptions(self._rng, chosen, isinstance(source, TheorySource))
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
                            plan=plans[part],
                        )
                    )
                    for part in chosen
                ]
        except ExceptionGroup as e:
            # One chain failed and the others were cancelled: its exception is the generation's.
            raise e.exceptions[0] from None
        chains = [t.result() for t in tasks]
        flawed = {c.part: c.flawed for c in chains if c.flawed is not None}
        failures = [reason for c in chains if c.flawed is None for reason in c.failures]
        if not flawed or (isinstance(source, TheorySource) and 1 not in flawed):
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
        plan: CorruptionPlan,
    ) -> _Chain:
        """`reserve` is shared by the k chains."""
        failures: list[str] = []
        while True:
            flawed = await self._corrupt(source, resolution, difficulty, part, reserve, swappable, plan, failures)
            if flawed is not None or not swappable or not reserve:
                return _Chain(part, flawed, failures)
            logger.info("mistakes: part {} of {} failed, trying part {}", part, source.id, reserve[0])
            part = reserve.pop(0)

    async def _corrupt(
        self,
        source: MistakeSource,
        resolution: Resolution,
        difficulty: Difficulty,
        part: int,
        reserve: list[int],
        swappable: bool,
        plan: CorruptionPlan,
        failures: list[str],
    ) -> FlawedPart | None:
        """Stages B and C on one part, retried with the reasons; None when the part gives no verified error. A part
        answered unfit is given up at once only when it can be swapped; otherwise that answer is a rejected attempt."""
        clean = resolution.parts[part - 1]
        first = resolution.first_fragment(part)
        theory = isinstance(source, TheorySource)
        rejections: list[str] = []
        attempts: list[GenerationAttempt] = []
        best: _Candidate | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            draft, generation_call = await self._corrupter.corrupt(
                source, resolution, part, difficulty, rejections, plan
            )
            # Read after the call: the other chains may have used the reserve up meanwhile.
            required = not (swappable and reserve)
            check = check_corruption(clean.fragments, draft, first, "e1", theory, required)
            if check.unfit:
                failures.append(f"part {part}: la part no és apta per a un error")
                break
            if check.mistake is None:
                attempts.append(
                    GenerationAttempt(attempt=attempt, generation=generation_call, validation=check.problems)
                )
                rejections = check.problems
                failures += _reasons(f"part {part}", attempt, rejections)
                continue
            shown = clean.model_copy(update={"fragments": check.flawed_fragments})
            earlier = resolution.parts[: part - 1]
            (report, verification_call), (judgement, judgement_call) = await asyncio.gather(
                self._part_verifier.verify(source, earlier, shown),
                self._judge.judge(earlier, clean, check.flawed_fragments, check.mistake.quote),
            )
            # A sound error found by recall is still an exercise: on the last attempt it is better than none.
            needs_reasoning = difficulty != "facil" and attempt < MAX_ATTEMPTS
            issues = part_verification_problems(
                check.mistake,
                first,
                clean.fragments,
                check.flawed_fragments,
                report,
                statement=theory and part == 1,
                needs_reasoning=needs_reasoning,
            )
            weak = judgement_problems(judgement, check.mistake.quote, needs_reasoning)
            attempts.append(
                GenerationAttempt(
                    attempt=attempt,
                    generation=generation_call,
                    validation=check.problems,
                    verification=verification_call,
                    verifier_findings=report.findings,
                    judgement_call=judgement_call,
                    judgement=judgement,
                    discrepancies=issues + weak,
                )
            )
            if not issues:
                candidate = _Candidate(check.flawed_fragments, check.mistake, report, judgement.plausibility)
                if not weak:
                    return candidate.flawed_part(attempts)
                if best is None or candidate.plausibility > best.plausibility:
                    best = candidate
            rejections = issues + weak
            failures += _reasons(f"part {part}", attempt, rejections)
        return best.flawed_part(attempts) if best else None


def _reasons(stage: str, attempt: int, rejections: list[str]) -> list[str]:
    return [f"{stage}, intent {attempt}: {r}" for r in rejections]


def _is_statement(source: MistakeSource, part: int) -> bool:
    return isinstance(source, TheorySource) and part == 1
