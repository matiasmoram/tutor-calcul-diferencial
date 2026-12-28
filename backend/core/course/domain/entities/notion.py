import re
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from core.shared.domain.ids import TheoryItemId


class Notion(BaseModel):
    """How the course writes one notion its notes introduce, or one result it calls by name
    (`backend/graf/nocions.yaml`)."""

    kind: Literal["notion", "result"]
    name: str = ""
    item_id: TheoryItemId | None = None  # None: known from before the course; it only stops other names from matching
    words: list[str] = Field(default_factory=list)  # regexes over the prose
    formulas: list[str] = Field(default_factory=list)  # regexes inside $…$
    since: TheoryItemId | None = None  # first item of the notes where the name means this
    until: TheoryItemId | None = None  # and the last one

    @model_validator(mode="after")
    def _patterns_compile(self) -> Self:
        if not self.words and not self.formulas:
            raise ValueError(f"notion {self.name or self.item_id}: no way of writing it")
        for pattern in [*self.words, *self.formulas]:
            re.compile(pattern)
        return self

    @property
    def names_a_result(self) -> bool:
        """Whether its words are the name of a result, or what must not be taken for one. A name that changes its meaning
        along the notes (`until`) is left out: who reads a text does not say where in the notes it stands."""
        return (self.kind == "result" and self.until is None) or (self.item_id is None and bool(self.words))
