import asyncio
import re
from collections.abc import Mapping, Sequence

import pytest

from core.mistakes.application.parted_mistake_exercise_generator import PROPOSALS
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.exceptions import (
    MistakeGenerationFailedException,
    MistakeGenerationTimeoutException,
    MistakePartsUnavailableException,
)
from core.mistakes.domain.values.mistake_source import ProblemSource
from core.shared.llm.client import (
    CallMeta,
    JsonObject,
    LLMError,
    LLMProviderError,
    LLMQuotaExhaustedError,
    LLMRequest,
    Stage,
)
from tests.core.mistakes.builders import (
    PART1_ERROR,
    PART2_ERROR,
    PART3_ERROR,
    PARTS,
    THEORY_PARTS,
    ScriptedJudge,
    corruption,
    edit,
    finding,
    part_checked,
    parted_generator,
    problem_source,
    resolution_checked,
    seed_choosing,
    theory_source,
    theory_written,
    written,
)
from tests.fakes.llm import ScriptedLLMClient

type Outputs = list[JsonObject | Exception]

# What the blind part check answers when it finds exactly the declared error.
PART2_FOUND = part_checked(finding(1, "x^4 \\ge"))
PART3_FOUND = part_checked(finding(2, "és $1$"))
PART1_FOUND = part_checked(finding(1, "tendeix a $1$"))
TITLES = {"Trobar un candidat": 1, "Acotar el quocient": 2, "Concloure amb el sandvitx": 3}
STATEMENT_ERROR = corruption(
    [edit(1, "de classe $\\mathcal{C}^1$", "diferenciable")], "diferenciable", tipus="hipotesi"
)
STATEMENT_FOUND = part_checked(finding(1, "diferenciable"))
MISSING = corruption([edit(1, "no hi és", "x")], "x")  # refused by the gates, so never checked
UNFIT = corruption([], "", apte=False)
THEORY_TITLES = {"Enunciat": 1, **{t: i for i, (t, _) in enumerate(THEORY_PARTS, 2)}}


class PartRouter(ScriptedLLMClient):
    """Stage A and its check come from the script in order; stages B and C answer by the part they are about, each
    part with its own script, after `delay` seconds (so the chains of different parts interleave)."""

    def __init__(
        self,
        script: Mapping[Stage, Sequence[JsonObject | Exception]],
        parts: Mapping[int, Mapping[Stage, Outputs]],
        titles: Mapping[str, int] = TITLES,
        delay: float = 0.0,
    ) -> None:
        super().__init__(script)
        self._parts = {p: {stage: list(o) for stage, o in by_stage.items()} for p, by_stage in parts.items()}
        self._titles = titles
        self._delay = delay
        self.log: list[tuple[Stage, int]] = []
        self.by_part: dict[int, list[LLMRequest]] = {}

    def part_of(self, request: LLMRequest) -> int | None:
        if m := re.match(r"Introdueix UN error a la part (\d+)", request.user):
            return int(m.group(1))
        if m := re.search(r"<part_a_revisar>\n(.*)\n", request.user):
            return self._titles[m.group(1)]
        return None

    def asked(self, part: int) -> int:
        """How many errors were asked for a part."""
        return self.log.count((Stage.MISTAKES_GENERATION, part))

    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        part = self.part_of(request)
        if part is None:
            return await super().structured(stage, request)
        self.requests[stage].append(request)
        self.by_part.setdefault(part, []).append(request)
        self.log.append((stage, part))
        await asyncio.sleep(self._delay)
        outputs = self._parts.get(part, {}).get(stage)
        if not outputs:
            raise LLMError(f"{stage} part {part}: script exhausted")
        out = outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out, CallMeta(stage=stage, model="scripted", latency_ms=1, input_tokens=10, output_tokens=2)


def stage_a() -> dict[Stage, Outputs]:
    """Stage A written right at once and checked clean."""
    return {Stage.MISTAKES_GENERATION: [written()], Stage.MISTAKES_VERIFICATION: [resolution_checked(True)]}


def theory_a() -> dict[Stage, Outputs]:
    """A theory resolution written right at once and checked clean."""
    return {Stage.MISTAKES_GENERATION: [theory_written()], Stage.MISTAKES_VERIFICATION: [resolution_checked(True)]}


def chain(*proposals: tuple[JsonObject, JsonObject | None]) -> dict[Stage, Outputs]:
    """What is proposed for one part, in order: (corruption, part check), the check None when the gates refuse the
    corruption. A round takes PROPOSALS of them; a single one stands for a whole round of the same."""
    if len(proposals) == 1:
        proposals *= PROPOSALS
    return {
        Stage.MISTAKES_GENERATION: [b for b, _ in proposals],
        Stage.MISTAKES_VERIFICATION: [c for _, c in proposals if c is not None],
    }


