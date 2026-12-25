"""LAMB's assistants as the model provider: what reaches LAMB, and what its answers are held to."""

import json

import httpx
import openai
import pytest
from loguru import logger

from core.shared.llm.client import (
    Image,
    LLMProviderError,
    LLMRequest,
    LLMUsageLimitError,
    MalformedOutputError,
    Stage,
)
from core.shared.llm.infra.factory import make_llm_client
from core.shared.llm.infra.lamb.assistants import Assistants, fingerprint
from core.shared.llm.infra.lamb.client import LambLLMClient
from settings import Config

STORED = "Ets el mòdul de diagnosi."
ASSISTANTS = Assistants(general=10, by_name={"tutor_diagnosis": (11, fingerprint(STORED))})
SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"nota": {"type": "string", "enum": ["bé", "malament"]}},
    "required": ["nota"],
    "additionalProperties": False,
}


def _client(sent: list[dict], content: str = '{"nota": "bé"}', refusal: httpx.Response | None = None) -> LambLLMClient:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        if refusal is not None:
            return refusal
        choice = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}
        body = {"id": "x", "object": "chat.completion", "created": 1, "model": "m", "choices": [choice]}
        return httpx.Response(200, json=body)

    sdk = openai.AsyncOpenAI(
        api_key="k", max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    return LambLLMClient(sdk, ASSISTANTS)


async def test_the_assistant_that_holds_the_prompt_answers_and_is_not_sent_it() -> None:
    """What is fixed goes as a system message: LAMB's provider only reuses its prompt cache up to the last one."""
    sent: list[dict] = []
    await _client(sent).structured(Stage.DIAGNOSIS, LLMRequest(STORED, "pregunta", SCHEMA, context="fitxa"))
    assert sent[0]["model"] == "lamb_assistant.11"
    assert [m["role"] for m in sent[0]["messages"]] == ["system", "user"]
    stable, question = (m["content"] for m in sent[0]["messages"])
    assert stable.startswith("fitxa") and json.dumps(SCHEMA, ensure_ascii=False) in stable
    assert question.startswith("pregunta\n")


async def test_a_prompt_the_assistant_does_not_hold_goes_to_the_general_one() -> None:
    """After an edit of a prompt that was not synchronised, the student still gets the prompt of the code."""
    sent: list[dict] = []
    lines: list[str] = []
    sink = logger.add(lines.append, format="{message}")
    try:
        await _client(sent).structured(Stage.DIAGNOSIS, LLMRequest(STORED + " Nou.", "pregunta", SCHEMA))
    finally:
        logger.remove(sink)
    assert sent[0]["model"] == "lamb_assistant.10"
    assert sent[0]["messages"][0] == {"role": "system", "content": STORED + " Nou."}
    assert any("no assistant holds the prompt" in line for line in lines)


async def test_lamb_is_sent_only_what_it_accepts() -> None:
    sent: list[dict] = []
    await _client(sent).structured(Stage.MISTAKES_GENERATION, LLMRequest("sys", "user", SCHEMA))
    assert set(sent[0]) == {"model", "messages"}


async def test_plain_text_is_asked_for_without_a_schema() -> None:
    sent: list[dict] = []
    data, _ = await _client(sent, "Hola $\\nabla f$").structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert data == {"text": "Hola $\\nabla f$"}
    assert [m["content"] for m in sent[0]["messages"]] == ["sys", "user"]


async def test_an_image_travels_in_the_last_message() -> None:
    sent: list[dict] = []
    request = LLMRequest("sys", "llegeix", SCHEMA, image=Image(b"png", "image/png"))
    await _client(sent).structured(Stage.TRANSCRIPTION, request)
    text, image = sent[0]["messages"][-1]["content"]
    assert text["text"].startswith("llegeix") and image["image_url"]["url"].startswith("data:image/png;base64,")


@pytest.mark.parametrize("content", ['{"nota": "regular"}', "{}", '{"nota": "bé", "extra": 1}'])
async def test_an_answer_that_breaks_the_schema_is_malformed(content: str) -> None:
    """LAMB does not enforce it. A malformed answer is asked for once more by RetryingLLMClient."""
    with pytest.raises(MalformedOutputError) as e:
        await _client([], content).structured(Stage.DIAGNOSIS, LLMRequest(STORED, "user", SCHEMA))
    assert e.value.meta is not None and e.value.meta.model == "lamb_assistant.11"
    assert json.loads(e.value.answer or "") == json.loads(content)


async def test_a_spent_quota_of_an_assistant_is_a_usage_limit() -> None:
    error = {"message": "This assistant has been blocked", "type": "quota_exceeded", "code": "assistant_quota_exceeded"}
    refusal = httpx.Response(429, json={"detail": {"error": error}})
    with pytest.raises(LLMUsageLimitError) as e:
        await _client([], refusal=refusal).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert e.value.detail == "This assistant has been blocked"


async def test_a_refused_key_is_not_a_usage_limit() -> None:
    refusal = httpx.Response(401, json={"detail": "Invalid or missing API key"})
    with pytest.raises(LLMProviderError) as e:
        await _client([], refusal=refusal).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert e.value.error_code == 503


@pytest.mark.parametrize(
    ("stage", "seconds"), [(Stage.REPLY, 60), (Stage.QUIZ_GRADING, 60), (Stage.QUIZ_GENERATION, 180)]
)
async def test_a_call_has_one_time_limit_and_is_not_made_again(stage: Stage, seconds: int) -> None:
    """LAMB cannot limit the tokens: asking again would pay twice for a model stuck in a loop."""
    limits: list[dict] = []

    def silent(request: httpx.Request) -> httpx.Response:
        limits.append(request.extensions["timeout"])
        raise httpx.ReadTimeout("nothing", request=request)

    sdk = openai.AsyncOpenAI(
        api_key="k", max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(silent))
    )
    with pytest.raises(LLMProviderError):
        await LambLLMClient(sdk, ASSISTANTS).structured(stage, LLMRequest("sys", "user"))
    assert [(t["connect"], t["read"]) for t in limits] == [(5, seconds)]


