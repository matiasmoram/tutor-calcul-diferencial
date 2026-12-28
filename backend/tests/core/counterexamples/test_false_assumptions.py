"""One group of cases per assumption that made the checker answer wrongly, each with neighbours of the case that showed
it. The true answers were worked out by hand."""

import pytest
import sympy as sp

from core.counterexamples.domain.services.deciders import check_property
from core.counterexamples.domain.services.deciders.context import T
from core.counterexamples.domain.services.deciders.cross_check import numerically_elsewhere
from core.counterexamples.domain.services.deciders.one_variable import SMALL, limit, sign_near_zero
from core.counterexamples.domain.values.properties import PropertyKind
from core.counterexamples.domain.values.submission import Certificate, Path, PropertyCheck

SECTOR = "(y-2*x)*(y-3*x)"  # negative for the slopes 2 < m < 3
NARROW = "(y-2*x)*(y-21*x/10)"
STEEP = "(y-4*x)*(y-5*x)"
CUBIC = "(y**3-3*x**2*y+x**3)"  # three real slopes, with complex numbers in their radicals
OTHER_CUBIC = "(y**3-4*x**2*y+x**3)"
QUINTIC = "(y**5-5*x**4*y+x**5)"
SCHWARZ = "x*y*(x**2-y**2)/(x**2+y**2)"

type Case = tuple[PropertyKind, str, str, dict[str, object]]
type Refuted = tuple[PropertyKind, str, str, dict[str, object], str]  # and why: a part of what the student is told

# Before the reason, when the property is not shown to be false: the checker says that it cannot decide.
UNDECIDED = "?"


def paths(*pairs: tuple[str, str]) -> dict[str, object]:
    return {"camins": [{"x": x, "y": y} for x, y in pairs]}


def bound(g: str) -> dict[str, object]:
    return {"fita": g}


def verdict(kind: PropertyKind, function: str, value: str = "0", *also: Path, **certificate: object) -> tuple[str, str]:
    cert = Certificate.model_validate(certificate)
    found = check_property(
        PropertyCheck(
            kind=kind, function=function, origin_value=value, certificate=cert, context_paths=[*cert.paths, *also]
        )
    )
    return found.status, found.detail


def status(kind: PropertyKind, function: str, value: str = "0", *also: Path, **certificate: object) -> str:
    return verdict(kind, function, value, *also, **certificate)[0]


# sign(0) = 0 is not the limit of sign(x): the derivative of |x| sign(x), which is x, came out 0 at the origin.
CORNERS_TRUE: list[Case] = [
    ("gradient_no_nul", "Abs(x)*sign(x)", "0", {}),
    ("gradient_no_nul", "cbrt(x)**2*cbrt(x)", "0", {}),
    ("gradient_no_nul", "sign(y)*Abs(y)+x**2", "0", {}),
    ("hessiana_f_positiva", "cbrt(x)**6+y", "0", {}),
    ("hessiana_f_positiva", "Abs(x)*sign(x)*sin(x)", "0", {}),
    ("hessiana_lagrange_indefinida", "cbrt(x)**3*y", "0", {}),
    ("hessiana_lagrange_nulla", "cbrt(y)**3-x**2", "0", {}),
    ("hessiana_lagrange_nulla", "Abs(x)**3+y-x**2", "0", {}),
    ("gradient_nul", "exp(Abs(x)**3)", "1", {}),
    ("classe_c2", "Abs(x)**3*y+cbrt(x)**3", "0", {}),
]
CORNERS_FALSE: list[Refuted] = [
    ("gradient_nul", "cbrt(x)**3", "0", {}, r"\nabla f(0,0) = (1, 0)"),
    ("gradient_nul", "cbrt(x-2*y)**3", "0", {}, r"\nabla f(0,0) = (1, -2)"),
    ("gradient_nul", "x*sign(x)**2", "0", {}, r"\nabla f(0,0) = (1, 0)"),
    ("gradient_nul", "sign(y)*Abs(y)+x**2", "0", {}, r"\nabla f(0,0) = (0, 1)"),
    ("lagrange_critic", "y+cbrt(x)**3", "0", {}, r"\nabla f(0,0) = (1, 1)"),
    ("lagrange_critic", "cbrt(x)**3*exp(y)", "0", {}, r"\nabla f(0,0) = (1, 0)"),
    ("hessiana_semidefinida", "-cbrt(y)**6", "0", {}, "$f_{yy}(0,0) = -2 < 0"),
    ("hessiana_semidefinida", "cbrt(x*y)**3", "0", {}, r"$\det Hf(0,0) = -1 < 0"),
    ("hessiana_lagrange_nulla", "x**2*sign(x)**2+y**2", "0", {}, "q_{HF(0,0)}(1,0) = 2"),
]

