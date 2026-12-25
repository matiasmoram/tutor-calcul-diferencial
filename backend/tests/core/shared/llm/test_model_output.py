"""What is read, repaired and refused of the text a model wrote."""

import pytest

from core.shared.llm.client import LLMError, MalformedOutputError
from core.shared.llm.infra.model_output import parse_json, plain_text, repair_latex


def test_repair_latex_undoes_json_escape_damage() -> None:
    damaged = {"m": "Fixa't en $\frac{1}{2}$ i $x \neq 0$", "l": ["\theta"], "n": 3}
    assert repair_latex(damaged) == {"m": "Fixa't en $\\frac{1}{2}$ i $x \\neq 0$", "l": ["\\theta"], "n": 3}
    assert repair_latex("línia\nnova fora de fórmules") == "línia\nnova fora de fórmules"


def test_repair_latex_in_a_display_formula_keeps_its_lines() -> None:
    assert repair_latex("$$\nabla f = 0$$ i $a \neq b$") == "$$\\nabla f = 0$$ i $a \\neq b$"
    assert repair_latex("$$\nabla f \neq 0$$") == "$$\\nabla f \\neq 0$$"
    laid_out = "$$\nf(x) = x^2\n$$\nu és una funció i $$\nu = 1\n$$"
    assert repair_latex(laid_out) == laid_out


def test_invalid_json_is_an_llm_error() -> None:
    with pytest.raises(LLMError):
        parse_json("diagnosis", "{not json")
    with pytest.raises(LLMError):
        parse_json("diagnosis", "[1, 2]")


@pytest.mark.parametrize("written", ["{not json", "[1, 2]", r'{"m": "a\u0007b"}'])
def test_what_the_model_wrote_is_kept_for_the_log(written: str) -> None:
    with pytest.raises(MalformedOutputError) as e:
        parse_json("diagnosis", written)
    assert e.value.answer == written and written not in e.value.message


def test_text_no_column_can_store_is_malformed_output() -> None:
    # A NUL inside a formula: Postgres cannot store it, so the output is malformed.
    with pytest.raises(MalformedOutputError, match=r"U\+0000"):
        parse_json("quiz_verification", r'{"r": [{"j": "Si $f\\neq$ \u00e9s $\u0000ab$"}]}')
    with pytest.raises(MalformedOutputError, match=r"U\+D800"):
        parse_json("quiz_grading", r'{"f": "\ud800"}')
    with pytest.raises(MalformedOutputError):
        plain_text("reply", "Fixa't en $\x00ab$")
    # What repair_latex turns back into LaTeX, and plain newlines, stay valid.
    assert parse_json("reply", r'{"m": "$\frac{1}{2}$\nl\u00ednia"}') == {"m": "$\\frac{1}{2}$\nlínia"}
    assert plain_text("reply", "línia\nnova") == {"text": "línia\nnova"}


def test_plain_text_keeps_tabs_and_carriage_returns() -> None:
    # No JSON escaping happened, so a tab or a CRLF is what the model wrote: asking again would only pay twice.
    assert plain_text("reply", "a\tb\r\nc") == {"text": "a\tb\r\nc"}
    for bad in ("\x00", "\x07", "\x0b", "\x0c", "\x1b", "\ud800"):
        with pytest.raises(MalformedOutputError):
            plain_text("reply", f"x{bad}y")
    # In JSON a tab is escape damage ("\\theta"), which repair_latex maps back to the LaTeX backslash.
    assert parse_json("reply", r'{"m": "$\theta$"}') == {"m": "$\\theta$"}
    with pytest.raises(MalformedOutputError):
        parse_json("reply", r'{"m": "a\u0007b"}')
