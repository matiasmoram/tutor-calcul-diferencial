"""The authored data of the connections: what each mistake breaks (`connexions/trencats.yaml`), and which challenges are
already solved in what a student reads (`contraexemples/ja_resolts.json`, written by `scripts/find_shown_solutions.py`)."""

import json
from pathlib import Path

import yaml

from core.connections.domain.entities.broken_results import BrokenResults
from core.connections.domain.entities.material import ShownSolutions

BROKEN_FILE = Path("connexions") / "trencats.yaml"
SHOWN_FILE = Path("contraexemples") / "ja_resolts.json"


def load_broken_results(path: Path) -> BrokenResults:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return BrokenResults.model_validate(
        {
            "sheets": data["fitxes"],
            "statements": {
                quiz: {s: dict(zip(("item", "twist"), said, strict=False)) for s, said in statements.items()}
                for quiz, statements in data["afirmacions"].items()
            },
        }
    )


def load_shown_solutions(path: Path) -> ShownSolutions:
    return ShownSolutions(solved=json.loads(path.read_text(encoding="utf-8")))
