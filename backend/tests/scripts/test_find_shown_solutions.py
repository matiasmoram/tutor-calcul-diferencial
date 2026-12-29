import pytest

from tests.fixtures.counterexamples import authored_challenges
from tests.scripts.loader import load_script

script = load_script("find_shown_solutions")


@pytest.mark.parametrize(
    ("text", "functions"),
    [
        (r"$f(x,y)=\frac{xy^2}{x^2+y^4}$ si $(x,y)\ne(0,0)$, $f(0,0)=0$", {"x*y**2/(x**2 + y**4)"}),
        (r"$$f(x,y)=\begin{cases}\frac{xy}{x^2+y^2}&(x,y)\ne(0,0)\\0&(x,y)=(0,0)\end{cases}$$", {"x*y/(x**2 + y**2)"}),
        (r"$F(x,y)=g(2x+3y)$, $\|v\|=1$, $a=3$", set()),  # abstract, or not of x and y
    ],
)
def test_the_functions_a_text_defines(text: str, functions: set[str]) -> None:
    assert script.functions([text]) == functions


def test_the_page_of_a_document_also_shows_the_statement_of_its_exercise() -> None:
    texts = script.texts([])
    assert "x*y**2/(x**2 + y**4)" in script.functions(texts["014139714eea"])  # t2-8e


def test_a_smooth_function_is_only_tried_with_the_challenges_for_smooth_ones() -> None:
    challenges = list(authored_challenges().specs.values())
    assert script.solved_by(("x**2 - 2*y", challenges)) == ["hessiana-enganyosa"]