async def test_a_broken_connection_is_tried_once_more() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("reset", request=request)

    transport = httpx.MockTransport(handler)
    sdk = openai.AsyncOpenAI(api_key="k", max_retries=0, http_client=httpx.AsyncClient(transport=transport))
    with pytest.raises(LLMProviderError):
        await LambLLMClient(sdk, ASSISTANTS).structured(Stage.DIAGNOSIS, LLMRequest(STORED, "pregunta", SCHEMA))
    assert calls == 2


async def test_a_nearly_valid_answer_is_repaired_and_then_held_to_the_schema() -> None:
    data, _ = await _client([], '{"nota": "bé"}}').structured(Stage.DIAGNOSIS, LLMRequest(STORED, "user", SCHEMA))
    assert data == {"nota": "bé"}


@pytest.fixture
def lamb(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "lamb")
    monkeypatch.setenv("LAMB_API_KEY", "lamb-key")
    monkeypatch.setenv("LAMB_BASE_URL", "https://lamb.example/v1")
    monkeypatch.setenv("LAMB_ASSISTANTS", str(ASSISTANTS))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")


@pytest.mark.usefixtures("lamb")
def test_the_factory_calls_lamb_with_its_own_key() -> None:
    client = make_llm_client(Config())
    sdk = client._endpoint._client  # type: ignore[attr-defined]
    assert (
        sdk.max_retries == 0
        and sdk.api_key == "lamb-key"
        and str(sdk.base_url).rstrip("/") == "https://lamb.example/v1"
    )


@pytest.mark.usefixtures("lamb")
def test_without_lambs_key_the_openai_one_is_never_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LAMB_API_KEY")
    with pytest.raises(ValueError, match="LAMB_API_KEY is not set"):
        make_llm_client(Config())


@pytest.mark.usefixtures("lamb")
def test_the_start_names_the_missing_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    assert not any("LAMB" in p for p in Config().startup_problems())
    monkeypatch.delenv("LAMB_ASSISTANTS")
    monkeypatch.delenv("LAMB_BASE_URL")
    assert sum("LLM_PROVIDER=lamb" in p for p in Config().startup_problems()) == 2