# An infinite limit has a sign, and +oo stood for both: a sum was positive near 0 when its largest term far from 0 was.
INFINITE_TRUE: list[Case] = [
    ("maxim_condicionat", "10**6*Abs(x)**(5/3)-Abs(x)**(3/2)/10**6", "0", {}),
    ("maxim_condicionat", "10**5*Abs(y)-Abs(x)**(7/4)/10**3", "0", {}),
    ("minim_condicionat", "Abs(x)**(3/2)/10**4-10**4*Abs(x)**(5/3)", "0", {}),
]
_COMPLEX = "sqrt(10**6*t**(13/6)-t**2/100)"
INFINITE_FALSE: list[Refuted] = [
    ("minim_condicionat", "10**4*Abs(x)**(5/3)-Abs(x)**(3/2)/10**4", "0", {}, "$f(t,t^2)<f(0,0)$ per a $t<0$"),
    ("minim_condicionat", "10**5*Abs(y)-Abs(x)**(7/4)/10**3", "0", {}, "$f(t,t^2)<f(0,0)$ per a $t<0$"),
    ("no_extrem_lliure", "x**2+y**2", "0", paths(("t", "0"), ("t/100", _COMPLEX)), UNDECIDED + "no és un nombre real"),
    (
        "no_extrem_lliure",
        "x**2+y**2",
        "0",
        paths(("t", "0"), ("t/100", "sqrt(10**6*t**(5/2)-t**2/1000)")),
        UNDECIDED + "no és un nombre real",
    ),
    (
        "discontinua",
        "10*Abs(x)**(13/6)/(x**2+y**2)",
        "0",
        paths(("t/10", _COMPLEX)),
        UNDECIDED + "no és un nombre real",
    ),
]

# The slopes that sympy.solve writes with complex radicals are real.
SLOPES_TRUE: list[Case] = [
    ("rectes_mateix_limit", f"x**9/({CUBIC}**2+x**8+y**8)", "0", {}),
    ("rectes_limit_f0", f"x**9/({OTHER_CUBIC}**2+x**8+y**8)", "0", {}),
]
SLOPES_FALSE: list[Refuted] = [
    ("rectes_mateix_limit", f"x**8/({CUBIC}**2+x**8+y**8)", "0", {}, r"per $y=\operatorname{CRootOf}"),
    ("rectes_mateix_limit", f"x**8/({OTHER_CUBIC}**2+x**8+y**8)", "0", {}, r"per $y=\operatorname{CRootOf}"),
    ("rectes_mateix_limit", "x**8/((x**3-3*y**2*x+y**3)**2+x**8+y**8)", "0", {}, r"per $y=\operatorname{CRootOf}"),
    (
        "rectes_mateix_limit",
        "x**10/((y**4-4*x**2*y**2+x**3*y+x**4)**2+x**10+y**10)",
        "0",
        {},
        r"per $y=\operatorname{CRootOf}",
    ),
    ("rectes_mateix_limit", f"sign{CUBIC}**2", "0", {}, UNDECIDED + r"la recta $y=\operatorname{CRootOf}"),
    ("rectes_mateix_limit", f"sign{QUINTIC}**2", "0", {}, UNDECIDED + r"la recta $y=\operatorname{CRootOf}"),
    ("rectes_mateix_limit", f"exp(-{CUBIC}**2/(x**2+y**2)**4)", "0", {}, r"per $y=\operatorname{CRootOf}"),
    (
        "direccionals_existeixen",
        f"x**8/({OTHER_CUBIC}**2+x**8+y**8)",
        "0",
        {},
        r"en la direcció $(1,\operatorname{CRootOf} {\left(x^{3} - 4 x + 1, 0\right)}",
    ),
    (
        "direccionals_lineals",
        f"x**9/({CUBIC}**2+x**8+y**8)",
        "0",
        {},
        r"per a $v=(1,\operatorname{CRootOf} {\left(x^{3} - 3 x + 1, 0\right)})$",
    ),
]