def hinted(*hints: str) -> list[JsonObject]:
    """Part 2's error, told apart by its hint."""
    return [PART2_ERROR | {"pista": h} for h in hints]


async def test_a_per_parts_document_from_the_correct_resolution() -> None:
    llm = PartRouter(stage_a(), {2: chain((PART2_ERROR, PART2_FOUND)), 3: chain((PART3_ERROR, PART3_FOUND))})
    doc = await parted_generator(llm, seed=seed_choosing(2, 3)).generate(problem_source(), "normal")
    assert isinstance(doc, PartedMistakeExercise) and doc.layout == "per_parts"
    assert doc.flawed_parts == [2, 3] and [m.id for m in doc.mistakes] == ["e1", "e2"]
    assert [m.fragment for m in doc.mistakes] == [3, 6] and doc.fragments == [x for _, fs in PARTS for x in fs]
    assert doc.parts[2].flawed_fragments == [PARTS[2][1][0], "Per tant el límit és $1$."]
    assert doc.verification.origin == "llm" and doc.verification.attempts is not None
    part_check = doc.parts[1].verification
    assert part_check is not None and part_check.attempts is not None and len(part_check.attempts) == PROPOSALS
    assert part_check.findings[0].quote == "x^4 \\ge"
    # Stage B always starts from the correct text: one cached context for every part.
    contexts = {r.context for r in llm.requests[Stage.MISTAKES_GENERATION][1:]}
    assert len(contexts) == 1 and "<resolucio_correcta>" in str(next(iter(contexts)))
    # Stage C sees the earlier parts correct and never the clean text of its part nor the later parts.
    check3 = next(r for r in llm.by_part[3] if "<part_a_revisar>" in r.user)
    assert PARTS[1][1][0] in check3.user and PARTS[2][1][1] not in check3.user
    check2 = next(r for r in llm.by_part[2] if "<part_a_revisar>" in r.user)
    assert PARTS[1][1][0] not in check2.user and PARTS[2][1][0] not in check2.user


async def test_stage_a_regenerates_with_the_gates_and_blind_check_reasons() -> None:
    unordered = written([PARTS[1], PARTS[0], PARTS[2]])
    llm = PartRouter(
        {
            Stage.MISTAKES_GENERATION: [unordered, written(), written()],
            Stage.MISTAKES_VERIFICATION: [
                resolution_checked(True, finding(3, "x^4 \\le", "error", "fals")),
                resolution_checked(True),
            ],
        },
        {2: chain((PART2_ERROR, PART2_FOUND)), 3: chain((PART3_ERROR, PART3_FOUND))},
    )
    doc = await parted_generator(llm, seed=seed_choosing(2, 3)).generate(problem_source(), "normal")
    attempts = doc.verification.attempts or []
    assert len(attempts) == 3 and attempts[0].validation and attempts[0].verification is None
    assert attempts[1].discrepancies == ["hi ha un error a la part 2, fragment 1: «x^4 \\le» — fals"]
    writes = [r.user for r in llm.requests[Stage.MISTAKES_GENERATION] if r.user.startswith("Escriu")]
    assert "seguir els passos" in writes[1] and "la part 2, fragment 1" in writes[2]


async def test_a_resolution_that_never_passes_fails_the_generation() -> None:
    llm = PartRouter(
        {Stage.MISTAKES_GENERATION: [written()] * 3, Stage.MISTAKES_VERIFICATION: [resolution_checked(False)] * 3},
        {},
    )
    with pytest.raises(MistakeGenerationFailedException) as e:
        await parted_generator(llm).generate(problem_source(), "normal")
    assert e.value.error_code == 503 and llm.log == []


async def test_the_most_plausible_of_the_sound_proposals_is_kept() -> None:
    errors = hinted("primera", "segona", "tercera")
    llm = PartRouter(stage_a(), {2: chain(*[(e, PART2_FOUND) for e in errors])})
    judge = ScriptedJudge({PART2_ERROR["cita"]: [(4, False), (5, False), (4, False)]})
    doc = await parted_generator(llm, seed=seed_choosing(2, 1), judge=judge).generate(problem_source(), "facil")
    assert doc.flawed_parts == [2] and doc.mistakes[0].hint == "segona"
    verification = doc.parts[1].verification
    assert verification is not None and verification.attempts is not None
    marks = [a.judgement.plausibility for a in verification.attempts if a.judgement]
    assert marks == [4, 5, 4] and [a.attempt for a in verification.attempts] == [1, 2, 3]


