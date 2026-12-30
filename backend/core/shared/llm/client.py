import base64
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum

from core.shared.domain.exceptions import DomainException
from core.shared.domain.model_usage import ModelUsage

type JsonObject = dict[str, object]


UNUSABLE_ANSWER = "El model no ha donat una resposta que es pugui fer servir. Torna-ho a provar."


class LLMError(DomainException):
    """Any failed model call: transport, refusal, truncation, invalid JSON. Callers fail closed on it.
    `message` is safe for any user; what went wrong is in `detail`, which is also `str(e)`, for the logs."""

    # Set when the provider answered (and billed) before the answer turned out unusable, so the tokens still count.
    meta: "CallMeta | None" = None

    def __init__(self, detail: str, *, message: str = UNUSABLE_ANSWER, error_code: int = 502) -> None:
        super().__init__(message, error_code)
        self.detail = detail
        self.args = (detail,)


class TruncatedOutputError(LLMError):
    """The model hit the stage's max_tokens before finishing. Asking again for the same output would only be cut
    again: a caller that can split the work asks for less instead."""


class MalformedOutputError(LLMError):
    """The model answered, but the text is unusable: invalid JSON, or characters no text can carry (NUL and other
    control characters, lone surrogates). A sampling glitch, not a provider failure: asking again usually works."""

    def __init__(self, detail: str, answer: str | None = None) -> None:
        super().__init__(detail)
        self.answer = answer  # what the model wrote, for the call log only: it may quote the student


class LLMProviderError(LLMError):
    """The provider rejected or could not serve the call (bad key 401, rate limit 429, outage 502).
    Clients translate their SDK's exceptions into this, so no other layer depends on an SDK.
    `str(e)` is `message` here: it is stored with the call, and the provider's own text may carry a key fragment."""

    def __init__(self, message: str, error_code: int = 502, *, detail: str = "") -> None:
        super().__init__(detail or message, message=message, error_code=error_code)
        self.args = (message,)


class LLMQuotaExhaustedError(LLMProviderError):
    """The account has no credit or quota left (OpenAI 429 of type `insufficient_quota`). Unlike a rate limit it does not
    clear by waiting: never retried."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            "El servei d'IA no està disponible ara mateix. Torna-ho a provar més tard.", 503, detail=detail
        )


class LLMUsageLimitError(LLMProviderError):
    """The gateway refused the call because a token budget (a time slot, a student's allowance, an activity's pool) is
    spent. Waiting a moment does not help, unlike a rate limit."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            "S'ha esgotat la quota d'ús de la IA per a aquesta activitat. Torna-ho a provar més tard o parla'n amb el "
            "teu professor o professora.",
            429,
            detail=detail,
        )


class Stage(StrEnum):
    DIAGNOSIS = "diagnosis"
    REPLY = "reply"
    GUARD = "guard"
    TRANSCRIPTION = "transcription"
    MISTAKES_GENERATION = "mistakes_generation"
    MISTAKES_VERIFICATION = "mistakes_verification"
    MISTAKES_JUDGEMENT = "mistakes_judgement"
    MISTAKES_GRADING = "mistakes_grading"
    MISTAKES_HINT = "mistakes_hint"
    QUIZ_GENERATION = "quiz_generation"
    QUIZ_VERIFICATION = "quiz_verification"
    QUIZ_AUDIT = "quiz_audit"
    QUIZ_GRADING = "quiz_grading"
    QUIZ_EXTRACTION = "quiz_extraction"


@dataclass
class CallMeta:
    stage: str
    model: str
    latency_ms: int
    input_tokens: int = 0  # total prompt tokens, cached ones included
    output_tokens: int = 0
    cached_tokens: int = 0  # prompt tokens served from the provider's prompt cache

    def usage(self) -> ModelUsage:
        return ModelUsage(
            model=self.model,
            latency_ms=self.latency_ms,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            cached_tokens=self.cached_tokens,
        )


@contextmanager
def billed(meta: CallMeta) -> Iterator[None]:
    """Reading an answer the provider already billed: a refused, truncated, empty or malformed answer raises its
    LLMError with ``meta`` attached, so callers still count its tokens."""
    try:
        yield
    except LLMError as e:
        e.meta = meta
        raise


@dataclass(frozen=True)
class Image:
    data: bytes
    media_type: str  # image/jpeg, image/png, image/webp

    def b64(self) -> str:
        return base64.b64encode(self.data).decode("ascii")


@dataclass
class LLMRequest:
    system: str
    user: str
    schema: JsonObject | None = None  # None: plain text, returned as {"text": ...}
    image: Image | None = None
    # Static per-exercise prefix (sheet, theory). Sent before `user` so providers serve it from their prompt cache.
    context: str | None = None


class LLMClient(ABC):
    @abstractmethod
    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        """Schema-valid JSON for ``request.schema``; with no schema, ``{"text": <prose>}``.

        Prose full of LaTeX is asked for as plain text: forcing it through JSON escaping breaks it on small
        models (``\\delta`` -> carriage return + ``elta``)."""

    @abstractmethod
    def model_for(self, stage: Stage) -> str: ...