# x = 3/7 is not near 0: what happens there says nothing about an iterated limit.
NEAR_0_TRUE: list[Case] = [
    ("iterats_iguals", "sign(y)*Max(0,x**2-1/100)", "0", {}),
    ("iterats_iguals", "sign(x)*Max(0,Abs(y)-1/7)+x**2", "0", {}),
    ("iterats_diferents", "x**2/(x**2+y**2)+sign(y)*Max(0,Abs(x)-1/5)", "0", {}),
    ("algun_iterat_no_existeix", "sign(y)*sign(Abs(x)-1/5)", "0", {}),
    ("iterats_iguals", "x*y*sign(x+y)", "0", {}),
    ("iterats_iguals", "x*y*sign(x*y)", "0", {}),
    ("iterats_iguals", "cbrt(x*y)/(1+x**2)", "0", {}),
]
NEAR_0_FALSE: list[Refuted] = [
    ("algun_iterat_no_existeix", "sign(y)*Max(0,x**2-1/100)", "0", {}, "Els dos límits iterats existeixen"),
    ("algun_iterat_no_existeix", "sign(x)*Max(0,y-1/7)", "0", {}, "Els dos límits iterats existeixen"),
    (
        "algun_iterat_no_existeix",
        "sign(y)*(Abs(x-1/4)+x-1/4)",
        "0",
        {},
        UNDECIDED + "no ha pogut calcular els límits iterats",
    ),
    (
        "algun_iterat_no_existeix",
        "sign(y)*(Abs(x-1/10**5)+x-1/10**5)",
        "0",
        {},
        UNDECIDED + "no ha pogut calcular els límits iterats",
    ),
    ("iterats_iguals", "sign(y)*sign(Abs(x)-1/5)", "0", {}, "Algun dels límits iterats no existeix"),
]

# df/dx on the axis x = 0 has to exist at every y near 0, not at a generic one.
AXIS_TRUE: list[Case] = [
    ("creuades_diferents", SCHWARZ, "0", {}),
    ("creuades_diferents", f"{SCHWARZ}+x**3*y**3*floor(1+x**2)", "0", {}),
    ("creuades_diferents", "x*y*sign(x**2-y**2)", "0", {}),
    ("creuades_diferents", "x*y*(x**2-y**2)/sqrt(x**2+y**2)**2", "0", {}),
]
AXIS_FALSE: list[Refuted] = [
    (
        "creuades_diferents",
        f"{SCHWARZ}+x*y**5*floor(1/(x**2+y**2)+x)",
        "0",
        {},
        UNDECIDED + "no pot decidir on fa salts",
    ),
    (
        "creuades_diferents",
        f"{SCHWARZ}+x*y**5*sign(sin(1/(x**2+y**2))+x)",
        "0",
        {},
        UNDECIDED + "no pot decidir on fa salts",
    ),
    (
        "creuades_diferents",
        f"{SCHWARZ}+y**5*Abs(x+sin(1/(x**2+y**2)))",
        "0",
        {},
        UNDECIDED + "no pot decidir on fa salts",
    ),
    (
        "creuades_diferents",
        f"{SCHWARZ}+y**5*cbrt(x+sin(1/(x**2+y**2)))",
        "0",
        {},
        UNDECIDED + "no pot decidir on fa salts",
    ),
    (
        "creuades_diferents",
        f"{SCHWARZ}+y**5*sqrt(x**2+sin(1/(x**2+y**2))**2)",
        "0",
        {},
        UNDECIDED + "no pot decidir on fa salts",
    ),
    (
        "creuades_diferents",
        f"{SCHWARZ}+y**5*acos(cos(x)*cos(1/(x**2+y**2)))",
        "0",
        {},
        UNDECIDED + "no pot decidir on fa salts",
    ),
]

