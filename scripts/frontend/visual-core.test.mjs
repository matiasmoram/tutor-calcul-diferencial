// Node tests of frontend/visual-core.js (no DOM, no libraries):  node --test scripts/frontend
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

vm.runInThisContext(fs.readFileSync(new URL("../../frontend/visual-core.js", import.meta.url), "utf8"), { filename: "visual-core.js" });
const { Vis } = globalThis;
const f = (src, o) => Vis.fn(src, o);
const close = (a, b, eps = 1e-6) => assert.ok(Math.abs(a - b) <= eps * (1 + Math.abs(b)), `${a} is not ${b}`);
const X = [-3, 3];

/* ---------- typed forms ---------- */

const [x, y] = [0.5, 0.7];
const FORMS = [["2x", 2 * x], ["xy", x * y], ["2xy", 2 * x * y], ["x²", x * x], ["x² + y²", x * x + y * y], ["|x|", x], ["sqrt|x|", Math.sqrt(x)],
  ["√(x)", Math.sqrt(x)], ["√x", Math.sqrt(x)], ["x√y", x * Math.sqrt(y)], ["√(x²+y²)", Math.hypot(x, y)], ["sin x", Math.sin(x)], ["sinx", Math.sin(x)],
  ["sin xy", Math.sin(x * y)], ["sin x cos y", Math.sin(x) * Math.cos(y)], ["sin²x", Math.sin(x) ** 2], ["sin^2(x)", Math.sin(x) ** 2],
  ["sin^2 x", Math.sin(x) ** 2], ["ln(x)", Math.log(x)], ["tg(x)", Math.tan(x)], ["arctan(x)", Math.atan(x)], ["sen(x)", Math.sin(x)],
  ["e^-x", Math.E ** -x], ["e^(-x^2)", Math.E ** (-x * x)], ["e^{-x²}", Math.E ** (-x * x)], ["x**2", x * x], ["x·y", x * y], ["x×y", x * y],
  ["x−y", x - y], ["½x", x / 2], ["f(x,y)=x^2", x * x], ["z = xy", x * y], ["x(x+1)", x * (x + 1)], ["y(x+1)", y * (x + 1)],
  ["(x+y)(x-y)", (x + y) * (x - y)], ["exp x", Math.exp(x)], ["π x", Math.PI * x], ["1,5x", 1.5 * x], ["Abs(x)", x], ["max(|x|,|y|)", y],
  ["max(1,5)", 5], ["x^2y", x * x * y], ["x^2y^2/(x^2+y^2)", (x * x * y * y) / (x * x + y * y)], ["3sin(xy)/(xy)", (3 * Math.sin(x * y)) / (x * y)],
  ["x|y|/√(x²+y²)", (x * y) / Math.hypot(x, y)], ["-x^2", -x * x], ["2^-x", 2 ** -x], ["x^(1/3)", Math.cbrt(x)], ["(x-1)log(x+y)", (x - 1) * Math.log(x + y)],
  ["xy²/(x²+y⁴)", (x * y * y) / (x * x + y ** 4)], ["arcsin(x/y)", Math.asin(x / y)], ["e^(√|xy|)", Math.E ** Math.sqrt(x * y)], ["xsiny", x * Math.sin(y)],
  ["|x|-|y|", x - y], ["|x-|y||", Math.abs(x - y)], ["x/2y", (x / 2) * y], ["cos(2πx)", Math.cos(2 * Math.PI * x)],
  ["2(x²+y²)sin(1/√(x²+y²))", 2 * (x * x + y * y) * Math.sin(1 / Math.hypot(x, y))]];

test(`${FORMS.length} typed forms`, () => { for (const [s, v] of FORMS) close(f(s).f(x, y), v, 1e-12); });

