// Node tests of how Contraexemples reads what a student types (no DOM):  node --test scripts/frontend
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

globalThis.window ??= { addEventListener() {} };
for (const name of ["visual-core.js", "visual-latex.js", "contraexemples.js"]) {
  vm.runInThisContext(fs.readFileSync(new URL(`../../frontend/${name}`, import.meta.url), "utf8"), { filename: name });
}
const { ceSympy, ceNumero } = globalThis;
const f = (s, vars = ["x", "y"]) => ceSympy(s, vars, "La funció", "funcio");

test("the ways of writing a function on a phone, or copied from LaTeX", () => {
  for (const [typed, sent] of [
    ["x²y/(x⁴+y²)", "x**2*y/(x**4+y**2)"], ["X^2Y/(X^4+Y^2)", "x**2*y/(x**4+y**2)"], ["f(x,y) = xy/(x²+y²).", "x*y/(x**2+y**2)"],
    ["$\\frac{x^2y}{x^4+y^2}$", "x**2*y/(x**4+y**2)"], ["f(x,y)=\\dfrac{xy}{\\sqrt{x^2+y^2}}", "x*y/sqrt(x**2+y**2)"],
    ["f\\left(x,y\\right)=\\sqrt[3]{xy}", "(x*y)**(1/3)"], ["\\left|x\\right|+y^{2}", "Abs(x)+y**2"], ["{xy}/{x²+y²}", "x*y/(x**2+y**2)"],
    ["(x²+y²)sin(1/√(x²+y²))\u200B", "(x**2+y**2)*sin(1/sqrt(x**2+y**2))"], ["√|xy|", "sqrt(Abs(x*y))"], ["x·signe(y)", "x*sign(y)"],
    ["Max(x,y)", "Max(x,y)"], ["MAX(X,Y)", "Max(x,y)"], ["x cot(y)", "x*(cos(y)/sin(y))"], ["sec x", "1/cos(x)"], ["2,5x", "2.5*x"],
  ]) assert.equal(f(typed), sent, typed);
});

test("paths, bounds and constants", () => {
  assert.equal(f("x(t) = t²", ["t"]), "t**2");
  assert.equal(f("T", ["t"]), "t");
  assert.equal(f("G(r)=2R|ln R|", ["r"]), "2*r*Abs(log(r))");
  assert.throws(() => f("", ["t"]), /Escriu una fórmula/);
  assert.ok(Math.abs(ceNumero("1/√2") - Math.SQRT1_2) < 1e-15);
  assert.equal(ceNumero("x"), null);
});

test("an error says what to change, and in which field", () => {
  for (const [typed, message] of [
    ["", /Escriu una fórmula/], ["r^2", /√\(x²\+y²\)/], ["1e-3x", /10\^\(-3\)/], ["xy si x>0", /sense igualtats ni condicions/], ["x^2+y^2=1", /sense igualtats/],
    ["(x+y", /Falta un parèntesi/], ["xyz", /«z» no és cap variable/], ["\\begin{cases} x \\end{cases}", /LaTeX no s'entén/], ["(x+y)^2".repeat(60), /massa llarga/],
  ]) {
    assert.throws(() => f(typed), (e) => { assert.match(e.message, message); assert.equal(e.camp, "funcio"); return true; }, typed);
  }
});

test("where a number goes, a variable is refused with a whole sentence", () => {
  assert.throws(() => f("x", []), (e) => { assert.match(e.message, /«x» no és cap variable\. Aquí hi va un nombre\.$/); return true; });
});

test("a blank path is sent blank, so that the server numbers the paths as the form does", () => {
  const blank = { x: "", y: "" };
  Object.assign(vm.runInThisContext("CE"), {
    repte: { id: "x", propietats: [{ id: "discontinua", certificat: "camins" }, { id: "no_diferenciable", certificat: "camins_opcionals" }] },
    entrada: { funcio: "x", valor: "0", certificats: { discontinua: { camins: [blank, { x: "t", y: "t²" }] }, no_diferenciable: { camins: [blank, blank] } } },
  });
  const { certificats } = globalThis.cePayload();
  assert.deepEqual({ ...certificats.discontinua.camins }, { 0: blank, 1: { x: "t", y: "t**2" } });
  assert.deepEqual(Object.keys(certificats.no_diferenciable), []);
});

/* ---------- a verdict is about the text that was sent ---------- */

const CE = vm.runInThisContext("CE");
const node = () => ({ textContent: "", disabled: false, removed: false, remove() { this.removed = true; }, classes: new Set(), get classList() { return { add: (c) => this.classes.add(c), remove: (...cs) => cs.forEach((c) => this.classes.delete(c)) }; } });

function page() {
  // Just enough of a page: the bar, one verdict, and what the code asks for by selector.
  const status = node(), verdict = node(), word = node(), button = node(), next = node();
  const found = (s) => [[".ce-verdict", verdict], [".ce-paraula", word]].filter(([c]) => s.includes(c)).map(([, n]) => n);
  const root = { querySelectorAll: found, querySelector: () => null };
  globalThis.$ = (s) => ({ "#ce-status": status, "#ce-comprova": button, "#ce-seguent": next, "#view-contraexemples": root })[s] ?? node();
  Object.assign(CE, { repte: { id: "x", propietats: [] }, entrada: { funcio: "xy", valor: "0", certificats: {} }, resultat: null, enviant: null, plot: null });
  return { status, verdict, word, button, next };
}

test("any edit withdraws the verdict", () => {
  const { status, verdict, word, button, next } = page();
  CE.resultat = { superat: true, veredictes: [] };
  globalThis.ceCanvi();
  assert.equal(CE.resultat, null);
  assert.ok(verdict.removed && word.removed && next.removed);
  assert.ok(button.classes.has("primary"));  // checking is the next step again
  assert.match(status.textContent, /torna a comprovar/);
});

test("a verdict that arrives after an edit is not shown", async () => {
  const { status } = page();
  let answer;
  globalThis.api = () => new Promise((resolve) => { answer = resolve; });
  const checking = globalThis.ceComprova();
  CE.entrada.funcio = "x";
  globalThis.ceCanvi();
  answer({ superat: true, veredictes: [] });
  await checking;
  assert.equal(CE.resultat, null);
  assert.match(status.textContent, /torna a comprovar/);
});
