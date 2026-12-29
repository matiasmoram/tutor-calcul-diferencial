import pytest
import sympy as sp

from core.shared.math.roots import real_roots

Y = sp.Symbol("y")


@pytest.mark.parametrize(
    "roots",
    [
        ("-3/7", "0", "2e-60", "5e-12", "3"),
        # Isolated by sympy as (7/6, 6/5): one end is another root.
        ("-1/600", "1/1000", "7/6", "353/300", "5/4"),
    ],
)
def test_the_roots_of_a_polynomial_are_found_whatever_their_size(roots: tuple[str, ...]) -> None:
    expected = sorted(sp.Rational(r) for r in roots)
    found = sorted(real_roots(sp.expand(sp.prod([Y - r for r in expected]) * (Y**2 + 1)), Y))
    assert len(found) == len(expected)
    assert all(abs(a - b) <= abs(b) / 10**700 for a, b in zip(found, expected, strict=True))
