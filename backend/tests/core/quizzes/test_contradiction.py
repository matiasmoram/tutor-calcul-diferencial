import pytest

from core.quizzes.domain.entities.statement import Statement, Verdict
from core.quizzes.domain.services.contradiction import contradicted_result
from tests.core.quizzes.builders import item
from tests.fixtures.course import authored_course


@pytest.mark.parametrize(
    ("verdict", "theory", "result"),
    [
        ("fals", ["T2.14", "T2.23"], "T2.23"),  # the definition of continuity is not what it twists
        ("fals", ["T2.21", "T2.23"], None),  # two results: nothing says which one
        ("fals", ["T2.14"], None),
        ("cert", ["T2.23"], None),
    ],
)
def test_the_result_a_false_statement_twists(verdict: Verdict, theory: list[str], result: str | None) -> None:
    statement = Statement.model_validate(item("x", verdict, teoria=theory) | {"id": "a1"})
    assert contradicted_result(statement, authored_course()) == result
