import pytest

from core.connections.domain.entities.broken_results import BrokenResults
from core.connections.domain.exceptions import InvalidBrokenResultsException
from core.connections.domain.services.text_hash import text_hash
from core.connections.infra.authored_files import BROKEN_FILE, load_broken_results
from core.quizzes.infra.json_quiz_files import JsonQuizFiles
from settings import BACKEND_DIR
from tests.fixtures.course import authored_course

COURSE = authored_course()
BROKEN = load_broken_results(BACKEND_DIR / BROKEN_FILE)


def test_a_mistake_breaks_the_result_somebody_read_it_does() -> None:
    [broken] = BROKEN.by(COURSE.exercise("t4-5a"), ["global_per_tfi"])
    assert broken.item == "T4.5" and broken.question.startswith("El teorema de la funció inversa dona informació local")
    assert [b.item for b in BROKEN.by(COURSE.exercise("t3-31"), ["tvm_fals", "tvm_vectorial"])] == ["T3.25"]


@pytest.mark.parametrize(
    ("exercise", "mistake"),
    [
        ("t3-2", "deriva_tot"),  # the chain rule is only the long way
        ("t3-25b", "refa_cadena"),
        ("t4-14b", "oblida_f0"),
        ("t5-12a", "derivada_malament"),  # and here, the way to check it
        ("t2-1a", "altre"),
    ],
)
def test_a_result_that_is_only_named_is_not_broken(exercise: str, mistake: str) -> None:
    assert BROKEN.by(COURSE.exercise(exercise), [mistake]) == []


def test_what_is_written_exists() -> None:
    BROKEN.check(COURSE)
    quizzes = {q.id: q for q in JsonQuizFiles(BACKEND_DIR / "generats" / "afirmacions").load_all()}
    for quiz, statements in BROKEN.statements.items():
        assert all(quizzes[quiz].statement(s).verdict == "fals" for s in statements), quiz
    for wrong in ({"t2-1a": {"cap": "T2.3"}}, {"t9-9": {}, "t2-1a": {"oblidar_periodicitat": "T9.9"}}):
        with pytest.raises(InvalidBrokenResultsException):
            BrokenResults.model_validate({"sheets": wrong}).check(COURSE)


def test_every_text_is_the_one_that_was_read() -> None:
    quizzes = {q.id: q for q in JsonQuizFiles(BACKEND_DIR / "generats" / "afirmacions").load_all()}
    now = {}
    for exercise, mistakes in BROKEN.sheets.items():
        for m in mistakes:
            mistake = COURSE.exercise(exercise).mistake(m)
            now[f"{exercise}/{m}"] = text_hash(mistake.description, mistake.question)
    for quiz, statements in BROKEN.statements.items():
        for s in statements:
            statement = quizzes[quiz].statement(s)
            now[f"{quiz}/{s}"] = text_hash(statement.verdict, statement.statement)
    changed = [f'{k}: "{v}"' for k, v in now.items() if BROKEN.read.get(k) != v]
    assert not changed, f"Read them again and, if they still hold, write in {BROKEN_FILE}: {changed}"
    assert BROKEN.read.keys() == now.keys()
