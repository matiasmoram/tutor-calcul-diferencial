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
const node = (cls = []) => {
  const classes = new Set(cls);
  return { textContent: "", hidden: false, dataset: {}, attrs: {}, kids: ["old"], classes,
    classList: { add: (c) => classes.add(c), contains: (c) => classes.has(c), toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) },
    replaceChildren(...kids) { this.kids = kids; }, querySelector: () => null, setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; } };
};

function page() {
  // Just enough of a page: the bar, one property, and what the code asks for by selector.
  const nodes = {}, word = node(), result = node(), prop = node(["wrong"]);
  prop.querySelector = (s) => ({ ".ce-estat": word, ".ce-resultat": result })[s];
  globalThis.$ = (s) => (nodes[s] ??= node());
  Object.assign($("#view-contraexemples"), { className: "page", querySelectorAll: (s) => (s === ".ce-prop" ? [prop] : []), querySelector: () => null });
  Object.assign(CE, { reptes: [{ id: "x" }], repte: { id: "x", propietats: [{ id: "p", certificat: "camins" }] }, entrada: { funcio: "xy", valor: "0", certificats: {} }, resultat: null, enviant: null, plot: null, dock: null });
  return { nodes, word, result, prop, status: $("#ce-status") };
}

test("any edit withdraws everything the check said", () => {
  const { nodes, word, result, prop, status } = page();
  CE.resultat = { superat: true, veredictes: [{}] };
  globalThis.ceCanvi();
  assert.equal(CE.resultat, null);
  for (const n of [word, result, nodes["#ce-invalida"], nodes["#ce-resum"], nodes["#ce-exemple"]]) assert.deepEqual(n.kids, []);
  assert.ok(!prop.classes.has("wrong") && nodes["#ce-seguent"].hidden);
  assert.ok(nodes["#ce-comprova"].classes.has("primary"));  // checking is the next step again
  assert.match(status.textContent, /torna a comprovar/);
});

test("the next challenge is one that is not passed, best if its solution has not been on screen", () => {
  page();
  CE.reptes = ["w", "x", "y", "z"].map((id) => ({ id }));
  const passats = new Set(), vistos = new Set(["y"]);
  globalThis.acabat = (clau) => passats.has(clau);
  globalThis.pasFet = ({ id }) => vistos.has(id);
  const seguent = () => globalThis.ceSeguentRepte()?.id;
  assert.equal(seguent(), "z");
  passats.add("ce:z").add("ce:w");
  assert.equal(seguent(), "y");  // the only one left
  passats.add("ce:y");
  assert.equal(seguent(), undefined);
});

test("a check that arrives once the student has left is not shown, but a pass counts", async () => {
  page();
  let answer;
  const passed = [];
  globalThis.api = () => new Promise((resolve) => { answer = resolve; });
  globalThis.desaAcabat = (id) => passed.push(id);
  globalThis.document = { querySelector: () => null };  // no list on screen
  const checking = globalThis.ceComprova();
  globalThis.ceTanca();
  answer({ superat: true, veredictes: [{}] });
  await checking;
  assert.equal(CE.resultat, null);
  assert.deepEqual(passed, ["ce:x"]);
});

test("the path taken from the plot can be edited afterwards", () => {
  page();
  const typed = globalThis.ceCert("p").camins[0];  // what the fields write on
  globalThis.matchMedia = () => ({ matches: false });
  const fields = [node(), node()].map((n) => Object.assign(n, { focus() {}, dispatchEvent() {} }));
  const $page = globalThis.$;
  globalThis.$ = (s) => (s.includes("data-cami") ? { querySelectorAll: () => fields } : $page(s));
  CE.plot = { path: () => ({ x: "t", y: "2*t" }), set() {} };
  globalThis.ceUsaCami();
  typed.y = "t^2";
  assert.equal(globalThis.cePayload().certificats.p.camins[0].y, "t**2");
  CE.plot = null;
});

test("a draft that is not an answer is ignored, one that lacks something is completed", () => {
  const store = {};
  globalThis.sessionStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
  for (const bad of ["{", "{}", "1", '{"funcio":null,"valor":"0"}', '{"funcio":"x"}']) {
    store["ce:x"] = bad;
    assert.equal(globalThis.ceLoadDraft("x"), null, bad);
  }
  store["ce:x"] = '{"funcio":"x","valor":"0","certificats":{"p":{"fita":"r","camins":[{"x":"t"}]}}}';
  const { p } = globalThis.ceLoadDraft("x").certificats;
  assert.deepEqual([p.fita, p.camins.length, p.camins[0].x, p.camins[0].y, p.direccio.u], ["r", 2, "t", "", ""]);
});

test("the status names what is missing", () => {
  const v = (...e) => ({ superat: false, veredictes: e.map((estat) => ({ estat })) });
  assert.equal(globalThis.ceEstat(v("ok", "falla")), "Encara no: falta la 2");
  assert.equal(globalThis.ceEstat(v("falla", "ok", "indeterminat")), "Encara no: falten la 1 i la 3");
});

test("a verdict that arrives after an edit is not shown", async () => {
  const { status } = page();
  let answer;
  globalThis.api = () => new Promise((resolve) => { answer = resolve; });
  const checking = globalThis.ceComprova();
  CE.entrada.funcio = "x";
  globalThis.ceCanvi();
  answer({ superat: true, veredictes: [{}] });
  await checking;
  assert.equal(CE.resultat, null);
  assert.match(status.textContent, /torna a comprovar/);
});