# 0 to a positive power is 0.
ZERO_BASE_TRUE: list[Case] = [
    ("limit_no_existeix", "Abs(x)**Abs(y)", "0", paths(("t", "0"), ("0", "t"))),
    ("limit_no_existeix", "(x**2)**(y**2)", "0", paths(("t", "0"), ("0", "t"))),
    ("limit_no_existeix", "Abs(y)**(x**2)", "0", paths(("t", "0"), ("0", "t"))),
]

# An answer for a generic slope that cannot be compared is no answer: a whole sector of lines was missed.
SECTOR_FALSE: list[Refuted] = [
    (
        "rectes_mateix_limit",
        f"(Abs({SECTOR})-{SECTOR})/(x**2+y**2)",
        "0",
        {},
        r"per $y=\frac{5}{2}\,x$ és $\frac{2}{29}$",
    ),
    (
        "rectes_limit_f0",
        f"(Abs({NARROW})-{NARROW})/(x**2+y**2)",
        "0",
        {},
        r"per $y=\frac{41}{20}\,x$ és $\frac{2}{2081}$",
    ),
    (
        "rectes_mateix_limit",
        f"(Abs({STEEP})-{STEEP})/(x**2+y**2)",
        "0",
        {},
        r"per $y=\frac{9}{2}\,x$ és $\frac{2}{85}$",
    ),
    (
        "rectes_mateix_limit",
        f"({SECTOR})**2/(x**2+y**2)**2/(1+exp({SECTOR}/(x**2+y**2)**2))",
        "0",
        {},
        r"per $y=\frac{5}{2}\,x$ és $\frac{1}{841}$",
    ),
    ("direccionals_lineals", f"x*(Abs({SECTOR})-{SECTOR})/(x**2+y**2)", "0", {}, r"per a $v=(1,\frac{5}{2})$"),
    ("direccionals_lineals", f"x*(Abs({NARROW})-{NARROW})/(x**2+y**2)+x+y", "0", {}, r"per a $v=(1,\frac{41}{20})$"),
    # The same sector against a bound that hardly decreases.
    (
        "continua",
        f"(Abs({SECTOR})-{SECTOR})/(x**2+y**2)",
        "0",
        bound("r**(1/20)"),
        r"Pel camí $(t, \frac{5 t}{2})$ tendeix a $\frac{2}{29} \ne 0",
    ),
    (
        "continua",
        f"(Abs({NARROW})-{NARROW})/(x**2+y**2)",
        "0",
        bound("r**(1/20)"),
        r"Pel camí $(t, \frac{41 t}{20})$ tendeix a $\frac{2}{2081} \ne 0",
    ),
    (
        "continua",
        "Max(0,(y-10*x)*(11*x-y))/(x**2+y**2)",
        "0",
        bound("r**(1/50)"),
        r"Pel camí $(t, \frac{21 t}{2})$ tendeix a $\frac{1}{445} \ne 0",
    ),
    (
        "continua",
        "Min(1,Max(0,(y-10*x)*(11*x-y))/(x**2+y**2))/1000",
        "0",
        bound("r**(1/50)"),
        r"Pel camí $(t, \frac{21 t}{2})$ tendeix a $\frac{1}{445000} \ne 0",
    ),
    (
        "rectes_mateix_limit",
        "Max(0,y-10*x)*Max(0,11*x-y)/(x**2+y**2)",
        "0",
        {},
        r"$y=\frac{21}{2}\,x$ el límit no existeix",
    ),
    (
        "diferenciable",
        f"x*(Abs({STEEP})-{STEEP})/(x**2+y**2)",
        "0",
        bound("5*r**(1/100)"),
        r"Pel camí $(t, \frac{9 t}{2})$ tendeix a $\frac{4 \sqrt{85}}{7225} \ne 0",
    ),
]

