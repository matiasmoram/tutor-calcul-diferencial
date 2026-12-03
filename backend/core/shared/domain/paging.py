"""Reading the practice sessions of a scope in pages, oldest first."""

import math
from collections.abc import Callable, Sequence
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.shared.domain.ids import SessionId

MAX_PAGE = 50  # a page of tutor sessions with their turns is held in memory at once


class Cursor(BaseModel):
    """The last session of a page: when it was opened and, as several may open at the same instant, which one it is."""

    model_config = ConfigDict(frozen=True)

    at: float
    id: SessionId

    def __str__(self) -> str:
        return f"{self.at!r}:{self.id}"

    @classmethod
    def parse(cls, raw: str) -> "Cursor":
        """Raises ValueError for a text that is no cursor."""
        at, _, session_id = raw.partition(":")
        cursor = cls(at=float(at), id=SessionId(session_id))
        if not math.isfinite(cursor.at):
            raise ValueError(f"invalid cursor: {raw!r}")
        return cursor


class Period(BaseModel):
    """The sessions opened from `since`, included, until `until`, excluded."""

    model_config = ConfigDict(frozen=True)

    since: float | None = None
    until: float | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.since is not None and self.until is not None and self.until < self.since:
            raise ValueError("the period ends before it starts")
        return self


class PageRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    period: Period = Period()
    after: Cursor | None = None
    limit: int = Field(default=MAX_PAGE, ge=1, le=MAX_PAGE)


class Page[T](BaseModel):
    items: list[T]
    next: Cursor | None  # None: this is the last page

    @classmethod
    def of(cls, found: Sequence[T], limit: int, cursor_of: Callable[[T], Cursor]) -> "Page[T]":
        """`found` is what there is from the page's start, read up to one item past the `limit`."""
        items = list(found[:limit])
        return cls(items=items, next=cursor_of(items[-1]) if len(found) > limit else None)
