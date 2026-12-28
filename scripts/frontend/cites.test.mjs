// The citations of frontend/cites.js: how they are recognised, and that every one written in the course leads somewhere.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import vm from "node:vm";
import { AVISOS, contingut, indexDelCurs } from "./contingut.mjs";

// Only what reads text is tested here: the listeners of the page go nowhere.
globalThis.document = globalThis.window = { addEventListener() {} };
vm.runInThisContext(fs.readFileSync(new URL("../../frontend/cites.js", import.meta.url), "utf8"), { filename: "cites.js" });
const { indexaCites, trobaCites, trossosAmbCites } = globalThis;

const index = indexaCites(...indexDelCurs());
// "text of the link>id", for each citation of the text.
const cites = (text, tema) => trobaCites(text, tema, index).map((c) => `${text.slice(c.inici, c.fi)}>${c.id}`);

test("a result by its number, of the topic at hand or of another one", () => {
  assert.deepEqual(cites("com la de la Definició 3 sempre", 6), ["Definició 3>T6.3"]);
  assert.deepEqual(cites("pel Teorema 17(d) del Tema 2, i la proposició 9 (Tema 3).", 1), ["Teorema 17(d) del Tema 2>T2.17", "proposició 9 (Tema 3)>T3.9"]);
  assert.deepEqual(cites("(Corol·lari 18(ii) del Tema 2)", 1), ["Corol·lari 18(ii) del Tema 2>T2.18"]);
  assert.deepEqual(cites("l'Observació 14 i d'Exemple 6.2 del Tema 4", 4), ["Observació 14>T4.14", "Exemple 6.2 del Tema 4>T4.6"]);
  assert.deepEqual(cites("Observació 19.1", 6), ["Observació 19.1>T6.19"]);
});

test("the topic of a citation may have been said before", () => {
  assert.deepEqual(cites("la Proposició 23 del Tema 5. La Proposició 23 només", 6), ["Proposició 23 del Tema 5>T5.23", "Proposició 23>T5.23"]);
  assert.deepEqual(cites("els criteris del tema 5 (teorema 33): si", 6), ["teorema 33>T5.33"]);
});

test("a plural cites each number, with the topic said at the end", () => {
  assert.deepEqual(cites("Les definicions 2 i 3 del Tema 6 de varietat", 1), ["definicions 2>T6.2", "3 del Tema 6>T6.3"]);
  assert.deepEqual(cites("Lemes 28, 29 i 30", 1), ["Lemes 28>T1.28", "29>T1.29", "30>T1.30"]);
  assert.deepEqual(cites("Proposicions 12(iv) i 13(iv) del Tema 1", 2), ["Proposicions 12(iv)>T1.12", "13(iv) del Tema 1>T1.13"]);
  assert.deepEqual(cites("el Teorema 17 i 3 punts", 2), ["Teorema 17>T2.17"]);
});

test("a result by its id or by its proper name, the name once and not beside its number", () => {
  assert.deepEqual(cites("el sentit de T6.3 i T1.12(iii)", 2), ["T6.3>T6.3", "T1.12(iii)>T1.12"]);
  assert.deepEqual(cites("Pel teorema de Weierstrass i un altre cop Weierstrass", 5), ["teorema de Weierstrass>T2.23"]);
  assert.deepEqual(cites("Pel Teorema 23 del Tema 2 (Weierstrass)", 5), ["Teorema 23 del Tema 2>T2.23"]);
  assert.deepEqual(cites("el teorema del valor mitjà en una variable", 3), []);
  assert.deepEqual(cites("la fórmula de Taylor", 3), []);
  assert.deepEqual(cites("la fórmula de Taylor", 6), ["fórmula de Taylor>T5.14"]);
  assert.deepEqual(cites("pel teorema del rang, la dimensió del nucli", 6), []);  // the one of linear algebra
});

