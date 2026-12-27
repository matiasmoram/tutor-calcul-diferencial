import hashlib
from collections.abc import Collection, Iterable, Mapping
from itertools import groupby
from typing import Self

from pydantic import BaseModel, Field, model_validator

from core.proofs.domain.exceptions import (
    InvalidOrderException,
    InvalidProofContentException,
    UnknownProofException,
    UnknownQuestionException,
)
from core.proofs.domain.values.ids import LineKey, ProofId
from core.shared.domain.contract import catalan_alias
from core.shared.domain.ids import TheoryItemId


class ProofLine(BaseModel):
    id: str
    text: str = Field(min_length=1)
    # The lines it uses, each with the name of what it takes from them: the student reads the name, never the line.
    uses: dict[str, str] = Field(validation_alias=catalan_alias("cal", "uses"))
    # Two parts that fix the same letter cannot be mixed. A line outside every part can go anywhere.
    part: str | None = None


class WrongLine(BaseModel):
    """A line that does not belong: false in the context of the proof, or not justified by what it says."""

    id: str
    text: str = Field(min_length=1)
    question: str = Field(min_length=1, validation_alias=catalan_alias("pregunta", "question"))
    misconception: str | None = Field(default=None, validation_alias=catalan_alias("concepcio", "misconception"))


class Question(BaseModel):
    """About why the proof works, once it is in order."""

    text: str
    options: list[str] = Field(min_length=2, validation_alias=catalan_alias("opcions", "options"))
    right: int = Field(ge=0, validation_alias=catalan_alias("bona", "right"))  # position in `options`, from 0
    help: str = Field(min_length=1, validation_alias=catalan_alias("ajuda", "help"))

    @model_validator(mode="after")
    def _right_option_exists(self) -> Self:
        if self.right >= len(self.options):
            raise ValueError(f"no hi ha l'opció {self.right}")
        return self


class Proof(BaseModel):
    """A proof of the notes, cut into lines. `lines` is in the order of the notes, one of those accepted."""

    id: ProofId
    theory: TheoryItemId = Field(validation_alias=catalan_alias("teoria", "theory"))
    title: str = Field(validation_alias=catalan_alias("titol", "title"))
    statement: str = Field(validation_alias=catalan_alias("enunciat", "statement"))
    notice: str = Field(default="", validation_alias=catalan_alias("avis", "notice"))
    lines: list[ProofLine] = Field(min_length=2, validation_alias=catalan_alias("linies", "lines"))
    wrong: list[WrongLine] = Field(min_length=1, validation_alias=catalan_alias("falses", "wrong"))
    questions: list[Question] = Field(min_length=1, validation_alias=catalan_alias("preguntes", "questions"))

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        ids = [line.id for line in self.shown]
        if repeated := {i for i in ids if ids.count(i) > 1}:
            raise ValueError(f"línies repetides: {', '.join(sorted(repeated))}")
        return self

    @model_validator(mode="after")
    def _authored_order_holds(self) -> Self:
        """Each line uses only earlier ones, so every dependency exists and there is no cycle."""
        seen: set[str] = set()
        for line in self.lines:
            if missing := sorted(line.uses.keys() - seen):
                raise ValueError(f"«{line.id}» fa servir línies que no té abans: {', '.join(missing)}")
            seen.add(line.id)
        runs = [part for part, _ in groupby(line.part for line in self.lines if line.part)]
        if len(runs) != len(set(runs)):
            raise ValueError("les parts estan barrejades")
        return self

    @property
    def shown(self) -> list[ProofLine | WrongLine]:
        return [*self.lines, *self.wrong]

    @property
    def shuffled(self) -> Mapping[LineKey, ProofLine | WrongLine]:
        """Every line under the key the student's page gets, in the order of the keys. A key is a digest, so neither it
        nor the order tells a wrong line from a right one or which goes first; and it stays the same between requests."""
        by_key = {self._key(line): line for line in self.shown}
        return dict(sorted(by_key.items()))

    def _key(self, line: ProofLine | WrongLine) -> LineKey:
        # The text too: after an edit, a page with the old text is told to load again.
        return LineKey(hashlib.sha256(f"{self.id}\n{line.id}\n{line.text}".encode()).hexdigest()[:12])

    def lines_of(self, keys: Iterable[LineKey]) -> list[ProofLine | WrongLine]:
        """The lines of an order the student sends."""
        shown = self.shuffled
        keys = list(keys)
        if len(set(keys)) != len(keys) or not shown.keys() >= set(keys):
            raise InvalidOrderException()
        return [shown[k] for k in keys]

    def question(self, number: int) -> Question:
        if not 0 <= number < len(self.questions):
            raise UnknownQuestionException(self.id, number)
        return self.questions[number]


class ProofCatalog(BaseModel):
    proofs: Mapping[ProofId, Proof]

    def check_references(self, theory: Collection[str], misconceptions: Collection[str]) -> None:
        """Every item of the notes and every misconception the proofs name exists."""
        if missing := sorted({p.theory for p in self.proofs.values()} - set(theory)):
            raise InvalidProofContentException(f"Ítems dels apunts desconeguts: {', '.join(missing)}")
        named = {w.misconception for p in self.proofs.values() for w in p.wrong if w.misconception}
        if unknown := sorted(named - set(misconceptions)):
            raise InvalidProofContentException(f"Concepcions desconegudes: {', '.join(unknown)}")

    def proof(self, proof_id: ProofId) -> Proof:
        try:
            return self.proofs[proof_id]
        except KeyError:
            raise UnknownProofException(proof_id) from None
