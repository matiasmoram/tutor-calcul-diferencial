"""Marks an order. It reads the lines from the top, as a reader of the proof would, and stops at the first one that does
not follow. Any order in which every line comes after the ones it uses is right."""

from collections.abc import Sequence

from core.proofs.domain.entities.proof import Proof, ProofLine, WrongLine
from core.proofs.domain.values.mark import Mark

MIXED_PARTS = "Aquí comences una altra part i l'anterior encara no està acabada. Què hi falta?"


def mark(proof: Proof, order: Sequence[ProofLine | WrongLine]) -> Mark:
    pending = {line.id for line in proof.lines}
    open_part: str | None = None
    for position, line in enumerate(order):
        if isinstance(line, WrongLine):
            return Mark(outcome="falsa", position=position, feedback=line.question)
        if missing := next((what for used, what in line.uses.items() if used in pending), None):
            return Mark(outcome="salt", position=position, feedback=_gap(missing))
        if line.part and open_part and line.part != open_part:
            return Mark(outcome="parts", position=position, feedback=MIXED_PARTS)
        pending.discard(line.id)
        if line.part:
            unfinished = any(other.part == line.part and other.id in pending for other in proof.lines)
            open_part = line.part if unfinished else None
    return Mark(outcome="incompleta" if pending else "completa")


def _gap(missing: str) -> str:
    # «Això» stands for the name, which can be of any gender and number, or a clause («que…»).
    return f"Aquesta línia fa servir això, que encara no tens: {missing}. D'on surt?"
