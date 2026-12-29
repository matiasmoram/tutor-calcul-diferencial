// Node tests of the words and addresses of frontend/connexions.js.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

globalThis.document = globalThis.window = { addEventListener() {} };
for (const f of ["cites.js", "connexions.js"]) {
  vm.runInThisContext(fs.readFileSync(new URL(`../../frontend/${f}`, import.meta.url), "utf8"), { filename: f });
}
const { ambArticle, motiuDelPas, adrecaDe, triaPassos } = globalThis;

test("a result is named with its article", () => {
  assert.deepEqual(["Teorema 6 (Tema 5)", "Definició 3 (Tema 6)", "Observació 14 (Tema 4)", "Exemple 5 (Tema 5)"].map(ambArticle),
    ["el Teorema 6", "la Definició 3", "l'Observació 14", "l'Exemple 5"]);
});

test("a step says why, in words of the subject", () => {
  const teorema = { etiqueta: "Teorema 6 (Tema 5)", tipus: "teorema" }, definicio = { etiqueta: "Definició 14 (Tema 2)", tipus: "definicio" };
  const pas = (activitat, motiu, it) => motiuDelPas({ activitat, motiu }, it);
  assert.equal(pas("contraexemples", "ha_fallat", teorema), "Has ensopegat amb el Teorema 6: construeix una funció que n'ensenya els límits.");
  assert.equal(pas("ordena", "mateix_resultat", teorema), "També és sobre el Teorema 6: refés-ne la demostració.");
  assert.equal(pas("contraexemples", "mateix_resultat", definicio), "També és sobre la Definició 14.");
  assert.equal(pas("exercicis", "mateix_resultat", teorema), "Per fer servir el Teorema 6 en un problema.");
  assert.equal(pas("exercicis", "seguent"), "El següent de la llista.");
  const primer = { activitat: "errades", motiu: "mateix_resultat", resultat: "T5.6" };
  assert.equal(motiuDelPas({ ...primer, activitat: "ordena" }, teorema, primer), "Refés-ne la demostració.");
});

test("two ways on at most, to different activities, and none that is done", () => {
  const p = (activitat, id) => ({ activitat, id });
  const passos = [p("errades", "T5.6"), p("contraexemples", "a"), p("contraexemples", "b"), p("ordena", "x"), p("exercicis", "tema-5")];
  const tria = (...fets) => triaPassos(passos, (x) => fets.includes(x.id)).map((x) => x.id);
  assert.deepEqual(tria(), ["T5.6", "a"]);
  assert.deepEqual(tria("T5.6", "a"), ["b", "x"]);
  assert.deepEqual(tria("T5.6", "a", "b", "x"), ["tema-5"]);
  assert.deepEqual(tria("T5.6", "a", "b", "x", "tema-5"), []);
});

test("each activity has its address", () => {
  assert.equal(adrecaDe("errades", "T5.6"), "#/errades/teoria/T5.6");
  assert.equal(adrecaDe("errades", "t2-4c"), "#/errades/tema-2/t2-4c");
  assert.equal(adrecaDe("exercicis", "t2-4c"), "#/exercicis/tema-2/t2-4c");
  assert.equal(adrecaDe("exercicis", "tema-5"), "#/exercicis/tema-5");
  assert.equal(adrecaDe("ordena", "weierstrass"), "#/ordena/weierstrass");
});
