"""The exact call that reaches Anthropic, and its failures in neutral words."""

import json
from collections.abc import Callable

import anthropic
import httpx2 as httpx  # the SDK has its own copy of it, and refuses any other client
import pytest

from core.shared.llm.client import Image, LLMProviderError, LLMRequest, Stage
from core.shared.llm.infra.anthropic_client import AnthropicLLMClient
from core.shared.llm.infra.provider_errors import PROVIDER_BUSY, PROVIDER_UNAVAILABLE, PROVIDER_UNREACHABLE
from core.shared.llm.infra.stage_configs import StageConfig

SCHEMA: dict[str, object] = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
STAGES = {
    Stage.DIAGNOSIS: StageConfig("strong", "medium", max_tokens=3000),
    Stage.REPLY: StageConfig("fast", "low", max_tokens=1500),
}


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> AnthropicLLMClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return AnthropicLLMClient(STAGES, anthropic.AsyncAnthropic(api_key="k", max_retries=0, http_client=http))


def _answering(sent: list[dict], text: str) -> AnthropicLLMClient:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        usage = {
            "input_tokens": 10,
            "cache_read_input_tokens": 64,
            "cache_creation_input_tokens": 16,
            "output_tokens": 7,
        }
        message = {"id": "x", "type": "message", "role": "assistant", "model": "m", "usage": usage}
        content = [{"type": "text", "text": text}]
        return httpx.Response(200, json=message | {"content": content, "stop_reason": "end_turn"})

    return _client(handler)


async def test_a_structured_call_with_an_image_caches_the_context() -> None:
    sent: list[dict] = []
    request = LLMRequest("Respon en JSON.", "pregunta", SCHEMA, Image(b"png", "image/png"), context="fitxa")
    data, meta = await _answering(sent, "{}").structured(Stage.DIAGNOSIS, request)
    assert data == {}
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "cG5n"}}
    context = {"type": "text", "text": "fitxa", "cache_control": {"type": "ephemeral"}}
    assert sent == [
        {
            "model": "strong",
            "max_tokens": 3000,
            "system": "Respon en JSON.",
            "messages": [{"role": "user", "content": [image, context, {"type": "text", "text": "pregunta"}]}],
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        }
    ]
    # Anthropic counts the cached tokens apart; here the input is all of them.
    assert (meta.model, meta.input_tokens, meta.output_tokens, meta.cached_tokens) == ("strong", 90, 7, 64)


async def test_a_plain_text_call() -> None:
    sent: list[dict] = []
    data, _ = await _answering(sent, "Hola").structured(Stage.REPLY, LLMRequest("Ets el tutor.", "pregunta"))
    assert data == {"text": "Hola"}
    assert sent[0]["messages"] == [{"role": "user", "content": "pregunta"}]
    assert sent[0]["output_config"] == {"effort": "low"}


@pytest.mark.parametrize(("status", "message", "code"), [(401, PROVIDER_UNAVAILABLE, 503), (429, PROVIDER_BUSY, 429)])
async def test_provider_status_errors_are_neutral(status: int, message: str, code: int) -> None:
    body = {"type": "error", "error": {"type": "x", "message": "invalid x-api-key sk-ant-place**lder"}}
    with pytest.raises(LLMProviderError) as e:
        await _client(lambda _: httpx.Response(status, json=body)).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert (str(e.value), e.value.message, e.value.error_code) == (message, message, code)


async def test_an_unreachable_provider_is_a_neutral_502() -> None:
    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"no route to {request.url}", request=request)

    with pytest.raises(LLMProviderError) as e:
        await _client(refused).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert (e.value.message, e.value.error_code) == (PROVIDER_UNREACHABLE, 502)