test("errors are in Catalan and say where", () => {
  for (const [s, re] of [["x^2+", /no està acabada/], ["(x+y", /Falta un parèntesi/], ["x+y)", /Sobra un parèntesi/], ["x^2,y", /Sobra una coma/], ["|x", /Falta tancar/],
    ["x^2+y^2=1", /equació/], ["x $ y", /No s'entén «\$»/], ["sin", /no està acabada/], ["sin^-1 x", /arcsin/], ["", /Escriu una fórmula/], ["max(x)", /arguments/]]) {
    assert.throws(() => f(s), (e) => { assert.ok(e instanceof Vis.ParseError, s); assert.match(e.message, re); return Number.isInteger(e.pos); });
  }
});

test("letters other than the variables are parameters, or an error when they are not allowed", () => {
  const g = f("ax^2+by^2", { params: { a: 2, b: 3 } });
  assert.deepEqual(g.params, ["a", "b"]);
  close(g.f(1, 1), 5);
  assert.throws(() => f("k*x", { allow: false }), /cap variable/);
  assert.deepEqual(f("sin(s)+t", { vars: ["s", "t"] }).params, []);
});

test("odd roots are the real ones (t3-9)", () => {
  close(f("x^(1/3)y^(1/3)").f(-8, 8), -4);
  close(f("cbrt(x)").f(-8, 0), -2);
  close(f("nthRoot(x,3)").f(-8, 0), -2);
  assert.ok(Number.isNaN(f("sqrt(x)").f(-1, 0)));
});

test("derivatives agree with finite differences", () => {
  for (const s of ["x^4+y^4-2y^2+4xy-2x^2", "sin(x)cos(y)+x^2y", "e^(x*y)/(1+x^2)", "x^(1/3)+y^2", "ln(2+xy)", "x^y+2", "sqrt(x^2+y^2+1)", "arctan(x/(1+y^2))", "max(x^2,y)"]) {
    const g = f(s), p = [0.7, 1.3], h = 1e-5;
    const num = [(g.f(p[0] + h, p[1]) - g.f(p[0] - h, p[1])) / (2 * h), (g.f(p[0], p[1] + h) - g.f(p[0], p[1] - h)) / (2 * h)];
    const j = g.grad(...p);
    num.forEach((v, i) => close(j[i], v, 1e-6));
    const hxx = (g.f(p[0] + 1e-3, p[1]) - 2 * g.f(...p) + g.f(p[0] - 1e-3, p[1])) / 1e-6;
    close(g.hess(...p)[0][0], hxx, 1e-3);
  }
});

test("printers: app syntax, sympy and TeX", () => {
  const g = f("2x²y/(x⁴+y²) − |x|");
  assert.equal(g.expr(), "2*x^2*y/(x^4+y^2)-abs(x)");
  assert.equal(g.sympy(), "2*x**2*y/(x**4+y**2)-Abs(x)");
  for (const s of ["2xy", "-x^2", "(x+y)^2/(x-y)", "e^(-x^2)", "sin^2 x", "x/(2y)", "x-(y-1)", "x^(y+1)"]) close(f(f(s).expr()).f(0.4, 1.1), f(s).f(0.4, 1.1), 1e-12);
  assert.equal(f("4xy").tex(), "4xy");
  assert.equal(f("2*3").tex(), "2\\cdot 3");
});

test("what Contraexemples sends keeps the meaning of what the student typed", () => {
  const c = { allow: false };  // as contraexemples.js: x and y only
  assert.equal(f("nthroot(x,2*2)", c).sympy(), "(x)**(1/(2*2))");
  close(f("nthroot(x,1+2)", c).f(8, 0), 2, 1e-12);
  close(f("E^x", c).f(1, 0), Math.E, 1e-12);
  assert.equal(f("E^x", c).sympy(), "exp(x)");
  close(f("floor(x)+y", c).f(1.7, 0.5), 1.5, 1e-12);
  assert.equal(f("floor(x)", c).sympy(), "floor(x)");
  close(f("1,5x").f(2, 0), 3, 1e-12);
  assert.throws(() => f("(1,5)*x", c));
});

/* ---------- the wrong results of the old tools ---------- */

const study = (s, a, fa = null, o) => { const g = f(s, o); return Vis.limit(g.f, a, fa); };

test("t2-4d 3sin(xy)/(xy): the limit is 3, although f is not defined on the axes", () => {
  const r = study("3sin(xy)/(xy)", [0, 0]);
  assert.equal(r.state, "existeix");
  close(r.L, 3, 1e-3);
});

test("x²+y² off the origin with f(0,0)=1: the limit 0 exists and f is not continuous", () => {
  const r = study("x^2+y^2", [0, 0], 1);
  assert.equal(r.state, "evitable");
  assert.ok(Math.abs(r.L) < 1e-3);
  assert.equal(study("x^2+y^2", [0, 0], 0).cont, true);
});

test("polynomials have a limit everywhere, however large the numbers", () => {
  assert.equal(study("1000x+1", [0, 0]).state, "existeix");
  assert.equal(study("x^2+y^2", [1000, 1000]).state, "existeix");
});

test("slow convergence is not disagreement", () => {
  for (const s of ["sqrt(sqrt(abs(x)))", "1/log(x^2+y^2)", "(x^2+y^2)^(1/10)"]) assert.notEqual(study(s, [0, 0], 0).state, "camins", s);
});

test("no limit is found where there is none", () => {
  for (const [s, fa] of [["x*y/(x^2+y^2)", null], ["x^2*y/(x^4+y^2)", null], ["2xy/(x^2+y^2)", 1], ["xy^3/(x^2+y^6)", 0]]) assert.equal(study(s, [0, 0], fa).state, "camins", s);
  assert.notEqual(study("sin(1/sqrt(x^2+y^2))", [0, 0], 0).state, "existeix");
});

test("limits of the course that exist", () => {
  for (const [s, a, fa, L] of [["(2+3x+4y^2)/(x+1)", [0, 0], null, 2], ["x^4y^4/sqrt(x^2+y^2)", [0, 0], null, 0], ["x^5/(x^4+y^2)", [0, 0], null, 0],
    ["(x-1)^3y^2/((x-1)^4+y^4)", [1, 0], 0, 0], ["x^2y/(x^2+y^2)", [0, 0], 0, 0], ["x*abs(y)/sqrt(x^2+y^2)", [0, 0], 0, 0]]) {
    const r = study(s, a, fa);
    assert.equal(r.state, "existeix", s);
    assert.ok(Math.abs(r.L - L) < 2e-3, s);
  }
});

const crit = (s, W = X) => Vis.critical(f(s), W, W);
const kinds = (r) => r.points.map((q) => q.kind);

test("t5-5e y²−x³ has no minimum at the origin: the Hessian is degenerate", () => {
  const r = crit("y^2-x^3");
  assert.equal(r.points.length, 1);
  assert.deepEqual(kinds(r), ["degenerat"]);
});

test("t5-8a (x−y)³+(x+y)²: the Hessian does not decide", () => { assert.deepEqual(kinds(crit("(x-y)^3+(x+y)^2")), ["degenerat"]); });

test("nondegenerate points keep their kind", () => {
  assert.deepEqual(kinds(crit("x^4+y^4-2y^2+4xy-2x^2")).sort(), ["degenerat", "mínim", "mínim"]);
  assert.deepEqual(kinds(crit("x^2+y^2+3xy")), ["sella"]);
  assert.deepEqual(kinds(crit("(x-1)^2+(x-y)^2")), ["mínim"]);
  assert.deepEqual(kinds(crit("exp(1-x^2-y^2)")), ["màxim"]);
  assert.deepEqual(kinds(crit("sin x + sin y + cos(x+y)")).sort(), ["màxim", "màxim", "mínim", "sella", "sella", "sella"]);
});

test("curves of critical points are not a list of isolated points", () => {
  for (const s of ["-3x^2y^2+x^3y^3", "sin(x^2y)", "sin(xy)+cos(xy)", "sqrt(cos(x^2+y^2))", "xy/(x^2+y^2)", "(x^2+y^2+2x)x^3"]) assert.equal(crit(s).many, true, s);
  for (const s of ["x^4+y^4-2y^2+4xy-2x^2", "y^2-x^3", "x^3-3xy^2", "(y-3x^2)(y-x^2)"]) assert.equal(crit(s).many, false, s);
});

test("critical points of any function of the course take well under a second", () => {
  for (const s of ["y+x^((log(x))*(arctan(sin(cos(x*y)))))", "xy(x^2-y^2)/(x^2+y^2)", "-y^4-e^(-x^2)+2y^2*sqrt(e^x+e^(-x^2))"]) {
    const t = performance.now();
    crit(s);
    assert.ok(performance.now() - t < 1500, s);
  }
});

const region = (s, cons, W = X) => Vis.candidates(f(s), cons.map((c) => Vis.relation(c)), W, W);
const ext = (r) => r.cands.filter((q) => q.ext).map((q) => [q.ext, +q.v.toFixed(3)]);

test("t6-3d x²+y²+1 on a line: the origin is the minimum, not a maximum, and the set is not bounded", () => {
  const r = region("x^2+y^2+1", ["2x+3y=0"]);
  assert.equal(r.bounded, false);
  assert.equal(r.compact, false);
  assert.deepEqual(ext(r), [["mínim", 1]]);
});

test("t6-3b x²y on the hyperbola xy=1 is not a compact problem", () => {
  const r = region("x^2*y", ["xy=1"]);
  assert.equal(r.bounded, false);
  assert.equal(r.compact, false);
});

test("t6-3c x²+y² on the unit circle is constant", () => {
  const r = region("x^2+y^2", ["x^2+y^2=1"], [-2, 2]);
  assert.ok(r.constant);
  close(r.constant.value, 1);
});

test("t6-9 the set is compact: x>0 is implied by the rest", () => {
  const r = region("log(8xy-x^2+1)", ["x>0", "xy<=8", "1<=y", "y<=x^2"], [-1, 10]);
  assert.equal(r.closed, true);
  assert.equal(r.compact, true);
  assert.deepEqual(ext(r).sort(), [["màxim", +Math.log(61).toFixed(3)], ["mínim", 0]].sort());
});

test("t6-3a, t6-8, t6-4c: extrema that the statement asks for", () => {
  assert.deepEqual(ext(region("x", ["x^2+2y^2=3"])).sort(), [["màxim", 1.732], ["mínim", -1.732]]);
  const disc = region("x-x^2-y^2", ["x^2+y^2<1"], [-1.5, 1.5]);
  assert.equal(disc.closed, false);
  assert.deepEqual(ext(disc).sort(), [["màxim", 0.25], ["ínfim", -2]].sort());
  const tri = region("x^2+y^2-x*y+y+x", ["x+y>=-3", "x<=y", "y<=0"], [-3.75, 0.75]);
  assert.equal(tri.compact, true);
  assert.deepEqual(ext(tri).sort(), [["màxim", 6], ["mínim", -1]].sort());
});

/* ---------- drawing ---------- */

test("levels are uniform and contain 0", () => {
  const L = Vis.levels(Vis.sample(f("x^4+y^4-2y^2+4xy-2x^2").f, [-2, 2], [-2, 2], 121));
  assert.ok(L.list.length >= 6 && L.list.length <= 16);
  assert.ok(L.list.includes(0));
  for (let i = 1; i < L.list.length; i++) close(L.list[i] - L.list[i - 1], L.step, 1e-9);
});

test("grid and contourLines as the home figure uses them", () => {
  const g = Vis.grid((a, b) => a * a + b * b, [-2, 2], [-2, 2], 41, 41);
  assert.equal(g.z.length, 41);
  assert.equal(g.xs.length, 41);
  const lines = Vis.contourLines(g, 1);
  assert.equal(lines.length, 1);
  for (const [a, b] of lines[0]) close(Math.hypot(a, b), 1, 0.02);
  assert.ok(Math.hypot(lines[0][0][0] - lines[0].at(-1)[0], lines[0][0][1] - lines[0].at(-1)[1]) < 1e-9);
});

test("the window contains the point, the region and the structure of f", () => {
  const W = Vis.autoWindow(f("x^4+y^4-2y^2+4xy-2x^2"), [], []);
  assert.ok(W[0][1] >= 1.42 && W[0][1] <= 3, String(W));
  const D = Vis.autoWindow(f("x-x^2-y^2"), [Vis.relation("x^2+y^2<1")], []);
  assert.ok(D[0][0] < -1 && D[0][1] > 1 && D[0][1] < 2, String(D));
  const P = Vis.autoWindow(f("x*y^(3/2)"), [], [[4, 1]]);
  assert.ok(P[0][1] > 4, String(P));
});

test("piecewise functions: the value on a set", () => {
  const g = Vis.piecewise([{ f: "0", when: ["0<y", "y<x^2"] }, { f: "1" }]);
  assert.equal(g.f(1, 0.5), 0);
  assert.equal(g.f(1, 2), 1);
  assert.equal(g.f(1, -1), 1);
});

test("an exponent with an odd denominator is a real root, however it is written", () => {
  for (const e of ["1/5", "0.2", "0.1*2", "1-0.8", "0.1+1/10"]) close(f(`x^(${e})`).f(-32, 0), -2);
  close(f("x^0.4").f(-32, 0), 4);
  close(f("(x^(2/3))^(3/2)").f(-8, 0), 8);
  assert.ok(Number.isNaN(f("x^0.5").f(-4, 0)));
});

test("a curve through the nodes of the grid has no gaps, on it exactly or off it by rounding", () => {
  const drawn = (s) => { let L = 0; for (let k = 0; k < s.length; k += 4) L += Math.hypot(s[k + 2] - s[k], s[k + 3] - s[k + 1]); return L; };
  // The length of a line a·x + b·y = c inside the window.
  const chord = (a, b, c, U, V) => {
    const inside = (v, [p, q]) => v >= p - 1e-9 && v <= q + 1e-9;
    const ends = [...(b ? U.map((u) => [u, (c - a * u) / b]).filter((p) => inside(p[1], V)) : []), ...(a ? V.map((v) => [(c - b * v) / a, v]).filter((p) => inside(p[0], U)) : [])];
    return Math.max(...ends.flatMap((p) => ends.map((q) => Math.hypot(p[0] - q[0], p[1] - q[1]))));
  };
  const LINES = [["x+y", 1, 1, 1], ["y-x", -1, 1, 0], ["y", 0, 1, 0.3], ["x", 1, 0, 0.1], ["2x-y", 2, -1, 0.2]];
  for (const n of [71, 121, 161]) for (const w of [1, 1.2, 1.5, 2, 2.4, 3, 4, 5, 10]) for (const wide of [1, 2]) {
    const U = [-w * wide, w * wide], V = [-w, w];
    const ratio = (g, level, length) => {
      const r = drawn(Vis.segments(Vis.sample(g, U, V, n, n), level)) / length;
      assert.ok(Math.abs(r - 1) < 0.02, `${(100 * r).toFixed(1)} % drawn: ${g}, n=${n}, window ${U} × ${V}`);
    };
    for (const [src, a, b, c] of LINES) { ratio(f(src).f, c, chord(a, b, c, U, V)); ratio(f(`${src}-${c}`).f, 0, chord(a, b, c, U, V)); }
    ratio(f("x^2+y^2").f, 1, 2 * Math.PI);
    ratio(f("xy").f, 0, 2 * w * wide + 2 * w);
  }
});

test("a level curve does not pass where f jumps over the level (t2-12: the pole x+y=0)", () => {
  const g = f("(x^2+y^2)/(x+y)"), S = Vis.sample(g.f, [-2, 2], [-2, 2], 101);
  for (const l of Vis.levels(S).list) {
    const s = Vis.segments(S, l);
    for (let k = 0; k < s.length; k += 2) {
      const d = Math.abs(g.f(s[k], s[k + 1]) - l) / (Math.hypot(...g.grad(s[k], s[k + 1])) || 1);
      assert.ok(d < 0.04, `level ${l} at (${s[k]}, ${s[k + 1]})`);
    }
  }
  const saw = Vis.sample((x) => (x < 0.013 ? -1 : 1), [-1, 1], [-1, 1], 41);
  assert.equal(Vis.segments(saw, 0).length, 0);
});

/* ---------- derivatives where the formula has none ---------- */

test("corners and jumps have no derivative of their own", () => {
  assert.ok(f("abs(y)").grad(1, 0).some(Number.isNaN));
  assert.ok(f("max(x,y)").grad(1, 1).some(Number.isNaN));
  assert.deepEqual(f("max(x,x)").grad(1, 1), [1, 0]);
  assert.ok(f("floor(x)").grad(1, 0).some(Number.isNaN));
  assert.equal(f("abs(y)").grad(1, -2)[1], -1);
});

test("a parameter as exponent is a constant: x^p with x < 0 has derivatives (t2-7c)", () => {
  const g = Vis.fn("x^p*y^q", { params: { p: 2, q: 1 } });
  assert.deepEqual(g.grad(-3, 2), [-12, 9]);
});

test("the gradient at a point defined apart comes from the quotients (t3-26, t2-12c, t2-5d)", () => {
  const at0 = (g, v) => (a, b) => (a === 0 && b === 0 ? v : g.f(a, b));
  const osc = f("2(x^2+y^2)sin(1/sqrt(x^2+y^2))");
  for (const v of Vis.gradient(at0(osc, 0), null, [0, 0])) close(v, 0, 1e-3);
  const slope = Vis.piecewise([{ f: "0", when: ["x+y = 0"] }, { f: "(x^2+y^2)/(x+y)" }]);
  assert.equal(slope.regular(0, 0), false);
  assert.equal(slope.regular(1, 0), true);
  for (const v of Vis.gradient(slope.f, null, [0, 0])) close(v, 1, 1e-6);
  const curve = Vis.piecewise([{ f: "0", when: ["x = -y^2"] }, { f: "x/(x+y^2)" }]);
  const [gx, gy] = Vis.gradient(curve.f, null, [0, 0]);
  assert.ok(Number.isNaN(gx) && gy === 0);
});

test("the limit of (x²+y²)/(x+y) does not exist, also with the value 0 on x+y=0 (t2-12c)", () => {
  const g = Vis.piecewise([{ f: "0", when: ["x+y = 0"] }, { f: "(x^2+y^2)/(x+y)" }]);
  assert.equal(Vis.limit(g.f, [0, 0], 0).state, "camins");
});

test("a continuous quotient away from the origin has its limit (t5-1f: y²/x³ at (1,−1))", () => {
  const r = Vis.limit(f("y^2/x^3").f, [1, -1], 1);
  assert.equal(r.state, "existeix");
  close(r.L, 1, 1e-3);
});

test("a line of critical points is found when Newton lands on few of them (t5-9, t6-3b, (x−y)²)", () => {
  const nine = crit("(x^2+y^2+2x)x^3");
  assert.equal(nine.many, true);
  assert.deepEqual(kinds(nine), ["màxim"]);
  for (const s of ["x^2 y", "(x-y)^2", "x^2"]) assert.equal(crit(s).many, true, s);
  for (const s of ["x^4+y^4", "y^2-x^3", "(y-x^2)(y-2x^2)", "x^3-3x*y^2"]) assert.equal(crit(s).many, false, s);
});

test("the window shows curves and sets that have no end (t6-6, t1-8d, t2-13b)", () => {
  const rel = (s) => Vis.relation(s), R = (W) => W[0][1];
  assert.equal(R(Vis.autoWindow(null, [], [], [rel("x+y=4"), rel("x^2+4y^2=4")])), 5);
  assert.equal(R(Vis.autoWindow(null, [rel("x^2+y=5")])), 6);
  const W = Vis.autoWindow(null, [rel("xy log(x-y) > 5")]), g = rel("xy log(x-y) > 5");
  assert.ok(Vis.linspace(...W[0], 41).some((a) => Vis.linspace(...W[1], 41).some((b) => g.holds(a, b))));
  assert.equal(R(Vis.autoWindow(null, [rel("x^2+y+cos(xy)=1")], [[0, 0]])), 2);
});
