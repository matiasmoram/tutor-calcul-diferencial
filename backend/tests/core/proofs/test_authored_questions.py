"""The right option of each authored question, argued apart from the YAML: where the question is about a concrete case the
answer is computed, and elsewhere a few words say what it has to be. Moving `bona` to another option fails here, and so
does a new question that nobody has argued."""

import sympy as sp

from tests.fixtures.proofs import authored_proofs

x, y, z, t, k = sp.symbols("x y z t k", real=True)


def _variable_that_depends_on_the_other() -> str:
    """Near (1, 0) on the circle: the one whose partial derivative is not 0 there."""
    circle = x**2 + y**2 - 1
    (solved,) = (v for v in (x, y) if circle.diff(v).subs({x: 1, y: 0}) != 0)
    return f"La ${solved}$ en funció"


def _dimension_of_the_tangent_line_of_a_curve() -> str:
    """The circle x²+y²=1, z=0 of the space, at (1, 0, 0)."""
    jacobian = sp.Matrix([x**2 + y**2 - 1, z]).jacobian([x, y, z]).subs({x: 1, y: 0, z: 0})
    return f"${len(jacobian.nullspace())}$"


def _normal_space_of_a_surface() -> str:
    """The sphere, at the north pole: the span of its gradient."""
    gradient = sp.Matrix([x**2 + y**2 + z**2 - 1]).jacobian([x, y, z]).subs({x: 0, y: 0, z: 1})
    return {1: "La recta", 2: "El pla", 3: "Tot"}[gradient.rank()]


def _equations_of_the_system() -> str:
    """Three variables and two constraints: the derivatives of L by the variables and by the multipliers."""
    variables, multipliers = sp.symbols("x1:4"), sp.symbols("l1:3")
    return f"${len(variables) + len(multipliers)}$"


def _multipliers_at_the_cusp() -> str:
    """f=x on y²=x³ has a minimum at the origin, and ∇f=λ∇Φ has no solution there."""
    multiplier, origin = sp.Symbol("l"), {x: 0, y: 0}
    equations = [(x - multiplier * (y**2 - x**3)).diff(v).subs(origin) for v in (x, y)]
    assert sp.solve(equations, multiplier) == []
    return "no hi hagi cap"


def _hessian_at_a_maximum() -> str:
    """-t⁴ has a strict maximum at 0 with second derivative 0: not negative definite."""
    assert (-(t**4)).diff(t, 2).subs(t, 0) == 0
    return "semidefinida negativa"


def _what_fails_without_compactness() -> str:
    """On (0, 1), f(x)=x: the supremum exists and f is continuous, but the points 1-1/k leave the set."""
    interval = sp.Interval.open(0, 1)
    assert interval.sup == 1 and sp.limit(1 - 1 / k, k, sp.oo) not in interval
    return "límit de la parcial"


ANSWERS: dict[tuple[str, int], str] = {
    ("weierstrass", 0): _what_fails_without_compactness(),
    ("weierstrass", 1): r"a $f(x_{n_k})\to f(x^*)$",  # continuity passes the limit through f; the rest is about K
    ("implicita-a-parametrica", 0): "teorema de la funció implícita",  # its hypothesis is a minor that is not 0
    ("implicita-a-parametrica", 1): _variable_that_depends_on_the_other(),
    ("parametrica-a-implicita", 0): "$G''$",  # ρ(Ω') is open in M because it is the preimage of Ω' by ρ⁻¹
    ("parametrica-a-implicita", 1): r"no són de $\rho(\Omega')$",  # M could come back near a, away from ρ(Ω')
    (
        "grafica-es-varietat",
        0,
    ): r"$D\rho(\mathbf{x})$ existeixi",  # ρ is injective, with a continuous inverse, for any f
    ("grafica-es-varietat", 1): "una sola funció",  # two points for each x, and two for each y
    ("espai-tangent", 0): "dimensions coincideixen",  # the ranks only enter in the count of dimensions
    ("espai-tangent", 1): _dimension_of_the_tangent_line_of_a_curve(),
    ("espai-normal", 0): "generessin",  # orthogonal with any rank, but fewer independent vectors than the dimension
    ("espai-normal", 1): _normal_space_of_a_surface(),
    ("extrem-condicionat", 0): "ortogonal a tot",  # T_M(a)⊥ asks for every v
    ("extrem-condicionat", 1): "candidat",  # the condition is necessary, not sufficient
    ("cas-no-condicionat", 0): "extrem lliure",  # ∇f(a)=0
    ("cas-no-condicionat", 1): r"$N_M(\mathbf{a})$ té vectors diferents",  # its dimension is n-m>0
    ("multiplicadors-de-lagrange", 0): _multipliers_at_the_cusp(),
    ("multiplicadors-de-lagrange", 1): _equations_of_the_system(),
    ("hessiana-sobre-la-varietat", 0): "anul·lar els termes",  # they carry the first derivatives of F at a
    ("hessiana-sobre-la-varietat", 1): r"$\nabla F(\mathbf{a})=\mathbf{0}$",  # and ∇f(a) is only normal to M
    ("condicio-suficient-de-maxim", 0): _hessian_at_a_maximum(),
    ("condicio-suficient-de-maxim", 1): r"no sigui $\mathbf{0}$",  # Dρ(b) is injective
}


def test_the_right_option_is_the_one_argued_here() -> None:
    questions = {(p.id, n): q for p in authored_proofs().proofs.values() for n, q in enumerate(p.questions)}
    assert questions.keys() == ANSWERS.keys()
    for key, question in questions.items():
        assert [i for i, option in enumerate(question.options) if ANSWERS[key] in option] == [question.right], key
