"use strict";

/* The citations of the course: «Definició 3», «Teoremes 4 i 5 del Tema 6», «teorema de Weierstrass», «exercici 5(b)». Wherever
   the course writes one it is a link: a look at it with the mouse or the keyboard shows what it says (the quick look, at
   the end), and pressing it opens it beside the work.

   indexaCites() and trobaCites() only read text, and the Node tests run them over the whole course. A page links what it
   has painted with linkCitations(node, tema), once ensureCites() is done. Shares el(), math(), api(), theoryText(),
   statement(), openTheory() and the lists with app.js. */

/* ---------- finding them ---------- */

const PARAULES_CITA = {
  definició: "Definició", teorema: "Teorema", proposició: "Proposició", lema: "Lema", "corol·lari": "Corol·lari",
  observació: "Observació", exemple: "Exemple", nota: "Nota", exercici: "Exercici", problema: "Exercici",
};
const PLURALS_CITA = {
  definicions: "Definició", teoremes: "Teorema", proposicions: "Proposició", lemes: "Lema", "corol·laris": "Corol·lari",
  observacions: "Observació", exemples: "Exemple", exercicis: "Exercici", problemes: "Exercici",
};
const NUM_CITA = String.raw`\d+(?:\.\d+)?[a-z]?(?![\p{L}\d])(?:\s?\((?:[a-z]|[ivx]+)\))*`;  // 12, 12(iv), 19.2, 10b
const paraules = (mots) => Object.keys(mots).join("|");
// Only a plural goes on to a second number: «el Teorema 17 i 3 punts» is one citation.
const CITA = new RegExp(String.raw`(?<![\p{L}\d])(?:(${paraules(PARAULES_CITA)})\s+(${NUM_CITA})|`
  + String.raw`(${paraules(PLURALS_CITA)})\s+(${NUM_CITA}(?:(?:,\s*|,?\s+[io]\s+)${NUM_CITA})*))`, "giu");
const TEMA_CITA = /\s*\((?:del\s+)?tema\s+(\d)\)|,?\s+del\s+tema\s+(\d)/iuy;
const ID_CITA = /(?<![\p{L}\d.])T\d\.x?\d+(?:\((?:[a-z]|[ivx]+)\))*/gu;

function indexaCites({ temes, noms }, llistes) {
  // Where each way of citing leads: { clau: "Teorema 12|3" -> id, items: id -> entry of the notes, exercicis, noms }.
  const items = new Map(temes.flatMap((t) => t.items).map((it) => [it.id, it]));
  const clau = new Map(), numero = new Map();
  const TIPUS = { definicio: "Definició", teorema: "Teorema", proposicio: "Proposició", lema: "Lema", corollari: "Corol·lari",
    observacio: "Observació", exemple: "Exemple", exercici: "Exercici", nota: "Nota" };
  for (const it of items.values()) {
    if (it.num == null) continue;
    clau.set(`${TIPUS[it.tipus]} ${it.num}|${it.tema}`, it.id);
    numero.set(`${it.num}|${it.tema}`, it.id);
  }
  return { items, clau, numero, exercicis: new Set(llistes.flatMap((l) => l.exercicis)),
    // A name belongs to the course from the topic of `des_de` on. Those without id are longer names of something else.
    noms: noms.map((n) => ({ id: n.id, tema: Number(n.des_de?.[1] || 1), re: new RegExp(String.raw`(?<![\p{L}\d])(?:${n.text.join("|")})(?![\p{L}\d])`, "giu") })) };
}

function destiCita(tipus, num, tema, { clau, numero, exercicis }) {
  const [, n, sub, lletra] = /^(\d+)(\.\d+)?\s*\(?([a-z]?)/i.exec(num);
  // The kind must match («Teorema 17» is not «Proposició 17»), except in «Observació 19.2», the second one of item 19.
  const item = sub ? numero.get(`${n}|${tema}`) : clau.get(`${tipus} ${n}|${tema}`);
  if (item || tipus !== "Exercici") return item;
  const ex = `t${tema}-${n}`;
  if (exercicis.has(ex + lletra)) return ex + lletra;
  return exercicis.has(`${ex}a`) ? ex : undefined;
}

function trobaCites(text, tema, index) {
  // [{ inici, fi, id, tipus }] in order, without overlaps. `tipus` is said of the numbers of a list, that do not carry it.
  // A citation without topic is of `tema`. Formulas are not read.
  const net = text.replace(/\$\$[\s\S]*?\$\$|\$[^$]*\$|\\\([\s\S]*?\\\)/g, (f) => "\0".repeat(f.length));
  const cites = [];
  const dits = new Map();  // «la Proposició 23 del Tema 5… La Proposició 23»: the second one is of the same topic
  for (const m of net.matchAll(CITA)) {
    const plural = !!m[3], nums = m[4] || m[2];
    const tipus = plural ? PLURALS_CITA[m[3].toLowerCase()] : PARAULES_CITA[m[1].toLowerCase()];
    const final = m.index + m[0].length;
    TEMA_CITA.lastIndex = final;
    const delTema = TEMA_CITA.exec(net);
    const dit = delTema?.[1] || delTema?.[2] || /tema (\d) \($/i.exec(net.slice(0, m.index))?.[1];  // «del tema 5 (teorema 33)»
    const trossos = [...nums.matchAll(new RegExp(NUM_CITA, "giu"))];
    trossos.forEach((t, k) => {
      const inici = final - nums.length + t.index;
      const nom = `${tipus} ${parseInt(t[0], 10)}`;
      if (dit) dits.set(nom, Number(dit));
      const id = destiCita(tipus, t[0], dits.get(nom) || tema, index);
      if (id) {
        cites.push({ inici: k ? inici : m.index, fi: delTema && k === trossos.length - 1 ? final + delTema[0].length : inici + t[0].length,
          id, tipus: k ? tipus : "" });
      }
    });
  }
  for (const m of net.matchAll(ID_CITA)) {
    const id = m[0].split("(")[0];
    if (index.items.has(id)) cites.push({ inici: m.index, fi: m.index + m[0].length, id, tipus: "" });
  }
  // By name: the longest one counts, and only the first time, if the text does not cite its number too.
  const noms = index.noms.filter((n) => n.tema <= tema)
    .flatMap((n) => [...net.matchAll(n.re)].map((m) => ({ inici: m.index, fi: m.index + m[0].length, id: n.id, tipus: "" })))
    .sort((a, b) => (b.fi - b.inici) - (a.fi - a.inici) || a.inici - b.inici);
  const lliure = (x, l) => l.every((c) => x.fi <= c.inici || c.fi <= x.inici);
  const llargs = noms.reduce((l, n) => (lliure(n, l) ? [...l, n] : l), []).sort((a, b) => a.inici - b.inici);
  for (const n of llargs) if (n.id && lliure(n, cites) && !cites.some((c) => c.id === n.id)) cites.push(n);
  return cites.sort((a, b) => a.inici - b.inici);
}

function trossosAmbCites(text, cites) {
  // The text cut at its citations: [{ text, inici, cita }], `cita` null between them.
  const trossos = [];
  let fins = 0;
  for (const c of [...cites, { inici: text.length, fi: text.length }]) {
    if (c.inici > fins) trossos.push({ text: text.slice(fins, c.inici), inici: fins, cita: null });
    if (c.fi > c.inici) trossos.push({ text: text.slice(c.inici, c.fi), inici: c.inici, cita: c });
    fins = c.fi;
  }
  return trossos;
}
