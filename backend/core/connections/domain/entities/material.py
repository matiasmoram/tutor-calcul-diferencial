"""What there is to practise with, besides the exercises. Other contexts own it: here, only what a link needs."""

from collections.abc import Sequence

from pydantic import BaseModel

from core.shared.domain.ids import TheoryItemId


class Piece(BaseModel):
    """A proof to order or a challenge, with the items of the notes it is about. The ones that give its solution away
    are not among them."""

    id: str
    title: str
    items: Sequence[TheoryItemId]


class Material(BaseModel):
    documents: frozenset[str]  # the exercises and results with a document of "Troba l'error" ready
    quizzes: frozenset[str]  # the topics and results with a quiz ready
    proofs: Sequence[Piece]
    challenges: Sequence[Piece]


class Practice(BaseModel):
    """What there is about one result."""

    document: bool
    quiz: bool
    proofs: list[Piece]
    challenges: list[Piece]
    exercises: list[str]  # those whose statement names it, never those it solves
