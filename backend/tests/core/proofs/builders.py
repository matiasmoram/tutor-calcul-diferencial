from collections.abc import Mapping, Sequence
from typing import Any

from core.proofs.domain.entities.proof import Proof


def raw_line(line_id: str, uses: Sequence[str] = (), part: str | None = None) -> dict[str, Any]:
    raw: dict[str, Any] = {"id": line_id, "text": f"Línia {line_id}.", "cal": {u: f"el de {u}" for u in uses}}
    return raw | ({"part": part} if part else {})


def raw_proof(lines: Sequence[Mapping[str, Any]], **changes: Any) -> dict[str, Any]:
    """A proof as its YAML has it, with one wrong line, `no`, and one question whose right option is the first."""
    return {
        "id": "prova",
        "teoria": "T6.13",
        "titol": "Una prova",
        "enunciat": "Un enunciat.",
        "linies": list(lines),
        "falses": [{"id": "no", "text": "Línia falsa.", "pregunta": "Segur?"}],
        "preguntes": [{"text": "Per què?", "opcions": ["Sí.", "No."], "bona": 0, "ajuda": "Torna-hi."}],
    } | changes


def proof_of(*lines: Mapping[str, Any]) -> Proof:
    return Proof.model_validate(raw_proof(lines))
