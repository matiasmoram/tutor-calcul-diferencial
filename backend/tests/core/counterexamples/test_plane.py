import pytest
import sympy as sp

from core.counterexamples.domain.services.deciders.plane import X, Y, never_zero_off_origin, nowhere_negative
from core.shared.math.sympy_checks import parse


@pytest.mark.parametrize(
    ("text", "never_zero", "never_negative"),
    [
        ("x**2+y**2", True, True),
        ("x**2+x*y+y**2", True, True),
        ("x**2+3*x*y+y**2", False, False),
        ("(x-2)**2", False, True),
        ("(x-1/3)**2+(y-5/7)**2", False, True),  # one point, no curve through it
        ("(x-1/3)**2+(y-5/7)**2+1/10**6", True, True),
        ("(x**2-2)**2+(y**2-3)**2", False, True),  # at irrational points
        ("(y-x**2)**2+x**6", True, True),
        ("(x**2+y**2-10**6)**2", False, True),
        ("x*y-1", False, False),
        ("1+x**2*y**2-x*y", True, True),
        ("(x*y-1)**2+x**2", True, True),  # comes as near 0 as wanted, and never is
        ("Abs(x)+Abs(y)+sqrt(Abs(x*y))", True, True),
        ("Abs(x)+Abs(y)-2*sqrt(Abs(x*y))", False, True),
        ("x**2-x*Abs(y)+y**2", True, True),
        ("(x**3+y)/(x**2+y**2)", False, False),
        ("sign(x)+2", None, None),
        ("sin(x)+2", None, None),
        ("x**16+y**16+x**9*y**5+x**3-y+5", None, None),  # too big
    ],
)
def test_decided_over_the_whole_plane(text: str, never_zero: bool | None, never_negative: bool | None) -> None:
    e = parse(text)
    zero, negative = never_zero_off_origin(e), nowhere_negative(e)
    assert (zero.holds, negative.holds) == (never_zero, never_negative)
    if zero.where is not None:
        x, y = zero.where
        assert (x, y) != (0, 0) and abs(sp.N(e.subs({X: x, Y: y}), 30)) < 1e-20
    if negative.where is not None:
        x, y = negative.where
        assert e.subs({X: x, Y: y}) < 0