# The same sectors with sums that are not polynomials: their first Taylor term has the slopes.
_SINES = "(sin(y)-2*x)*(sin(y)-3*x)"
_NEAR_SINES = "(y-2*sin(x))*(y-21*sin(x)/10)"
_EXPONENTIALS = "(exp(y)-1-7*x)*(exp(y)-1-71*x/10)"
_ARCS = "(atan(y)-5*x+x**2)*(tanh(y)-51*x/10)"
TAYLOR_FALSE: list[Refuted] = [
    (
        "continua",
        f"Max(0,-{_SINES})/(x**2+y**2)",
        "0",
        bound("2*r**(1/10)"),
        r"Pel camí $(t, \frac{5 t}{2})$ tendeix a $\frac{1}{29} \ne 0",
    ),
    (
        "continua",
        f"(Abs({_NEAR_SINES})-{_NEAR_SINES})/(x**2+y**2)",
        "0",
        bound("4*r**(1/50)"),
        r"Pel camí $(t, \frac{41 t}{20})$ tendeix a $\frac{2}{2081} \ne 0",
    ),
    (
        "continua",
        f"(sqrt(({_EXPONENTIALS})**2+x**6)-{_EXPONENTIALS})/(x**2+y**2)",
        "0",
        bound("4*r**(1/50)"),
        r"Pel camí $(t, \frac{141 t}{20})$ tendeix a $\frac{2}{20281} \ne 0",
    ),
    (
        "diferenciable",
        f"x*Max(0,-{_ARCS})/(x**2+y**2)",
        "0",
        bound("4*r**(1/50)"),
        r"Pel camí $(t, \frac{101 t}{20})$ tendeix a",
    ),
    (
        "rectes_mateix_limit",
        f"Max(0,-{_NEAR_SINES})/(x**2+y**2)",
        "0",
        {},
        r"per $y=\frac{41}{20}\,x$ és $\frac{1}{2081}$",
    ),
    (
        "direccionals_existeixen",
        f"Max(0,-{_NEAR_SINES})/(x**2+y**2)",
        "0",
        {},
        r"en la direcció $(1,\frac{41}{20})$ no existeix",
    ),
]

# A small number is not 0, and a number that decreases need not go to 0.
SMALL_FALSE: list[Refuted] = [
    (
        "continua",
        "(x-2*y)**2*(1+20*Abs(x)+20*Abs(y))/(10**5*(x**2+y**2))",
        "0",
        bound("r**(1/10)"),
        r"Pel camí $(t, 0)$ tendeix a $\frac{1}{100000} \ne 0",
    ),
    (
        "continua",
        "(x-2*y)**2*(1+Abs(x))/(10**6*(x**2+y**2))",
        "0",
        bound("r**(1/100)"),
        r"Pel camí $(t, - \frac{t}{2})$ tendeix a $\frac{1}{312500} \ne 0",
    ),
    (
        "continua",
        "exp(-(y-x-x**2)**2/(x**2+y**2)**20)/10**5",
        "0",
        bound("r**(1/100)"),
        r"Pel camí $(t, t^{2} + t)$ tendeix a $\frac{1}{100000} \ne 0",
    ),
]

