from collections.abc import Iterable
from pathlib import Path

from core.mistakes.domain.entities.mistake_exercise import MistakeExercise
from core.mistakes.domain.entities.parted_mistake_exercise import MISTAKE_DOCUMENT_ADAPTER, MistakeDocument
from core.mistakes.domain.ports import PregeneratedMistakeStore


class JsonFileMistakeSource(PregeneratedMistakeStore):
    """Documents as JSON files, ``<directory>/<source id>/<difficulty>/<id>.json`` (``backend/generats/errades``),
    both layouts in the same tree. Written by the offline scripts and committed; the database is seeded from them."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def load_all(self) -> list[MistakeDocument]:
        return self._read(self._directory.glob("*/*/*.json"))

    def of_source(self, source_id: str) -> list[MistakeDocument]:
        return self._read((self._directory / source_id).glob("*/*.json"))

    def load(self) -> list[MistakeExercise]:
        """The "sencer" documents only."""
        return [d for d in self.load_all() if isinstance(d, MistakeExercise)]

    def save(self, document: MistakeDocument) -> Path:
        path = self._path(document)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(document.model_dump_json(indent=2), encoding="utf-8")
        return path

    def delete(self, document: MistakeDocument) -> None:
        self._path(document).unlink()

    def _path(self, document: MistakeDocument) -> Path:
        return self._directory / document.source_id / document.difficulty / f"{document.id}.json"

    @staticmethod
    def _read(paths: Iterable[Path]) -> list[MistakeDocument]:
        return [MISTAKE_DOCUMENT_ADAPTER.validate_json(p.read_text(encoding="utf-8")) for p in sorted(paths)]
