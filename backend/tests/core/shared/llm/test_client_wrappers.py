import pytest

from core.shared.llm.call_scope import call_scope
from core.shared.llm.client import (
    LLMError,
    LLMRequest,
    MalformedOutputError,
    Stage,
)
from core.shared.llm.infra.logged_client import LoggedLLMClient
from core.shared.llm.infra.retrying_client import RetryingLLMClient
from core.shared.llm.infra.stage_router import StageRouter
from core.shared.llm_calls.domain.llm_call import LLMCall
from core.shared.llm_calls.domain.repository import LLMCallRepository
from core.shared.llm_calls.infra.sqlmodel_repository import SQLModelLLMCallRepository
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.fakes.llm import ScriptedLLMClient


async def test_a_malformed_answer_is_asked_again_once() -> None:
    inner = ScriptedLLMClient({Stage.GUARD: [MalformedOutputError("guard: bad"), {"ok": True}]})
    assert (await RetryingLLMClient(inner).structured(Stage.GUARD, LLMRequest("s", "u", {})))[0] == {"ok": True}
    assert inner.calls(Stage.GUARD) == 2
    twice = ScriptedLLMClient({Stage.GUARD: [MalformedOutputError("a"), MalformedOutputError("b"), {"ok": True}]})
    with pytest.raises(MalformedOutputError, match="b"):
        await RetryingLLMClient(twice).structured(Stage.GUARD, LLMRequest("s", "u", {}))
    # Truncation or a provider failure would only fail again (and cost again): never retried.
    truncated = ScriptedLLMClient({Stage.GUARD: [LLMError("guard: output truncated"), {"ok": True}]})
    with pytest.raises(LLMError, match="truncated"):
        await RetryingLLMClient(truncated).structured(Stage.GUARD, LLMRequest("s", "u", {}))
    assert truncated.calls(Stage.GUARD) == 1


async def test_stage_router_sends_each_stage_to_its_backend() -> None:
    a = ScriptedLLMClient({Stage.DIAGNOSIS: [{"x": 1}]})
    b = ScriptedLLMClient({Stage.REPLY: [{"text": "hola"}]})
    router = StageRouter({Stage.DIAGNOSIS: a, Stage.REPLY: b})
    assert (await router.structured(Stage.DIAGNOSIS, LLMRequest("s", "u", {})))[0] == {"x": 1}
    assert (await router.structured(Stage.REPLY, LLMRequest("s", "u")))[0] == {"text": "hola"}
    assert a.calls(Stage.DIAGNOSIS) == 1 and b.calls(Stage.REPLY) == 1


async def test_every_call_is_logged_with_its_scope_even_failures(session_provider: SQLModelSessionProvider) -> None:
    calls = SQLModelLLMCallRepository(session_provider)
    inner = ScriptedLLMClient({Stage.REPLY: [{"text": "hola"}], Stage.GUARD: [RuntimeError("boom")]})
    llm = LoggedLLMClient(inner, calls)
    with call_scope("s9", turn=3):
        assert (await llm.structured(Stage.REPLY, LLMRequest("sys", "user")))[0] == {"text": "hola"}
        with pytest.raises(RuntimeError):
            await llm.structured(Stage.GUARD, LLMRequest("sys", "user", {}))
    logged = await calls.of_session("s9")
    assert [(c.stage, c.ok, c.turn) for c in reversed(logged)] == [("reply", True, 3), ("guard", False, 3)]
    assert logged[1].response == {"text": "hola"} and logged[1].input_tokens == 10
    assert logged[0].error == "RuntimeError: boom" and logged[0].prompt is None  # prompts only with LOG_PROMPTS


async def test_a_malformed_answer_is_logged_as_it_was_written(session_provider: SQLModelSessionProvider) -> None:
    calls = SQLModelLLMCallRepository(session_provider)
    llm = LoggedLLMClient(ScriptedLLMClient({Stage.GUARD: [MalformedOutputError("bad", "{a\x00b\ud800")]}), calls)
    with call_scope("s9", turn=1), pytest.raises(MalformedOutputError):
        await llm.structured(Stage.GUARD, LLMRequest("sys", "user", {}))
    [logged] = await calls.of_session("s9")
    assert not logged.ok and logged.response == {"text": r"{a\u0000b\ud800"}


async def test_a_failing_log_never_breaks_the_call() -> None:
    class BrokenLog(LLMCallRepository):
        async def add(self, call: LLMCall) -> None:
            raise OSError("database down")

        async def of_session(self, session_id: str, limit: int = 500) -> list[LLMCall]:
            return []

    llm = LoggedLLMClient(ScriptedLLMClient({Stage.REPLY: [{"text": "ok"}]}), BrokenLog())
    assert (await llm.structured(Stage.REPLY, LLMRequest("s", "u")))[0] == {"text": "ok"}