# No number is below every constant that a formula may have: these are 2^-200, e^-100, 2^-120 and e^(-10^6) on a line.
TINY_FALSE: list[Refuted] = [
    ("continua", "(x*y/(x**2+y**2))**200", "0", bound("r"), "Pel camí $(2 t, t)$ tendeix a"),
    (
        "continua",
        "exp(-100*(x**2+2*y**2)/(x**2+y**2))",
        "0",
        bound("r"),
        r"Pel camí $(2 t, t)$ tendeix a $e^{-120} \ne 0",
    ),
    ("continua", "(x**2*y/(x**4+y**2))**120", "0", bound("r"), "Pel camí $(t, t^{2})$ tendeix a"),
    (
        "continua",
        "x+exp(-10**6*(x**2+2*y**2)/(x**2+y**2))",
        "0",
        bound("2*r"),
        r"Pel camí $(2 t, t)$ tendeix a $e^{-1200000} \ne 0",
    ),
    ("diferenciable", "x*(x*y/(x**2+y**2))**200", "0", bound("r"), "per a $v=(1,1)$"),
]

# Cusps, between the rays and the parabolas. The exponential keeps the search on lines from finding them.
CUSPS_FALSE: list[Refuted] = [
    (
        "continua",
        "exp(x)*x**2*y**3/(x**4+y**6)",
        "0",
        bound("3*r**(1/30)"),
        r"Pel camí $(t^{3}, t^{2})$ tendeix a $\frac{1}{2} \ne 0",
    ),
    (
        "continua",
        "exp(y)*x**4*y**3/(x**8+y**6)",
        "0",
        bound("2*r**(1/20)"),
        r"Pel camí $(t^{3}, t^{4})$ tendeix a $\frac{1}{2} \ne 0",
    ),
    (
        "continua",
        "cos(y)*Abs(x*y)*x*Abs(y)**(1/3)/(x**4+Abs(y)**(8/3))",
        "0",
        bound("3*r**(1/30)"),
        r"Pel camí $(t^{2}, t^{3})$ tendeix a $\frac{1}{2} \ne 0",
    ),
]

# More parts than are searched for a ridge.
_LINES = "*".join(f"(x+{k}*y)" for k in range(2, 15))
MANY_PARTS_FALSE: list[Refuted] = [
    ("continua", f"exp(-(y-x-x**2)**2/(x**2+y**2)**20)*cos({_LINES})", "0", bound("r"), UNDECIDED + "més de 12 parts"),
]

# Second derivatives of even functions of the distance, and what looks like them and is not.
C2_TRUE: list[Case] = [
    ("classe_c2", "cos(sqrt(x**2+y**2))", "1", {}),
    ("classe_c2", "sin(x**2+y**2)/(x**2+y**2)", "1", {}),
    ("classe_c2", "sin(sqrt(x**2+y**2))/sqrt(x**2+y**2)", "1", {}),
    ("classe_c2", "(x**2+y**2)**(5/2)", "0", {}),
    ("classe_c2", "(x**2+y**2)**(3/2)", "0", {}),
    ("classe_c2", "sin(x**2+y**2)**2*y/(x**2+y**2)**2", "0", {}),
    ("classe_c2", "cosh(sqrt(x**2+y**2))*exp(x)", "1", {}),
    ("classe_c2", "(x**4)**(3/4)*cos(y)", "0", {}),
    ("hessiana_semidefinida", "-cos(sqrt(x**2+y**2))", "-1", {}),
]
C2_FALSE: list[Refuted] = [
    ("classe_c2", "sin(sqrt(x**2+y**2))", "0", {}, UNDECIDED + "No es pot garantir que $f$ sigui"),
    ("classe_c2", "cos(sqrt(Abs(x)))", "1", {}, UNDECIDED + "No es pot garantir que $f$ sigui"),
    ("classe_c2", "sin(x**2+y**2)/(x**2+y**2)", "0", {}, "tendeix a $1$, però $f(0,0) = 0$"),
    ("classe_c2", "(x**2+y**2)**(1/2)*x", "0", {}, UNDECIDED + "No es pot garantir que $f$ sigui"),
    ("classe_c2", "Abs(x)*(x**2+y**2)", "0", {}, UNDECIDED + "No es pot garantir que $f$ sigui"),
    ("classe_c2", "sin(sqrt(x**2+y**2))**2/sqrt(x**2+y**2)", "0", {}, UNDECIDED + "No es pot garantir que $f$ sigui"),
    ("classe_c2", "(x**4+y**2)**(3/4)", "0", {}, UNDECIDED + "No es pot garantir que $f$ sigui"),
    ("classe_c2", "cos((x**2+y**2)**(1/4))", "1", {}, UNDECIDED + "No es pot garantir que $f$ sigui"),
    ("hessiana_semidefinida", "cos(sqrt(x**2+y**2))", "1", {}, "$f_{xx}(0,0) = -1 < 0"),
]

