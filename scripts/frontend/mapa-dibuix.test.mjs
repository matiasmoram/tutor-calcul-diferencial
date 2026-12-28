// Node tests of the layout of the course map (frontend/mapa-dibuix.js).
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

vm.runInThisContext(fs.readFileSync(new URL("../../frontend/mapa-dibuix.js", import.meta.url), "utf8"), { filename: "mapa-dibuix.js" });
const { grafMapa, cadena, disposaMapa, camiMapa, etiquetesMapa, marcaPropera, marcaVeina } = globalThis;

const item = (id, tipus = "teorema", seccio = "1.1", num = 1) => ({ id, tipus, seccio, num });
const TEMES = [
  { tema: 1, items: [item("A", "definicio"), item("x", "exemple"), item("B"), item("C", "teorema", "1.2"), item("t", "text", "1.2", null)] },
  { tema: 2, items: [item("D"), item("E")] },
];
const PES = { A: 9 };
const pla = (ample) => disposaMapa(TEMES, (id) => PES[id] || 0, ample);

test("the graph goes both ways, and tells the citations and the proposals apart", () => {
  const g = grafMapa({ cita: { C: ["B"] }, usa: { B: ["A"], C: ["A"] }, proposada: { D: ["C"] } });
  assert.deepEqual(g.necessita, { C: ["B", "A"], B: ["A"], D: ["C"] });
  assert.deepEqual(g.serveix, { B: ["C"], A: ["B", "C"], C: ["D"] });
  assert.deepEqual(g.cites, [["C", "B"]]);
  assert.deepEqual([...g.proposades], ["D C"]);
  assert.deepEqual([...cadena(g.necessita, "D")].sort(), ["A", "B", "C"]);
  assert.deepEqual([...cadena(g.serveix, "D")], []);
});

test("a chain with a cycle ends, and does not have its start", () => {
  assert.deepEqual([...cadena({ A: ["B"], B: ["A"] }, "A")], ["B"]);
});

test("the notes run from left to right, a line per topic, inside the drawing and always the same", () => {
  for (const ample of [326, 700, 1000]) {
    const p = pla(ample);
    assert.deepEqual(p, pla(ample));
    for (const { tema, items } of TEMES) {
      const fila = p.marques.filter((m) => m.tema === tema);
      assert.deepEqual(fila.map((m) => m.id), items.map((it) => it.id));
      assert.ok(fila.every((m, i) => !i || m.x > fila[i - 1].x));
      assert.ok(fila.every((m) => m.x - m.r > 0 && m.x + m.r < ample && m.y === fila[0].y));
    }
    assert.ok(p.alt > p.linies.at(-1).y);
  }
});

test("a mark for definitions and proved results, as big as what rests on it; a tick for the rest", () => {
  const { marques } = pla(1000);
  const m = Object.fromEntries(marques.map((x) => [x.id, x]));
  assert.deepEqual(marques.filter((x) => x.marca).map((x) => x.id), ["A", "B", "C", "D", "E"]);
  assert.ok(m.A.r > m.B.r && m.x.r === 0);
  assert.ok(m.A.definicio && !m.B.definicio);
});

test("an arc stays over its line, and a curve joins two lines", () => {
  const { marques: [a, , b, , , d], pas } = pla(1000);
  const ys = (cami) => [...cami.matchAll(/[ MC](-?[\d.]+) (-?[\d.]+)/g)].map((m) => Number(m[2]));
  assert.ok(ys(camiMapa(b, a, pas)).slice(1, 3).every((y) => y < a.y && y > a.y - pas));
  assert.deepEqual([ys(camiMapa(d, a, pas))[0], ys(camiMapa(d, a, pas)).at(-1)], [d.y, a.y]);
});

test("names never overlap nor leave the drawing, and the first one always has its place", () => {
  const p = { ...pla(1000), ample: 1000 };
  const ordre = p.marques.filter((m) => m.marca);
  const noms = etiquetesMapa(ordre, (id) => `Teorema ${id}`, () => 260, p);
  assert.equal(noms[0].id, ordre[0].id);
  for (const [i, a] of noms.entries()) {
    assert.ok(a.x >= p.vora && a.x + 260 <= 1000);
    for (const b of noms.slice(i + 1)) assert.ok(Math.abs(a.x - b.x) >= 260 || Math.abs(a.y - b.y) >= 15, `${a.id} ${b.id}`);
  }
});

test("a name wider than the drawing is cut", () => {
  const p = { ...pla(300), ample: 300, vora: 0 };
  const [nom] = etiquetesMapa(p.marques.filter((m) => m.marca), () => "Derivades direccionals i jacobiana", (t) => t.length * 10, p);
  assert.ok(nom.text.length <= 30 && nom.text.endsWith("…") && nom.text.startsWith("Derivades direccionals"));
});

test("a click takes the nearest mark within reach, never a tick", () => {
  const { marques } = pla(1000);
  const b = marques.find((m) => m.id === "B"), tic = marques.find((m) => m.id === "x");
  assert.equal(marcaPropera(marques, b.x + 6, b.y - 6, 24).id, "B");
  assert.equal(marcaPropera(marques, tic.x, tic.y, 5), null);
});

test("the arrows go along the line and to the nearest mark of the next one", () => {
  const { marques } = pla(1000);
  const va = (id, tecla) => marcaVeina(marques, id, tecla).id;
  assert.equal(va("A", "ArrowRight"), "B");
  assert.equal(va("A", "ArrowLeft"), "A");
  assert.equal(va("C", "ArrowRight"), "D");
  assert.equal(va("A", "ArrowDown"), "D");
  assert.equal(va("E", "ArrowUp"), "C");
  assert.equal(va("E", "ArrowDown"), "E");
  assert.deepEqual([va("B", "Home"), va("B", "End")], ["A", "C"]);
});