async def test_a_proposal_that_is_not_sound_never_goes_out_however_plausible() -> None:
    unintended = part_checked(finding(1, "x^4 \\ge"), finding(1, "Com que", "error", "salt"))
    steps = [(MISSING, None), *zip(hinted("dos errors", "bona"), (unintended, PART2_FOUND), strict=True)]
    llm = PartRouter(stage_a(), {2: chain(*steps)})
    judge = ScriptedJudge({PART2_ERROR["cita"]: [(5, False), (4, False)]})
    doc = await parted_generator(llm, seed=seed_choosing(2, 1), judge=judge).generate(problem_source(), "facil")
    assert doc.flawed_parts == [2] and doc.mistakes[0].hint == "bona"
    attempts = (doc.parts[1].verification and doc.parts[1].verification.attempts) or []
    assert attempts[0].verification is None and "exactament una vegada" in attempts[0].validation[0]
    assert any("NO intencionat" in d for d in attempts[1].discrepancies or []) and not attempts[2].discrepancies


@pytest.mark.parametrize(
    "refused",
    [(PART2_ERROR, part_checked()), (MISSING, None), (UNFIT, None)],
    ids=["not found by the check", "refused by the gates", "unfit"],
)
async def test_a_part_without_a_sound_proposal_is_swapped_for_an_unused_one(
    refused: tuple[JsonObject, JsonObject | None],
) -> None:
    llm = PartRouter(stage_a(), {2: chain(refused), 1: chain((PART1_ERROR, PART1_FOUND))})
    doc = await parted_generator(llm, seed=seed_choosing(2, 1)).generate(problem_source(), "facil")
    assert doc.flawed_parts == [1] and doc.mistakes[0].id == "e1" and doc.mistakes[0].fragment == 1
    assert llm.asked(2) == llm.asked(1) == PROPOSALS and llm.asked(3) == 0


async def test_with_no_part_left_to_try_the_generation_fails_with_the_reasons() -> None:
    llm = PartRouter(stage_a(), {part: chain((UNFIT, None)) for part in (1, 2, 3)})
    with pytest.raises(MistakeGenerationFailedException) as e:
        await parted_generator(llm, seed=seed_choosing(2, 1, 3)).generate(problem_source(), "facil")
    assert [part for _, part in llm.log] == [2] * PROPOSALS + [1] * PROPOSALS + [3] * PROPOSALS
    assert "part 2, intent 3" in str(e.value) and "part 3, intent 3" in str(e.value)


@pytest.mark.parametrize("stage", [Stage.MISTAKES_GENERATION, Stage.MISTAKES_VERIFICATION])
async def test_a_failed_model_call_loses_its_proposal_and_a_lost_round_is_that_failure(stage: Stage) -> None:
    down = LLMProviderError("El servei no respon.")
    script = chain((PART2_ERROR, PART2_FOUND))
    script[stage][0] = down
    llm = PartRouter(stage_a(), {2: script})
    doc = await parted_generator(llm, seed=seed_choosing(2, 1)).generate(problem_source(), "facil")
    assert doc.flawed_parts == [2]
    attempts = (doc.parts[1].verification and doc.parts[1].verification.attempts) or []
    assert [a.attempt for a in attempts] == [2, 3]

    script[stage] = [down] * PROPOSALS
    with pytest.raises(LLMProviderError) as e:
        await parted_generator(PartRouter(stage_a(), {2: script}), seed=seed_choosing(2, 1)).generate(
            problem_source(), "facil"
        )
    assert e.value is down


async def test_a_spent_quota_ends_the_generation_with_its_own_error() -> None:
    script = chain((PART2_ERROR, PART2_FOUND))
    script[Stage.MISTAKES_VERIFICATION][1] = LLMQuotaExhaustedError("insufficient_quota")
    llm = PartRouter(stage_a(), {2: script, 3: chain((PART3_ERROR, PART3_FOUND))})
    with pytest.raises(LLMQuotaExhaustedError):
        await parted_generator(llm, seed=seed_choosing(2, 3)).generate(problem_source(), "normal")


async def test_the_parts_are_corrupted_in_parallel_and_independently() -> None:
    llm = PartRouter(
        stage_a(), {2: chain((PART2_ERROR, PART2_FOUND)), 3: chain((PART3_ERROR, PART3_FOUND))}, delay=0.01
    )
    doc = await parted_generator(llm, seed=seed_choosing(2, 3)).generate(problem_source(), "normal")
    assert doc.flawed_parts == [2, 3]
    # Every proposal of both parts is asked before any check.
    assert sorted(llm.log[: 2 * PROPOSALS]) == sorted((Stage.MISTAKES_GENERATION, p) for p in (2, 3) for _ in "123")