# A logarithm of a number with thousands of digits, at each of the scales where a slow limit is confirmed: 25 s.
# The sign of an oscillating factor that never reaches 0 needs no limit.
OSCILLATING_TRUE: list[Case] = [
    ("minim_condicionat", "(x**2+y**2)*(2+sin(1/(x**2+y**2)))", "0", {}),
    ("minim_condicionat", "x**2*(2+cos(1/(x**2+y**2)))", "0", {}),
    ("minim_condicionat", "x**4*(3+sin(1/(x**2+y**2)))", "0", {}),
    ("continua", "1/(1+Abs(log(x**2+y**2)))", "0", bound("-1/log(r)")),
    ("no_extrem_condicionat", "x**3*(3+sin(1/(x**2+y**2)))", "0", {}),
]
OSCILLATING_FALSE: list[Refuted] = [
    ("minim_condicionat", "(x**2+y**2)*(1+sin(1/(x**2+y**2)))", "0", {}, UNDECIDED + "oscil·la"),
    ("minim_condicionat", "x**2*(1+2*cos(1/(x**2+y**2)))", "0", {}, UNDECIDED + "oscil·la"),
]

HOLDS = [
    *CORNERS_TRUE,
    *INFINITE_TRUE,
    *SLOPES_TRUE,
    *NEAR_0_TRUE,
    *AXIS_TRUE,
    *ZERO_BASE_TRUE,
    *C2_TRUE,
    *OSCILLATING_TRUE,
]
DOES_NOT_HOLD = [
    *CORNERS_FALSE,
    *INFINITE_FALSE,
    *SLOPES_FALSE,
    *NEAR_0_FALSE,
    *AXIS_FALSE,
    *SECTOR_FALSE,
    *TAYLOR_FALSE,
    *SMALL_FALSE,
    *TINY_FALSE,
    *CUSPS_FALSE,
    *MANY_PARTS_FALSE,
    *C2_FALSE,
    *OSCILLATING_FALSE,
]


@pytest.mark.timeout(25)
@pytest.mark.parametrize(("kind", "function", "value", "certificate"), HOLDS)
def test_what_holds_is_shown(kind: PropertyKind, function: str, value: str, certificate: dict[str, object]) -> None:
    assert status(kind, function, value, **certificate) in ("ok", "plausible")


@pytest.mark.timeout(25)
@pytest.mark.parametrize(("kind", "function", "value", "certificate", "why"), DOES_NOT_HOLD)
def test_what_does_not_hold_never_passes(
    kind: PropertyKind, function: str, value: str, certificate: dict[str, object], why: str
) -> None:
    expected = "indeterminat" if why.startswith(UNDECIDED) else "falla"
    found, detail = verdict(kind, function, value, **certificate)
    assert (found, why.removeprefix(UNDECIDED) in detail) == (expected, True), (found, detail)


def test_a_path_that_is_not_real_refutes_nothing() -> None:
    not_real = Path(x="t/10", y=_COMPLEX)
    g = {"fita": "10**6*r**(1/6)"}
    assert status("continua", "10**6*Abs(x)**(13/6)/(x**2+y**2)", "0", not_real, **g) == "plausible"


@pytest.mark.parametrize("function", ["Abs(x)**y", "Abs(x)**(x**2)", "(x**2)**(x*y)"])
def test_zero_to_a_power_that_is_not_positive_is_a_hole(function: str) -> None:
    assert status("parcials_existeixen", function) == "falla"


