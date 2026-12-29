"""What there is to practise with, besides the exercises. Other contexts own it: here, only what a link needs."""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from core.connections.domain.values.next_step import NextStep
from core.shared.domain.ids import TheoryItemId


class Piece(BaseModel):
    """A proof to order or a challenge, with the items of the notes it is about: of a challenge, the definitions it uses
    and the result it puts to the test. Never the ones that give its solution away."""

    id: str
    title: str
    items: Sequence[TheoryItemId]


class ShownSolutions(BaseModel):
    """The challenges that are solved by a function printed in a quiz, a document, an exercise, a proof or the example
    of another challenge, by the id of what the student finishes."""

    solved: Mapping[str, Sequence[str]]

    def after(self, finished: str) -> list[str]:
        """The challenges that who has just finished that has seen solved, as far as it is known."""
        return list(self.solved.get(finished, ()))

    def may_solve(self, finished: str, challenge_id: str) -> bool:
        """Something new, that nobody has gone through with the checker, may solve any of them."""
        return finished not in self.solved or challenge_id in self.solved[finished]


class Material(BaseModel):
    documents: frozenset[str]  # the exercises and results with a document of "Troba l'error" ready
    quizzes: frozenset[str]  # the topics and results with a quiz ready
    proofs: Sequence[Piece]
    challenges: Sequence[Piece]
    shown: ShownSolutions


class Practice(BaseModel):
    """What there is about one result."""

    document: bool
    quiz: bool
    proofs: list[Piece]
    challenges: list[Piece]
    exercises: list[str]  # those whose statement names it, never those it solves


class Onward(BaseModel):
    """Where to go after finishing something, the best first. The page leaves out what the student has done and shows the
    first ones, each to a different activity."""

    steps: list[NextStep]
    solved: list[str]  # challenges with no point any more: their solution has been on screen
