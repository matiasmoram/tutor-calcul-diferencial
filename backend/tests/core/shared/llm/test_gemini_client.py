"""The exact call that reaches Gemini, and which of its failures are waited out."""

import json
import re

import httpx
import pytest
from google import genai
from google.genai import types

from core.shared.llm.client import Image, LLMError, LLMProviderError, LLMRequest, Stage
from core.shared.llm.infra import gemini_client
from core.shared.llm.infra.gemini_client import MAX_WAIT_S, GeminiLLMClient
from core.shared.llm.infra.stage_configs import StageConfig

SCHEMA: dict[str, object] = {"type": "object", "properties": {"a": {"type": "string"}}}
STAGES = {
    Stage.DIAGNOSIS: StageConfig("gemini-strong", "high", max_tokens=3000),
    Stage.REPLY: StageConfig("gemini-fast", "", max_tokens=1500),
}
ANSWER = {
    "candidates": [{"finishReason": "STOP", "content": {"role": "model", "parts": [{"text": '{"a": "b"}'}]}}],
    "usageMetadata": {
        "promptTokenCount": 90,
        "candidatesTokenCount": 7,
        "thoughtsTokenCount": 5,
        "cachedContentTokenCount": 64,
    },
}


class Provider:
    """Answers with the given responses in order, then always with the last one."""

    def __init__(self, *responses: httpx.Response | httpx.TransportError) -> None:
        self._responses = responses
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self._responses[min(len(self.requests), len(self._responses)) - 1]
        if isinstance(response, httpx.TransportError):
            raise response
        return response

    def client(self) -> GeminiLLMClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self))
        options = types.HttpOptions(httpx_async_client=http)
        return GeminiLLMClient(STAGES, genai.Client(api_key="test-key", http_options=options))


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The seconds the client asked to sleep, without sleeping."""
    asked: list[float] = []

    async def sleep(seconds: float) -> None:
        asked.append(seconds)

    monkeypatch.setattr(gemini_client.asyncio, "sleep", sleep)
    return asked


def _error(code: int, *details: dict[str, object]) -> httpx.Response:
    return httpx.Response(code, json={"error": {"code": code, "message": "no", "status": "X", "details": details}})


def _body(request: httpx.Request) -> dict:
    """The SDK mixes `mime_type` and `mimeType` in a request; the API takes both."""
    return json.loads(re.sub(rb'_([a-z])(?=\w*":)', lambda m: m[1].upper(), request.content))


def _ok() -> httpx.Response:
    return httpx.Response(200, json=ANSWER)


async def test_a_structured_call_with_an_image() -> None:
    provider = Provider(_ok())
    request = LLMRequest("Respon en JSON.", "pregunta", SCHEMA, Image(b"png", "image/png"), context="fitxa")
    data, meta = await provider.client().structured(Stage.DIAGNOSIS, request)
    assert data == {"a": "b"}
    [sent] = provider.requests
    body = _body(sent)
    assert sent.url.path.endswith("/gemini-strong:generateContent")
    assert body["systemInstruction"]["parts"] == [{"text": "Respon en JSON."}]
    [content] = body["contents"]
    assert content["parts"] == [
        {"inlineData": {"data": "cG5n", "mimeType": "image/png"}},
        {"text": "fitxa\n\npregunta"},  # the part that repeats goes first, for the provider's cache
    ]
    config = body["generationConfig"]
    assert config["maxOutputTokens"] == 3000 and config["thinkingConfig"] == {"thinkingLevel": "HIGH"}
    assert config["responseMimeType"] == "application/json" and config["responseJsonSchema"] == SCHEMA
    assert (meta.model, meta.input_tokens, meta.output_tokens, meta.cached_tokens) == ("gemini-strong", 90, 12, 64)


async def test_a_plain_text_call_asks_for_no_schema() -> None:
    provider = Provider(_ok())
    data, _ = await provider.client().structured(Stage.REPLY, LLMRequest("sys", "pregunta"))
    assert data == {"text": '{"a": "b"}'}
    config = _body(provider.requests[0])["generationConfig"]
    assert config == {"maxOutputTokens": 1500, "thinkingConfig": {"thinkingLevel": "LOW"}}


async def test_a_minute_quota_is_waited_as_long_as_the_provider_says(waits: list[float]) -> None:
    retry = {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "11s"}
    provider = Provider(_error(429, retry), _ok())
    data, _ = await provider.client().structured(Stage.DIAGNOSIS, LLMRequest("sys", "user", SCHEMA))
    assert data == {"a": "b"} and waits == [12.0]


@pytest.mark.parametrize("failure", [_error(503), httpx.ConnectError("no route")], ids=["overloaded", "unreachable"])
async def test_a_passing_failure_is_tried_again(
    waits: list[float], failure: httpx.Response | httpx.TransportError
) -> None:
    provider = Provider(failure, _ok())
    data, _ = await provider.client().structured(Stage.DIAGNOSIS, LLMRequest("sys", "user", SCHEMA))
    assert data == {"a": "b"} and len(waits) == 1


async def test_a_quota_that_does_not_clear_is_given_up_in_bounded_time(waits: list[float]) -> None:
    provider = Provider(_error(429))
    with pytest.raises(LLMProviderError) as e:
        await provider.client().structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert e.value.error_code == 429
    assert waits and sum(waits) <= MAX_WAIT_S


async def test_a_daily_quota_is_not_waited(waits: list[float]) -> None:
    violation = {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}
    daily = {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [violation]}
    provider = Provider(_error(429, daily), _ok())
    with pytest.raises(LLMProviderError):
        await provider.client().structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert waits == [] and len(provider.requests) == 1


async def test_a_rejected_key_is_neither_retried_nor_quoted(waits: list[float]) -> None:
    provider = Provider(httpx.Response(400, json={"error": {"code": 400, "message": "API key AIza-x not valid"}}))
    with pytest.raises(LLMProviderError) as e:
        await provider.client().structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert e.value.error_code == 503 and "AIza" not in f"{e.value} {e.value.message}"
    assert waits == [] and len(provider.requests) == 1


async def test_a_blocked_prompt_is_a_billed_failure() -> None:
    blocked = {"promptFeedback": {"blockReason": "SAFETY"}, "usageMetadata": {"promptTokenCount": 90}}
    with pytest.raises(LLMError, match="no candidates") as e:
        await Provider(httpx.Response(200, json=blocked)).client().structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert e.value.meta is not None and e.value.meta.input_tokens == 90
