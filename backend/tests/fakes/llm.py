"""The LLM boundary fake: replays scripted JSON outputs per stage. The model is the one thing we mock."""

import asyncio
from collections import defaultdict
from collections.abc import Mapping, Sequence

from core.shared.llm.client import CallMeta, JsonObject, LLMClient, LLMError, LLMRequest, Stage


class ScriptedLLMClient(LLMClient):
    def __init__(self, script: Mapping[Stage, Sequence[JsonObject | Exception]]) -> None:
        self._script = {stage: list(outputs) for stage, outputs in script.items()}
        self.requests: dict[Stage, list[LLMRequest]] = defaultdict(list)

    def model_for(self, stage: Stage) -> str:
        return "scripted"

    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        self.requests[stage].append(request)
        outputs = self._script.get(stage)
        if not outputs:
            raise LLMError(f"{stage}: script exhausted")
        out = outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out, CallMeta(stage=stage, model="scripted", latency_ms=1, input_tokens=10, output_tokens=2)

    def then(self, stage: Stage, *outputs: JsonObject | Exception) -> "ScriptedLLMClient":
        """Appends outputs for `stage` (for fixtures built before the test knows its script)."""
        self._script.setdefault(stage, []).extend(outputs)
        return self

    def calls(self, stage: Stage) -> int:
        return len(self.requests[stage])


class SlowLLM(ScriptedLLMClient):
    """The scripted model, answering after `delay` seconds."""

    def __init__(self, script: Mapping[Stage, Sequence[JsonObject | Exception]], delay: float) -> None:
        super().__init__(script)
        self._delay = delay

    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        await asyncio.sleep(self._delay)
        return await super().structured(stage, request)
