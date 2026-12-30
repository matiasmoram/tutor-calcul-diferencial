from core.mistakes.domain.ports import ReferenceHasher
from core.mistakes.domain.values.mistake_source import MistakeSource
from core.mistakes.infra.prompts import reference_hash


class PromptReferenceHasher(ReferenceHasher):
    """sha256 of the reference as the prompts show it to the models and to the offline reviewers."""

    def reference_hash(self, source: MistakeSource) -> str:
        return reference_hash(source)
