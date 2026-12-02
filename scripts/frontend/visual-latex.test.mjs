// Node tests of the statement reader (frontend/visual-latex.js), on real statements of the collection.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

for (const f of ["visual-core.js", "visual-latex.js"]) {
  vm.runInThisContext(fs.readFileSync(new URL(`../../frontend/${f}`, import.meta.url), "utf8"), { filename: f });
}
const { Vis } = globalThis;
const statements = Object.fromEntries(JSON.parse(fs.readFileSync(new URL("./fixtures/statements.json", import.meta.url), "utf8")).map((e) => [e.id, e]));
const read = (id) => Vis.latex.forExercise(statements[id]);

// id -> what the plot must open with (fields that are not listed are not checked).
const EXPECTED = {
  "t2-2c": { f: "a*x^2+b*y^2", mode: "nivells" },
  "t2-4a": { f: "(2+3*x+4*y^2)/(x+1)", a: [0, 0], mode: "limit" },
  "t2-4d": { f: "3*sin(x*y)/(x*y)", a: [0, 0], mode: "limit" },
  "t2-5a": { f: "x*y/(x^2+y^2)", a: [0, 0], mode: "limit" },
  "t2-6": { f: "1", a: [0, 0], mode: "limit" },
  "t2-7c": { f: "x^p*y^q/(x^2+y^2-x*y)", a: [0, 0], mode: "limit" },
  "t2-8a": { f: "x*y^2/(x^2+y^4)", a: [0, 0], fa: 0 },
  "t2-8d": { f: "x*y^2/(x^2+y^6)", a: [0, 0], fa: 0 },
  "t2-11": { f: "(x-1)^3*y^2/((x-1)^4+y^4)", a: [1, 0], fa: 0 },
  "t3-2": { a: [1, 1], mode: "derivades" },
  "t3-4": { f: "2*x*y/(x^2+y^2)", a: [0, 0], fa: 1, mode: "derivades" },
  "t3-9": { f: "x^(1/3)*y^(1/3)", a: [0, 0], mode: "derivades" },
  "t3-12": { map: ["x*y^(3/2)", "x^(3/2)-y^2"], a: [4, 1], mode: "canvi" },
  "t3-14a": { a: [1, 0], direction: [2, 1], mode: "derivades" },
  "t3-22": { a: [0, 0], fa: 0 },
  "t3-25a": { map: ["r*cos(φ)", "r*sin(φ)"], labels: ["r", "φ"] },
  "t4-1": { a: [0, 0], fa: 0 },
  "t4-5d": { map: ["log(x*y)", "(x^2+y^2)^(-1)"], constraints: ["0 < y", "y < x"] },
  "t4-6a": { map: ["cosh(s)*cos(t)", "sinh(s)*sin(t)"], labels: ["s", "t"], constraints: ["s > 0"] },
  "t4-7b": { map: ["x^2*y", "x*y^2"], a: [2, 1] },
  "t4-9a": { map: ["r*cos(φ)", "r*sin(φ)"], constraints: ["0 < r"] },
  "t4-11c": { constraints: ["abs(y) > abs(x)"] },
  "t4-16a": { map: ["u^3-3*u*v^2", "3*u^2*v-v^3"], labels: ["u", "v"] },
  "t4-25": { constraints: ["x^2+y+cos(x*y) = 1"], mode: "regio" },
  "t4-27": { constraints: ["x*y = log(x/y)"], mode: "regio" },
  "t5-1e": { f: "x^y", a: [1, 1], mode: "derivades" },
  "t5-6": { f: "1/2*(x^2+y^2)+k*x*y", mode: "extrems" },
  "t5-13b": { a: [-1, -1] },
  "t6-3a": { f: "x", constraints: ["x^2+2*y^2 = 3"], mode: "extrems" },
  "t6-5": { constraints: ["x^2-4*y = 0"], mode: "regio" },
  "t6-6": { constraints: ["x+y = 4", "x^2+4*y^2 = 4"] },
  "t6-8": { f: "x-x^2-y^2", constraints: ["x^2+y^2 < 1"] },
  "t6-9": { constraints: ["x > 0", "x*y <= 8", "1 <= y", "y <= x^2"] },
  "t6-10b": { constraints: ["pi/2 <= x", "x <= pi", "pi/2 <= y", "y <= pi"], mode: "extrems" },
  "t6-11": { f: "x^3-3*x*y^2", constraints: ["x^2 + y^2 = 1"] },
  "t6-14": { constraints: ["x^2+y^2-2*x <= 0", "x >= 1"] },
  "t1-7b": { constraints: ["x = λ*y"], mode: "regio" },
  "t1-7c": { constraints: ["x*y = 1"], mode: "regio" },
  "t1-7g": { constraints: ["x^2+y^2 <= 1"], curves: ["x = 0"] },
  "t1-8d": { constraints: ["x^2+y = 5"], mode: "regio" },
  "t2-13b": { constraints: ["x*y*log(x-y) > 5"] },
  "t2-14a": { constraints: ["2*x-3*y = 6", "x^2+y^3 <= 10"] },
  "t2-9b": { map: ["x*y/(x^2+y^2)^(1/2)", "x/(x+y^2)"], constraints: ["(x-2)^2+y^2 <= 1"] },
};

