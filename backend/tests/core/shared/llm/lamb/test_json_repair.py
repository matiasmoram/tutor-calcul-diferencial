"""What is read of JSON written without strict decoding, and what is refused so that the model is asked again."""

import json

import pytest

from core.shared.llm.infra.lamb.json_repair import loads

WHOLE = {"a": [{"b": "x"}], "c": []}


@pytest.mark.parametrize(
    "written",
    [
        '{"a": [{"b": "x"}], "c": []}',
        '{"a": [{"b": "x"}}], "c": []}',  # a bracket where none fits
        '{"a": [{"b": "x"}], "c": [],}',  # a comma before the closing bracket
        '{"a": [{"b": "x"}], "c": [] \u0e41\u0e01\u0e48}',  # characters outside any string (seen from LAMB)
        '{"a": [{"b": "x"}], "c": []}}',
        '{"a": [{"b": "x"}], "c": []} Fet.',
    ],
)
def test_what_fits_nowhere_outside_the_strings_is_dropped(written: str) -> None:
    assert loads(written) == WHOLE


@pytest.mark.parametrize(
    "written",
    [
        '{"a": "x',
        '{"a": [1, 2',
        '{"a": "x" "b": "y"}',
        '{"a" "x"}',
        "Fet. {}",
        '{"r": [{"id": "a1"}]}, {"id": "a2"}]}',  # a list closed too soon: the rest is data
        '{"r": [{"id": "a1"}]} {"r": []}',
        '{"ok": true/false}',
        '{"ok": true false}',
        '{"num": 01}',
        '{"num": 1/2}',
        '{"a": "x"}}}}} ]]]]] {"',
        '{"a": [' + '{"b": "x"}},' * 5 + '{"b": "x"}]}',  # too much to be a slip
    ],
)
def test_an_answer_that_lost_something_or_has_two_readings_is_refused(written: str) -> None:
    with pytest.raises(json.JSONDecodeError):
        loads(written)


@pytest.mark.parametrize(
    ("written", "read"),
    [
        (r"Sigui $\Phi(x)=\frac{1}{2}$ i $\nabla f$", r"Sigui $\Phi(x)=\frac{1}{2}$ i $\nabla f$"),
        (r"$\\Phi$ i $\Phi$, $\underline{u}$", r"$\Phi$ i $\Phi$, $\underline{u}$"),
        (r"$$\nabla f = \lambda\nabla\Phi$$", r"$$\nabla f = \lambda\nabla\Phi$$"),
        (r"$\{x \in \mathbb{R}\}$ i $\\{y\\}$", r"$\{x \in \mathbb{R}\}$ i $\{y\}$"),
        (r"$\\begin{pmatrix}1\\\\2\\end{pmatrix}$ i $\Phi$", r"$\begin{pmatrix}1\\2\end{pmatrix}$ i $\Phi$"),
        (r"$0\\le\\frac12$, $\\cos\\theta$ i $\Phi$", r"$0\le\frac12$, $\cos\theta$ i $\Phi$"),
        (r"Per $\Phi$:\nSigui \"a\" \u00e9s", 'Per $\\Phi$:\nSigui "a" és'),
        # Formulas between \\( and \\) or \\[ and \\], as some students write them: the delimiters doubled, the rest not.
        (r"\\(\Phi(x)\\) i \\[\lambda=1\\]", r"\(\Phi(x)\) i \[\lambda=1\]"),
        (r"\\(\\Phi\\) i \(y\)", r"\(\Phi\) i \(y\)"),
    ],
)
def test_latex_with_undoubled_backslashes_is_read_as_written(written: str, read: str) -> None:
    assert loads(f'{{"t": "{written}"}}') == {"t": read}


@pytest.mark.parametrize(
    "written",
    [
        r"$\Phi=\begin{pmatrix}1\\ 2\end{pmatrix}$",
        r"$H=\begin{pmatrix}f_{xx}&f_{xy}\\f_{yx}&f_{yy}\end{pmatrix}, \lambda$",
        r"$\begin{cases}x\\\frac{1}{2}\end{cases}, \lambda$",
        r"$\sum_{a\\b} \lambda$",
        r"$\begin{aligned}f&=x\\&=y\end{aligned}, \lambda$",
        r"$\begin{pmatrix}1\\(a+b)\end{pmatrix}, \lambda$",
        r"$\begin{aligned}x\\[2pt]y\end{aligned}, \lambda$",
        r"$\sum_{\substack{a\\(b)}} \lambda$",
        r"$\lambda=1$\ni $x=0$",
    ],
)
def test_undoubled_latex_with_two_readings_is_refused_rather_than_misread(written: str) -> None:
    """Read as JSON, a matrix would lose its row; read as LaTeX, a new line would become a command."""
    with pytest.raises(json.JSONDecodeError):
        loads(f'{{"t": "{written}"}}')


def test_valid_json_is_never_touched() -> None:
    for text in ("$\\begin{pmatrix}f\\\\g\\end{pmatrix}$", "a\\b", "línia\nnova", "}]},{", "\\\\\\"):
        assert loads(json.dumps({"t": text})) == {"t": text}