async def test_a_generation_past_its_deadline_fails() -> None:
    llm = PartRouter(stage_a(), {2: chain((PART2_ERROR, PART2_FOUND))}, delay=30)
    generator = parted_generator(llm, seed=seed_choosing(2, 1), deadline_s=0.05)
    with pytest.raises(MistakeGenerationTimeoutException) as e:
        await asyncio.wait_for(generator.generate(problem_source(), "facil"), 10)
    assert e.value.error_code == 504


async def test_theory_always_puts_an_error_in_the_statement_and_never_swaps_it() -> None:
    llm = PartRouter(theory_a(), {1: chain((STATEMENT_ERROR, STATEMENT_FOUND))}, THEORY_TITLES)
    doc = await parted_generator(llm).generate(theory_source(), "facil")
    assert doc.source_kind == "teoria" and doc.statement_fragments == 1 and doc.flawed_parts == [1]
    assert doc.parts[0].title == "Enunciat" and doc.mistakes[0].kind == "hipotesi"
    check = next(r for r in llm.by_part[1] if "<part_a_revisar>" in r.user)
    assert check.user.startswith("<parts_anteriors>\n(cap)\n</parts_anteriors>")


async def test_a_statement_without_a_sound_error_is_asked_again_three_rounds_at_most() -> None:
    second = [*[(UNFIT, None)] * PROPOSALS, *[(STATEMENT_ERROR, STATEMENT_FOUND)] * PROPOSALS]
    llm = PartRouter(theory_a(), {1: chain(*second)}, THEORY_TITLES)
    doc = await parted_generator(llm).generate(theory_source(), "facil")
    assert doc.flawed_parts == [1] and llm.asked(1) == 2 * PROPOSALS

    llm = PartRouter(theory_a(), {1: chain(*[(UNFIT, None)] * 3 * PROPOSALS)}, THEORY_TITLES)
    with pytest.raises(MistakeGenerationFailedException):
        await parted_generator(llm).generate(theory_source(), "facil")
    assert llm.asked(1) == 3 * PROPOSALS and set(llm.by_part) == {1}


async def test_theory_without_an_error_in_its_statement_fails_even_if_the_proof_has_one() -> None:
    parts = {1: chain(*[(MISSING, None)] * 3 * PROPOSALS)}
    for i, (_, fragments) in enumerate(THEORY_PARTS, 2):
        word = fragments[0].split()[0]
        parts[i] = chain((corruption([edit(1, word, "Fals")], "Fals"), part_checked(finding(1, "Fals"))))
    with pytest.raises(MistakeGenerationFailedException) as e:
        await parted_generator(PartRouter(theory_a(), parts, THEORY_TITLES)).generate(theory_source(), "normal")
    assert "part 1, intent 3" in str(e.value) and "part 2," not in str(e.value) and "part 3," not in str(e.value)


async def test_a_document_with_fewer_errors_goes_out_rather_than_none() -> None:
    parts = {1: chain((PART1_ERROR, PART1_FOUND)), 2: chain((MISSING, None)), 3: chain((PART3_ERROR, PART3_FOUND))}
    doc = await parted_generator(PartRouter(stage_a(), parts)).generate(problem_source(), "dificil")
    assert doc.flawed_parts == [1, 3] and [m.id for m in doc.mistakes] == ["e1", "e2"]


async def test_a_dull_error_leaves_its_place_to_another_part_and_goes_out_only_when_there_is_no_other() -> None:
    dull = ScriptedJudge({PART2_ERROR["cita"]: [(2, False), (3, False), (1, False)]})
    errors = [(e, PART2_FOUND) for e in hinted("primera", "segona", "tercera")]
    llm = PartRouter(stage_a(), {2: chain(*errors), 1: chain((PART1_ERROR, PART1_FOUND))})
    doc = await parted_generator(llm, seed=seed_choosing(2, 1), judge=dull).generate(problem_source(), "facil")
    assert doc.flawed_parts == [1]

    # The other parts have none: the most plausible of the dull ones.
    dull = ScriptedJudge({PART2_ERROR["cita"]: [(2, False), (3, False), (1, False)]})
    llm = PartRouter(stage_a(), {2: chain(*errors), 1: chain((UNFIT, None)), 3: chain((UNFIT, None))})
    doc = await parted_generator(llm, seed=seed_choosing(2, 1, 3), judge=dull).generate(problem_source(), "facil")
    assert doc.flawed_parts == [2] and doc.mistakes[0].hint == "segona"


