from typing import Literal

from pydantic import BaseModel, ConfigDict

# Where an edge comes from. The layers are never mixed: whoever reads the graph chooses which ones to trust.
Layer = Literal[
    "cita",  # the text names the item, by number or by its own name
    "usa",  # the text uses a notion that the item introduces
    "fitxa",  # the solution sheet says so
    "proposada",  # a model proposed it and a second one, blind, confirmed it
]
Part = Literal[
    "enunciat",  # statement of an item or of an exercise
    "demostracio",  # proof of an item
    "objectiu",  # title and objective of a step: what it asks for
    "pas",  # idea and detail of a step: how it is done; in the layer `fitxa`, the theory the sheet gives it
    "fons",  # background theory of an exercise
    "reservada",  # theory that solves the exercise
    "error",  # a common mistake
]


_WHERE: dict[Part, str] = {
    "enunciat": "l'enunciat",
    "demostracio": "la demostració",
    "objectiu": "l'objectiu del pas",
    "pas": "la solució del pas",
    "fons": "la teoria de partida",
    "reservada": "la fitxa, com a teoria que el resol",
    "error": "la fitxa, en un error habitual",
}


class Edge(BaseModel):
    """`source` needs `target`."""

    model_config = ConfigDict(frozen=True)

    source: str
    target: str
    layer: Layer
    part: Part
    evidence: str  # the words of the text, the id in the sheet or, if proposed, the reason

    @property
    def reason(self) -> str:
        """One line in Catalan that says why the edge is there, for whoever wants to check it."""
        if self.layer == "proposada":
            return f"proposta sense revisar: {self.evidence}"
        if self.part == "pas" and self.layer == "fitxa":
            return f"el pas cita {self.evidence}, segons la fitxa"
        if self.part == "fons":
            return "la fitxa el dona com a teoria de partida"
        if self.layer == "fitxa":
            return f"{_WHERE[self.part]}: {self.evidence}"
        return f"{_WHERE[self.part]} {'cita' if self.layer == 'cita' else 'fa servir'} «{self.evidence}»"