for (const [id, want] of Object.entries(EXPECTED)) {
  test(`${id} opens with the function of the statement`, () => {
    const got = read(id);
    assert.ok(got, "nothing was read");
    for (const [k, v] of Object.entries(want)) assert.deepEqual(got[k], v, k);
  });
}

test("statements with nothing concrete open nothing", () => {
  for (const id of ["t1-2", "t1-19a", "t2-3a", "t2-7a", "t2-23a", "t3-11a", "t3-15b", "t3-19", "t3-20", "t4-14a", "t4-22", "t4-28a", "t5-1j", "t6-1d", "t6-13"]) assert.equal(read(id), null, id);
});

test("functions by cases: never the branch of a curve as if it were the function (t2-22, t2-2i, t2-10)", () => {
  const p = read("t2-22");
  assert.equal(p.f, "0");
  assert.deepEqual(p.pieces, [{ f: "1+x^2", when: ["y = 0"] }, { f: "0" }]);
  assert.deepEqual(read("t2-2i").pieces, [{ f: "0", when: ["x = -y^2"] }, { f: "x/(x+y^2)" }]);
  assert.deepEqual(read("t2-10").pieces[0], { f: "0", when: ["x^2+y^2-1 = 0"] });
});

test("an indicator function reads its set (t3-18, t2-6)", () => {
  for (const id of ["t3-18", "t2-6"]) {
    const { pieces } = read(id);
    assert.deepEqual(pieces, [{ f: "0", when: ["0 < y", "y < x^2"] }, { f: "1" }]);
    const g = Vis.piecewise(pieces);
    assert.equal(g.f(0.5, 0.1), 0);
    assert.equal(g.f(0.5, 0.5), 1);
  }
});

test("parameters become sliders with the range of the statement", () => {
  const p = read("t2-2c").params;
  assert.deepEqual(Object.keys(p), ["a", "b"]);
  assert.ok(p.a.min > 0 && p.a.value === 1 && p.b.value === 2);
  assert.equal(read("t2-7c").params.p.step, 1);
  assert.ok(read("t5-6").params.k.min < 0);
});

test("the statement decides which function is drawn when there are two (t2-8d is about g)", () => {
  assert.equal(read("t2-8d").name, "g");
  assert.deepEqual(read("t2-8a").others.map((o) => o.name), ["g"]);
});

test("levels and paths of the statement", () => {
  assert.deepEqual(read("t2-12b").levels, [0, 2, -2]);
  assert.deepEqual(read("t3-22").paths.map((p) => [p.x, p.y]), [["t", "t"]]);
});

test("the point of a question about the inverse is not a point of the domain (t4-7c, t4-16b)", () => {
  for (const id of ["t4-7c", "t4-16b"]) assert.equal(read(id).a, null, id);
});

test("every function that is read evaluates somewhere", () => {
  for (const id of Object.keys(statements)) {
    const o = read(id);
    if (!o?.f) continue;
    const P = Object.fromEntries(Object.entries(o.params || {}).map(([k, v]) => [k, v.value]));
    const g = o.pieces ? Vis.piecewise(o.pieces, { vars: o.labels, params: P }) : Vis.fn(o.f, { vars: o.labels, params: P });
    let n = 0;
    for (let i = 0; i < 400; i++) if (Number.isFinite(g.f(-2 + 4 * ((i * 0.618) % 1), -2 + 4 * ((i * 0.382) % 1)))) n++;
    assert.ok(n > 0, id);
  }
});

test("LaTeX formulas become app syntax", () => {
  const t = (s, v) => Vis.latex.toExpr(s, v);
  assert.equal(t("\\dfrac{x^2y}{x^4+y^2}"), "x^2*y/(x^4+y^2)");
  assert.equal(t("e^{\\sqrt{|xy|}}"), "e^(sqrt(abs(x*y)))");
  assert.equal(t("\\sin^2(x)+\\cos xy"), "sin(x)^2+cos(x*y)");
  assert.equal(t("x\\left|y\\right|"), "x*abs(y)");
  assert.throws(() => t("f(x,y)"));
  assert.throws(() => t("\\int_0^x y\\,dt"));
});
