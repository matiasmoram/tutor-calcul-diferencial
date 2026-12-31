"""A LiteLLM proxy refuses a call over its token budget with a 429. It is not a busy model: waiting a moment does not
help, so it is its own error. The bodies are the ones LiteLLM 1.102.1 sends: its own refusal keeps
`type: budget_exceeded`; one reworded by a callback that answers with an HTTPException arrives as `auth_error`."""

from collections.abc import Callable

import httpx
import openai
import pytest
from loguru import logger

from core.shared.llm.client import LLMProviderError, LLMRequest, LLMUsageLimitError, Stage
from core.shared.llm.infra.openai_client import LITELLM, OPENAI, Gateway, OpenAILLMClient
from core.shared.llm.infra.provider_errors import PROVIDER_BUSY, PROVIDER_UNAVAILABLE
from core.shared.llm.infra.stage_configs import StageConfig

REWORDED = "Token limit for this time slot reached: 3,100 of 3,000 tokens used in the current 10-minute slot."


def _client(
    status: int, error_type: str, message: str = "Budget has been exceeded!", gateway: Gateway = LITELLM
) -> OpenAILLMClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"error": {"message": message, "type": error_type, "param": "None", "code": str(status)}}
        return httpx.Response(status, json=body)

    sdk = openai.AsyncOpenAI(
        api_key="k", max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    return OpenAILLMClient({Stage.REPLY: StageConfig("m", "")}, sdk, gateway=gateway)


@pytest.mark.parametrize(
    ("error_type", "message"), [("budget_exceeded", "Budget has been exceeded!"), ("auth_error", REWORDED)]
)
async def test_a_budget_refusal_is_a_usage_limit(error_type: str, message: str) -> None:
    with pytest.raises(LLMUsageLimitError) as e:
        await _client(429, error_type, message).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert isinstance(e.value, LLMProviderError) and e.value.error_code == 429
    assert e.value.message != PROVIDER_BUSY
    assert e.value.detail == message


async def test_the_student_never_reads_the_proxys_own_words() -> None:
    with pytest.raises(LLMUsageLimitError) as e:
        await _client(429, "auth_error", REWORDED).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert "Token limit" not in e.value.message and "3,000" not in e.value.message


async def test_a_rate_limit_of_the_proxy_stays_a_busy_model() -> None:
    with pytest.raises(LLMProviderError) as e:
        await _client(429, "throttling_error").structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert not isinstance(e.value, LLMUsageLimitError) and e.value.message == PROVIDER_BUSY


async def test_a_refused_key_is_not_a_usage_limit() -> None:
    """A blocked or unknown key is also an `auth_error`, but a 401."""
    with pytest.raises(LLMProviderError) as e:
        await _client(401, "auth_error").structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert not isinstance(e.value, LLMUsageLimitError) and e.value.message == PROVIDER_UNAVAILABLE


async def test_only_a_proxy_refuses_a_budget() -> None:
    """The same words from a provider mean something else."""
    with pytest.raises(LLMProviderError) as e:
        await _client(429, "auth_error", gateway=OPENAI).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert not isinstance(e.value, LLMUsageLimitError)


async def test_a_failure_is_logged_under_the_name_of_the_gateway() -> None:
    lines: list[str] = []
    sink = logger.add(lines.append, format="{message}")
    try:
        with pytest.raises(LLMProviderError):
            await _client(500, "internal_server_error").structured(Stage.REPLY, LLMRequest("sys", "user"))
    finally:
        logger.remove(sink)
    assert any("LiteLLM call failed" in line for line in lines)


async def _calls(failure: Callable[[httpx.Request], httpx.Response], gateway: Gateway) -> tuple[int, bool]:
    """How many times the first answer is asked for when it fails so, and whether the call ends well."""
    attempts: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        if len(attempts) == 1:
            return failure(request)
        choice = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "hola"}}
        body = {"id": "x", "object": "chat.completion", "created": 1, "model": "m", "choices": [choice]}
        return httpx.Response(200, json=body)

    sdk = openai.AsyncOpenAI(
        api_key="k", max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    client = OpenAILLMClient({Stage.REPLY: StageConfig("m", "")}, sdk, gateway=gateway)
    try:
        await client.structured(Stage.REPLY, LLMRequest("sys", "user"))
    except LLMProviderError:
        return len(attempts), False
    return len(attempts), True


def _broken(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("reset", request=request)


def _silent(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("nothing", request=request)


def _unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("no connection", request=request)


async def test_only_a_broken_connection_to_a_proxy_is_tried_again() -> None:
    assert await _calls(_broken, LITELLM) == (2, True)
    assert await _calls(_broken, OPENAI) == (1, False)  # its SDK does it
    assert await _calls(_unreachable, LITELLM) == (2, True)  # nothing was sent: nothing is paid twice
    assert await _calls(_silent, LITELLM) == (1, False)
    assert await _calls(lambda _: httpx.Response(429, json={}), LITELLM) == (1, False)
    assert await _calls(lambda _: httpx.Response(500, json={}), LITELLM) == (1, False)
