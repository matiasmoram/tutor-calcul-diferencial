from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict


class ModelUsage(BaseModel):
    """What one model call cost, as kept in generation and verification logs, grading results and turn traces."""

    model_config = ConfigDict(frozen=True)

    model: str
    latency_ms: int
    input_tokens: int = 0  # total prompt tokens, cached ones included
    output_tokens: int = 0
    cached_tokens: int = 0  # prompt tokens served from the provider's prompt cache

    @classmethod
    def total(cls, calls: Sequence["ModelUsage"]) -> "ModelUsage | None":
        """Several calls of one stage made in parallel: their tokens summed, the latency of the slowest."""
        if not calls:
            return None
        return cls(
            model=calls[0].model,
            latency_ms=max(c.latency_ms for c in calls),
            input_tokens=sum(c.input_tokens for c in calls),
            output_tokens=sum(c.output_tokens for c in calls),
            cached_tokens=sum(c.cached_tokens for c in calls),
        )