async def test_of_several_dull_errors_the_most_plausible_part_goes_out() -> None:
    parts = {
        1: chain((PART1_ERROR, PART1_FOUND)),
        2: chain((PART2_ERROR, PART2_FOUND)),
        3: chain((PART3_ERROR, PART3_FOUND)),
    }
    marks = {PART2_ERROR["cita"]: 1, PART1_ERROR["cita"]: 3, PART3_ERROR["cita"]: 2}
    # By swaps of one chain («facil»: one part) and between chains («dificil»: every part).
    for difficulty in ("facil", "dificil"):
        judge = ScriptedJudge({quote: [(m, False)] * PROPOSALS for quote, m in marks.items()})
        llm = PartRouter(stage_a(), parts)
        generator = parted_generator(llm, seed=seed_choosing(2, 1, 3), judge=judge)
        assert (await generator.generate(problem_source(), difficulty)).flawed_parts == [1]


async def test_a_dull_statement_goes_out_after_one_round_because_theory_needs_it() -> None:
    parts = {1: chain((STATEMENT_ERROR, STATEMENT_FOUND))}
    judge = ScriptedJudge({STATEMENT_ERROR["cita"]: [(2, False)] * PROPOSALS})
    llm = PartRouter(theory_a(), parts, THEORY_TITLES)
    doc = await parted_generator(llm, judge=judge).generate(theory_source(), "facil")
    assert doc.flawed_parts == [1] and llm.asked(1) == PROPOSALS


async def test_an_error_seen_without_reasoning_is_only_for_the_easy_level() -> None:
    recalled = part_checked(finding(1, "x^4 \\ge") | {"com_es_veu": "recordant_un_enunciat"})
    evident = {PART2_ERROR["cita"]: [(5, True)] * PROPOSALS}
    cases: list[tuple[JsonObject, dict[str, list[tuple[int, bool]]]]] = [(recalled, {}), (PART2_FOUND, evident)]
    for check, marks in cases:
        script = {2: chain((PART2_ERROR, check)), 1: chain((PART1_ERROR, PART1_FOUND)), 3: chain((UNFIT, None))}
        easy = parted_generator(PartRouter(stage_a(), script), seed=seed_choosing(2, 1), judge=ScriptedJudge(marks))
        assert (await easy.generate(problem_source(), "facil")).flawed_parts == [2]
        hard = parted_generator(PartRouter(stage_a(), script), judge=ScriptedJudge(marks))
        assert (await hard.generate(problem_source(), "dificil")).flawed_parts == [1]


async def test_a_source_without_two_parts_is_refused_before_any_call() -> None:
    source = problem_source()
    single = source.exercise.model_copy(update={"steps": source.exercise.steps[:1]})
    llm = PartRouter({}, {})
    with pytest.raises(MistakePartsUnavailableException):
        await parted_generator(llm).generate(ProblemSource(exercise=single, theory=[], with_proof=frozenset()), "facil")
    assert llm.calls(Stage.MISTAKES_GENERATION) == 0


async def test_each_proposal_has_its_own_plan_decided_before_the_chains_run() -> None:
    def script() -> PartRouter:
        return PartRouter(stage_a(), {2: chain((PART2_ERROR, PART2_FOUND)), 3: chain((PART3_ERROR, PART3_FOUND))})

    def asked(llm: PartRouter, part: int) -> list[str]:
        return [r.user for r in llm.by_part[part] if r.user.startswith("Introdueix")]

    llm = script()
    await parted_generator(llm, seed=seed_choosing(2, 3)).generate(problem_source(), "normal")
    for two, three in zip(asked(llm, 2), asked(llm, 3), strict=True):
        kinds = [re.findall(r"Tipus d'error preferit: (\w+)", user) for user in (two, three)]
        assert kinds[0] != kinds[1]
        assert f"part 3 ({kinds[1][0]})" in two and f"part 2 ({kinds[0][0]})" in three
    assert len(set(asked(llm, 2))) > 1

    again = script()
    await parted_generator(again, seed=seed_choosing(2, 3)).generate(problem_source(), "normal")
    assert asked(again, 2) == asked(llm, 2)


async def test_a_failed_generation_carries_the_rejection_reasons_only_in_its_text() -> None:
    llm = PartRouter(
        {Stage.MISTAKES_GENERATION: [written()] * 3, Stage.MISTAKES_VERIFICATION: [resolution_checked(False)] * 3},
        {},
    )
    with pytest.raises(MistakeGenerationFailedException) as e:
        await parted_generator(llm).generate(problem_source(), "normal")
    assert "resolució, intent 3" in str(e.value) and e.value.reasons
    assert "intent 1" not in e.value.message and "\n" not in e.value.message
