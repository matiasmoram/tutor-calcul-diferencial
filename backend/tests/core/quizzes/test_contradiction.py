import json
from pathlib import Path

import pytest

from core.quizzes.domain.entities.statement import Statement, Verdict
from core.quizzes.domain.services.contradiction import contradicted_result
from core.quizzes.infra.json_quiz_files import JsonQuizFiles
from settings import BACKEND_DIR
from tests.core.quizzes.builders import item
from tests.fixtures.course import authored_course


@pytest.mark.parametrize(
    ("verdict", "trap", "theory", "result"),
    [
        ("fals", "reciproc", ["T2.14", "T2.23"], "T2.23"),  # the definition of continuity is not what it twists
        ("fals", "reciproc", ["T2.21", "T2.23"], None),  # two results: nothing says which one
        ("fals", "reciproc", ["T2.14"], None),
        ("fals", "quantificadors", ["T1.20", "T1.21"], None),  # the quantifiers are those of a Cauchy sequence
        ("fals", "quantificadors", ["T4.13"], "T4.13"),
        ("cert", "cert_resultat", ["T2.23"], None),
    ],
)
def test_the_result_a_false_statement_twists(
    verdict: Verdict, trap: str, theory: list[str], result: str | None
) -> None:
    statement = Statement.model_validate(item("x", verdict, teoria=theory, trampa=trap) | {"id": "a1"})
    assert contradicted_result(statement, authored_course()) == result


def test_every_stored_statement_leads_to_the_result_that_was_read() -> None:
    """`{quiz/statement: result}`, read one by one against the statements. A new quiz adds its lines after reading them."""
    course = authored_course()
    found = {
        f"{quiz.id}/{s.id}": item
        for quiz in JsonQuizFiles(BACKEND_DIR / "generats" / "afirmacions").load_all()
        for s in quiz.statements
        if (item := contradicted_result(s, course)) is not None
    }
    assert found == json.loads((Path(__file__).parent / "resultats_contradits.json").read_text(encoding="utf-8"))
