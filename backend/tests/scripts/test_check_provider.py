"""scripts/check_provider.py: one real call of each kind per configured model, judged by code."""

import zlib

import pytest

from core.shared.llm.client import LLMUsageLimitError, Stage, StageConfig
from tests.fakes.llm import ScriptedLLMClient
from tests.scripts.loader import load_script

check_provider = load_script("check_provider")

GOOD_JSON = {"veredicte": "no_existeix", "passos": [{"id": "p1", "fet": True}]}


def _stages(**models: str) -> dict[Stage, StageConfig]:
    return {stage: StageConfig(models.get(stage, "main"), "") for stage in Stage}


def test_each_model_is_asked_once_for_each_kind_of_call_its_stages_make() -> None:
    plan = check_provider.plan(_stages(transcription="vision", reply="fast"))
    assert [(c.model, c.kind) for c in plan] == [("main", "json"), ("fast", "text"), ("vision", "image")]


async def test_good_answers_pass() -> None:
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [GOOD_JSON],
            Stage.REPLY: [{"text": "$\nabla f(a) = 0$"}],
            Stage.TRANSCRIPTION: [{"text": "S'hi llegeix 42"}],
        }
    )
    outcomes = await check_provider.run(llm, check_provider.plan(_stages()))
    assert [o.problem for o in outcomes] == [None, None, None]


async def test_the_image_travels_as_a_png_and_the_json_call_carries_its_schema_and_context() -> None:
    llm = ScriptedLLMClient(
        {Stage.DIAGNOSIS: [GOOD_JSON], Stage.REPLY: [{"text": ""}], Stage.TRANSCRIPTION: [{"text": ""}]}
    )
    await check_provider.run(llm, check_provider.plan(_stages()))
    image = llm.requests[Stage.TRANSCRIPTION][0].image
    assert image is not None and image.media_type == "image/png" and image.data.startswith(b"\x89PNG")
    request = llm.requests[Stage.DIAGNOSIS][0]
    assert request.schema is not None and request.context


@pytest.mark.parametrize(
    ("stage", "answer"),
    [
        (Stage.DIAGNOSIS, {"veredicte": "potser", "passos": []}),  # outside the closed enum
        (Stage.DIAGNOSIS, {"veredicte": "existeix"}),  # a required key missing
        (Stage.REPLY, {"text": "el gradient s'anul·la"}),  # no LaTeX
        (Stage.TRANSCRIPTION, {"text": "no veig cap imatge"}),
    ],
)
async def test_an_answer_that_ignores_the_request_fails_its_check(stage: Stage, answer: dict[str, object]) -> None:
    good = {Stage.DIAGNOSIS: GOOD_JSON, Stage.REPLY: {"text": "$\nabla f$"}, Stage.TRANSCRIPTION: {"text": "42"}}
    llm = ScriptedLLMClient({s: [answer if s is stage else a] for s, a in good.items()})
    outcomes = await check_provider.run(llm, check_provider.plan(_stages()))
    assert [o.check.stage for o in outcomes if o.problem] == [stage]


async def test_a_refusal_is_reported_with_the_proxys_own_words_and_the_other_checks_still_run() -> None:
    refusal = LLMUsageLimitError("Token limit for this time slot reached")
    llm = ScriptedLLMClient(
        {Stage.DIAGNOSIS: [refusal], Stage.REPLY: [{"text": "$\nabla f$"}], Stage.TRANSCRIPTION: [{"text": "42"}]}
    )
    outcomes = await check_provider.run(llm, check_provider.plan(_stages()))
    assert "Token limit for this time slot reached" in outcomes[0].problem
    assert [o.problem for o in outcomes[1:]] == [None, None]


def test_the_test_image_is_a_valid_png() -> None:
    png = check_provider.number_png("42")
    start = png.index(b"IDAT") + 4
    length = int.from_bytes(png[start - 8 : start - 4], "big")
    assert zlib.decompress(png[start : start + length])
