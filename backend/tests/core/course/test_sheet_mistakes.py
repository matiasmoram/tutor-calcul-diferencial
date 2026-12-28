import json
from pathlib import Path

from core.course.domain.services.graph_builder import TextReader
from core.course.domain.services.sheet_mistakes import SheetMistakes
from core.course.infra.graph_files import NOTIONS_FILE, load_notions
from settings import BACKEND_DIR
from tests.fixtures.course import authored_course

COURSE = authored_course()
MISTAKES = SheetMistakes(COURSE, TextReader(COURSE, load_notions(BACKEND_DIR / "graf" / NOTIONS_FILE)))


def _broken(exercise_id: str, *mistakes: str) -> list[str]:
    return [b.item for b in MISTAKES.broken_by(COURSE.exercise(exercise_id), mistakes)]


def test_a_mistake_breaks_the_only_result_its_words_name() -> None:
    [broken] = MISTAKES.broken_by(COURSE.exercise("t4-5a"), ["global_per_tfi"])
    assert broken.item == "T4.5" and broken.question.startswith("El teorema de la funció inversa dona informació local")


def test_a_mistake_that_names_nothing_breaks_nothing_known() -> None:
    assert _broken("t2-1a", "oblidar_periodicitat", "altre", "no_existeix") == []


def test_two_mistakes_about_one_result_say_it_once() -> None:
    assert _broken("t3-31", "tvm_fals", "tvm_vectorial") == ["T3.25"]


def test_every_mistake_leads_to_the_result_that_was_read() -> None:
    """`{exercise/mistake: result}`, read one by one against the sheets. A new one adds its line after reading it."""
    found = {
        f"{ex.id}/{m.id}": b.item
        for ex in COURSE.exercises.values()
        for m in ex.common_mistakes
        for b in MISTAKES.broken_by(ex, [m.id])
    }
    assert found == json.loads((Path(__file__).parent / "resultats_trencats.json").read_text(encoding="utf-8"))
