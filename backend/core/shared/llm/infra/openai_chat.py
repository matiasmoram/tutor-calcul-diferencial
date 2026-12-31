"""One call to an endpoint that speaks OpenAI's Chat Completions: what every such provider shares."""

import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

import httpx
import openai
from loguru import logger
from openai.types.chat.chat_completion import ChatCompletion, Choice

from core.shared.domain.clock import Clock, SystemClock
from core.shared.llm.client import (
    CallMeta,
    Image,
    JsonObject,
    LLMError,
    LLMQuotaExhaustedError,
    LLMRequest,
    LLMUsageLimitError,
    Stage,
    TruncatedOutputError,
    billed,
)
from core.shared.llm.infra.model_output import parse_json, plain_text
from core.shared.llm.infra.provider_errors import provider_failure


def _error_object(body: object) -> Mapping[str, object]:
    """Where the SDK leaves OpenAI's `error` object."""
    return body if isinstance(body, dict) else {}


@dataclass(frozen=True)
class Gateway:
    """What differs between the endpoints: their failures, and how the JSON of their answers is read."""

    name: str  # in the log
    budget_refusals: frozenset[str] = frozenset()  # the `type` of a 429 that refuses a spent budget
    error_object: Callable[[object], Mapping[str, object]] = _error_object  # its error in the body of an answer
    # Whether a call whose connection breaks, or is never made, is tried once more, so as not to throw away the paid
    # calls of the turn before it. For a gateway that retries its providers itself: an answer of its own, or silence, is
    # never asked for again.
    reconnect: bool = False
    loads: Callable[[str], object] = json.loads  # how the JSON of an answer is read


class ChatEndpoint:
    def __init__(self, client: openai.AsyncOpenAI, gateway: Gateway, clock: Clock | None = None) -> None:
        self._client = client
        self._gateway = gateway
        self._clock = clock or SystemClock()

    async def ask(self, stage: Stage, request: LLMRequest, call: Mapping[str, object]) -> tuple[JsonObject, CallMeta]:
        """`call`: the arguments of `chat.completions.create`, which each provider makes from the request."""
        t0 = self._clock.monotonic()
        response = await self._translated(self._create(call))
        usage = response.usage
        details = usage.prompt_tokens_details if usage else None
        meta = CallMeta(
            stage=stage,
            model=str(call["model"]),
            latency_ms=int((self._clock.monotonic() - t0) * 1000),
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            cached_tokens=(details.cached_tokens or 0) if details else 0,
        )
        with billed(meta):
            if not response.choices:
                raise LLMError(f"{stage}: an answer without choices")
            return _answer(stage, request, response.choices[0], self._gateway.loads), meta

    async def _create(self, call: Mapping[str, object]) -> ChatCompletion:
        create = self._client.chat.completions.create
        try:
            return await create(**call)  # type: ignore[call-overload]
        except openai.APIConnectionError as e:
            # Silence after the call was sent may be a model at work. Without a connection nothing was sent.
            silent = isinstance(e, openai.APITimeoutError) and not isinstance(e.__cause__, httpx.ConnectTimeout)
            if silent or not self._gateway.reconnect:
                raise
            logger.warning("{} connection broken, calling once more: {}", self._gateway.name, e)
            return await create(**call)  # type: ignore[call-overload]

    async def _translated[T](self, call: Awaitable[T]) -> T:
        name = self._gateway.name
        try:
            return await call
        except openai.RateLimitError as e:
            # `code` says which quota (a balance spent is "credit_balance_exhausted"); `type` is the same for all.
            if "insufficient_quota" in (e.type, e.code):
                logger.error("LLM quota exhausted, not retrying: {}", e.message)
                raise LLMQuotaExhaustedError(e.message) from e
            error = self._gateway.error_object(e.body)
            if error.get("type") in self._gateway.budget_refusals:
                detail = str(error.get("message") or e.message)
                logger.warning("LLM usage limit reached: {}", detail)
                raise LLMUsageLimitError(detail) from e
            raise provider_failure(name, e.status_code, e.message) from e
        except openai.APIStatusError as e:
            raise provider_failure(name, e.status_code, e.message) from e
        except openai.APIConnectionError as e:
            raise provider_failure(name, None, str(e)) from e


def user_message(text: str, image: Image | None) -> dict[str, object]:
    if image is None:
        return {"role": "user", "content": text}
    url = f"data:{image.media_type};base64,{image.b64()}"
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": url, "detail": "high"}},
        ],
    }


def _answer(stage: Stage, request: LLMRequest, choice: Choice, loads: Callable[[str], object]) -> JsonObject:
    if choice.message.refusal:
        raise LLMError(f"{stage}: model refused")  # without its words: they may quote the student
    if choice.finish_reason == "length":
        raise TruncatedOutputError(f"{stage}: output truncated by the token limit")
    if not choice.message.content:
        raise LLMError(f"{stage}: empty response (finish_reason={choice.finish_reason})")
    if request.schema is None:
        return plain_text(stage, choice.message.content)
    return parse_json(stage, choice.message.content, loads)