def test_a_power_that_may_be_defined_is_not_called_undefined() -> None:
    # On x = 0 it is 0^(y^2) = 0.
    f = "Abs(x)**(y**2-x**2)"
    assert status("limit_no_existeix", f, **paths(("t", "t"), ("0", "t"))) != "falla"


@pytest.mark.parametrize("function", ["Max(x,0)**3", "floor(x)", "Min(x,0)*x**2"])
def test_a_side_on_which_f_is_constant_is_an_extremum_that_is_not_strict(function: str) -> None:
    for kind in ("no_extrem_condicionat", "minim_condicionat", "maxim_condicionat"):
        assert status(kind, function) == "falla", kind


def test_the_sign_near_zero_is_that_of_the_leading_term() -> None:
    assert sign_near_zero(10**6 * T ** sp.Rational(13, 6) - T**2 / 100, T) == -1
    assert sign_near_zero(10**6 * T ** sp.Rational(9, 7) - T ** sp.Rational(6, 5) / 10**6, T) == -1
    assert sign_near_zero(1 / sp.log(T), T) == -1


def test_a_limit_that_does_not_exist_has_no_value() -> None:
    for e in (1 / T, -1 / T, 1 / T**2, sp.sin(1 / T), sp.sign(T), sp.log(T**2)):
        found = limit(e, T)
        assert found.exists is not True and found.value is None, e


def test_an_infinite_limit_has_a_sign_only_when_both_sides_agree() -> None:
    assert limit(sp.Abs(T) / T**2, T).towards == sp.oo
    assert limit(sp.sign(T) / T**2, T).towards is None
    assert limit(sp.floor(T) / T, T).towards is None  # 0 on one side, oo on the other


def test_a_limit_from_those_of_its_parts() -> None:
    a, b = sp.Dummy("a", real=True), sp.Dummy("b", real=True)
    far = sp.atan(1 / (T**2 * (a**2 + b**2)))
    assert limit(a * far + b, T).value == sp.pi * a / 2 + b
    assert limit(sp.Abs(T) ** SMALL, T).value == 0
    assert limit(SMALL ** sp.Abs(T), T).value == 1
    assert limit(SMALL * sp.log(T**2), T).towards == -sp.oo
    # 0 times oo is not decided by its parts.
    assert limit(T * sp.exp(1 / T**2) * far, T).value is None


def test_the_limit_of_an_exponential_is_read_from_its_exponent() -> None:
    m = sp.Dummy("m", real=True)
    assert limit(sp.exp(-((m * T - T**2) ** 2) / T**8), T).value == 0
    assert limit(sp.exp(1 / T), T).exists is False
    assert limit(sp.exp((m - 1) / T**2), T).exists is None


def test_a_bounded_factor_times_one_that_tends_to_zero() -> None:
    m = sp.Dummy("m", real=True)
    assert limit(m * T * sp.sin(1 / (T**2 * (1 + m**2))), T).value == 0
    assert limit(sp.sin(1 / T) * sp.cos(T), T).exists is not True


def test_a_coefficient_that_is_zero_with_roots_in_it_is_seen_to_be_zero() -> None:
    slope = (5000 + sp.sqrt(25999)) / 999  # a root of 1000 (m - 5)^2 = 1 + m^2
    assert limit((1 + slope**2 - 1000 * (slope - 5) ** 2) / T + sp.sqrt(2), T).value == sp.sqrt(2)


def test_the_sides_are_compared_for_a_parameter_near_zero() -> None:
    far = sp.sign(T) * sp.Max(0, SMALL - sp.Rational(1, 10**6))
    assert limit(far, T).value == 0
    assert limit(sp.sign(T) * SMALL, T).exists is False


def test_a_constant_as_small_as_one_likes_is_seen_to_be_elsewhere() -> None:
    assert numerically_elsewhere(sp.Rational(1, 10**8) + T**2, T, "+", sp.Integer(0))
    assert not numerically_elsewhere(1 / sp.log(T), T, "+", sp.Integer(0))
    assert not numerically_elsewhere(T ** sp.Rational(1, 1000), T, "+", sp.Integer(0))