test("an exercise of the collection, whole or one part", () => {
  assert.deepEqual(cites("és l'exercici 5(b) del Tema 1", 2), ["exercici 5(b) del Tema 1>t1-5b"]);
  assert.deepEqual(cites("(problema 10b)", 1), ["problema 10b>t1-10b"]);
  assert.deepEqual(cites("l'exercici 5(b) de la llista de problemes del tema 1 es demostra", 4), ["exercici 5(b) de la llista de problemes del tema 1>t1-5b"]);
  // The notes of Tema 3 have an «Exercici 4» too; a «problema» is never of the notes.
  assert.deepEqual(cites("l'exercici 4 i el problema 4", 3), ["exercici 4>T3.4", "problema 4>t3-4"]);
  assert.deepEqual(cites("com al problema 6 del tema 2 i al problema 1", 2), ["problema 6 del tema 2>t2-6", "problema 1>t2-1"]);
});

test("what is not a citation, or has nowhere to go, stays as text", () => {
  assert.deepEqual(cites("el Teorema 999, un teorema i 3 exemples", 1), []);
  assert.deepEqual(cites("Teorema 18 del Tema 6", 6), []);  // T6.18 is not a theorem: the kind must match
  assert.deepEqual(cites("sigui $Teorema 17$ i teorema $n$ 17", 2), []);
});

test("cutting a text at its citations keeps every character", () => {
  const text = "(Definició 3), i les definicions 2 i 3.";
  const trossos = trossosAmbCites(text, trobaCites(text, 6, index));
  assert.equal(trossos.map((t) => t.text).join(""), text);
  assert.ok(trossos.every((t) => text.startsWith(t.text, t.inici)));  // the offsets a mark of errades.js is sent with
  assert.deepEqual(trossos.filter((t) => t.cita).map((t) => t.text), ["Definició 3", "definicions 2", "3"]);
});

test("the result under review and the text's own item are not links", () => {
  const amb = (reservat, propi) => vm.runInThisContext(`(index, text, propi, reservat) => {
    indexCites = index; resultatReservat = reservat;
    return citesEnllacables(text, 6, propi).map((c) => c.id);
  }`)(index, "les definicions 2, 3 i 5", propi, reservat);
  assert.deepEqual(amb(null, null), ["T6.2", "T6.3", "T6.5"]);
  assert.deepEqual(amb("T6.3", "T6.5"), ["T6.2"]);
});

// Every exercise the course cites, read one by one: «text>id», the topic of the text before it.
const EXERCICIS_CITATS = JSON.parse(fs.readFileSync(new URL("fixtures/exercicis-citats.json", import.meta.url), "utf8"));

test("the exercises cited lead to the ones that were read", () => {
  const trobats = new Set();
  for (const { text, tema } of contingut()) {
    for (const c of trobaCites(text, tema, index)) if (/^t\d-/.test(c.id)) trobats.add(`${tema} ${text.slice(c.inici, c.fi).replace(/\s+/g, " ")}>${c.id}`);
  }
  assert.deepEqual([...trobats].sort(), EXERCICIS_CITATS);
});

// Anything that looks like a citation: wider than what cites.js reads.
const SEMBLA = /(?<!\p{L})(definici(ó|ons)|teorem(a|es)|proposici(ó|ons)|lem(a|es)|corol[·.]?l?aris?|observaci(ó|ons)|exemples?|exercicis?|problem(a|es)|resultats?)\s+\(?\d[^\s]*|(?<![\p{L}\d.])T\d\.x?\d+/giu;

test("every citation of the course leads to its result, but the ones explained", (t) => {
  let bones = 0;
  const perdudes = new Map();
  for (const { fitxer, text, tema } of contingut()) {
    const trobades = trobaCites(text, tema, index);
    bones += trobades.length;
    const net = text.replace(/\$\$[\s\S]*?\$\$|\$[^$]*\$/g, (f) => "\0".repeat(f.length));
    for (const m of net.matchAll(SEMBLA)) {
      if (trobades.some((c) => c.inici < m.index + m[0].length && c.fi > m.index)) continue;
      const que = net.slice(m.index, m.index + 34).replace(/\s+/g, " ").replace(/\0+/g, "$…$");
      if (!AVISOS.some(([re]) => re.test(que))) perdudes.set(`${fitxer}: ${que}`, tema);
    }
  }
  t.diagnostic(`${bones} citations lead somewhere; ${perdudes.size} do not`);
  assert.deepEqual([...perdudes.keys()], []);
  assert.ok(bones > 900);
});
