"use strict";

/* The citations of the course: «Definició 3», «Teoremes 4 i 5 del Tema 6», «teorema de Weierstrass», «exercici 5(b)». Wherever
   the course writes one it is a link: a look at it with the mouse or the keyboard shows what it says (the quick look, at
   the end), and pressing it opens it beside the work.

   indexaCites() and trobaCites() only read text, and the Node tests run them over the whole course. A page links what it
   has painted with linkCitations(node, tema), once ensureCites() is done. Shares el(), math(), api(), getTeoria(),
   getLlista(), theoryText(), theoryContent(), problemaCitat() and openTheory() with app.js. */

/* ---------- finding them ---------- */

const PARAULES_CITA = {
  definició: "Definició", teorema: "Teorema", proposició: "Proposició", lema: "Lema", "corol·lari": "Corol·lari",
  observació: "Observació", exemple: "Exemple", nota: "Nota", exercici: "Exercici", problema: "Problema",
};
const PLURALS_CITA = {
  definicions: "Definició", teoremes: "Teorema", proposicions: "Proposició", lemes: "Lema", "corol·laris": "Corol·lari",
  observacions: "Observació", exemples: "Exemple", exercicis: "Exercici", problemes: "Problema",
};
const NUM_CITA = String.raw`\d+(?:\.\d+)?[a-z]?(?![\p{L}\d])(?:\s?\((?:[a-z]|[ivx]+)\))*`;  // 12, 12(iv), 19.2, 10b
const paraules = (mots) => Object.keys(mots).join("|");
// Only a plural goes on to a second number: «el Teorema 17 i 3 punts» is one citation.
const CITA = new RegExp(String.raw`(?<![\p{L}\d])(?:(${paraules(PARAULES_CITA)})\s+(${NUM_CITA})|`
  + String.raw`(${paraules(PLURALS_CITA)})\s+(${NUM_CITA}(?:(?:,\s*|,?\s+[io]\s+)${NUM_CITA})*))`, "giu");
const TEMA_CITA = /\s*\((?:del\s+)?tema\s+(\d)\)|,?\s+(?:de\s+la\s+llista\s+(?:de\s+problemes\s+)?)?del\s+tema\s+(\d)/iuy;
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
  // The notes have exercises of their own; a «problema» is always of the collection.
  if (item || !["Exercici", "Problema"].includes(tipus)) return item;
  const ex = `t${tema}-${n}`;
  if (exercicis.has(ex + lletra)) return ex + lletra;
  return exercicis.has(`${ex}a`) ? ex : undefined;
}

function trobaCites(text, tema, index) {
  // [{ inici, fi, id, tipus, perNom }] in order, without overlaps. `tipus` is said of the numbers of a list, that do not carry it.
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
    .flatMap((n) => [...net.matchAll(n.re)].map((m) => ({ inici: m.index, fi: m.index + m[0].length, id: n.id, tipus: "", perNom: true })))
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

/* ---------- links ---------- */

let indexCites = null;  // once ensureCites() is done
let resultatReservat = null;  // the result that is the answer key of the work on screen: it is not a link

function ensureCites() {
  // Without the notes the citations stay as text, and the page works.
  return Promise.all([getTeoria(), getLlistes()]).then(([t, l]) => { indexCites ??= indexaCites(t, l); }).catch(() => {});
}

const EXERCICI = /^t(\d)-(\d+)([a-z]?)$/;

function nomExercici(id) {
  // An exercise as an entry of the notes: with what its card, its link and its row need. Without part, the whole problem.
  const [, tema, num, part] = EXERCICI.exec(id);
  const curt = `Exercici ${num}${part ? `(${part})` : ""}`;
  return { id, tema: Number(tema), curt, etiqueta: `${curt} (Tema ${tema})`, nom: "", href: `#/exercicis/tema-${tema}/${part ? id : `p${num}`}` };
}

const entradaCitada = (id) => indexCites?.items.get(id) || (EXERCICI.test(id) ? nomExercici(id) : null);

async function textCitat(it, sencer) {
  // What a citation shows: the statement and, `sencer`, also what goes with it (the proof, the way to the exercise).
  if (!it.href) {
    const item = await llegeixUnCop(`/api/teoria/${it.id}`);
    return sencer ? theoryContent(item) : theoryText(item.enunciat);
  }
  const { exercicis } = await getLlista(`tema-${it.tema}`);
  const parts = exercicis.filter((e) => e.id === it.id || e.id.replace(/[a-z]$/, "") === it.id);
  return [problemaCitat(parts), sencer ? el("a", { class: "theory-src", href: it.href, target: "_blank", text: "Obre l'exercici" }) : null].filter(Boolean);
}

const lectures = new Map();

function llegeixUnCop(path) {
  // What does not change while the page is open.
  if (!lectures.has(path)) {
    const lectura = api(path);
    lectures.set(path, lectura);
    lectura.catch(() => lectures.delete(path));  // the next time it is asked for again
  }
  return lectures.get(path);
}

function citesEnllacables(text, tema, propi) {
  // Without the result under review nor the text's own item («Com en el teorema 20», in the proof of 20).
  if (!indexCites) return [];
  return trobaCites(text, tema, indexCites).filter((c) => c.id !== resultatReservat && c.id !== propi);
}

function enllacCita(cita, text) {
  // The address is the PDF at its page, or the exercise: with Ctrl or the middle button it is an ordinary link.
  const it = entradaCitada(cita.id);
  return el("a", { class: "cita", "data-cita": cita.id, href: it.pdf || it.href, target: "_blank", rel: "noopener", draggable: "false",
    ...(cita.tipus ? { "aria-label": `${cita.tipus} ${text}` } : {}), text });
}

function citaMarcable(cita) {
  // In a text to be marked (errades.js), whose words go inside. With no address: a long press selects its words, as in the
  // rest of the text, instead of opening the browser's menu for links.
  const a = el("a", { class: "cita", "data-cita": cita.id, role: "link", tabindex: "0" });
  a.addEventListener("pointerdown", () => {
    // Taking the focus would undo a selection that starts on its first letter: the press goes to the paragraph.
    a.removeAttribute("tabindex");
    setTimeout(() => { a.tabIndex = 0; });
  });
  return a;
}

function linkCitations(node, tema, propi = null) {
  // The citations in what is painted under `node`, whose text is of the topic `tema` (and of the item or exercise `propi`).
  // Not in what the student wrote. A result called by its name is a link only the first time.
  if (!indexCites) return node;
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT, {
    acceptNode: (t) => t.parentElement?.closest(".katex, a, button, .note-student, .note-quote, .quiz-preview") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  });
  const texts = [];
  while (walker.nextNode()) texts.push(walker.currentNode);
  const dits = new Set([...node.querySelectorAll(".cita")].map((a) => a.dataset.cita));
  for (const t of texts) {
    const cites = citesEnllacables(t.data, tema, propi).filter((c) => !c.perNom || !dits.has(c.id));
    if (!cites.length) continue;
    for (const c of cites) dits.add(c.id);
    t.replaceWith(...trossosAmbCites(t.data, cites).map((x) => (x.cita ? enllacCita(x.cita, x.text) : x.text)));
  }
  return node;
}

function relinkCitations(root) {
  // The texts of the notes already on screen, after `resultatReservat` has changed: the links to it go back to text, and
  // what was text because of it becomes a link.
  for (const box of root.querySelectorAll("[data-cites]")) {
    for (const a of box.querySelectorAll(".cita")) if (a.dataset.cita === resultatReservat) a.replaceWith(a.textContent);
    box.normalize();
    linkCitations(box, Number(box.dataset.cites), box.dataset.propi);
  }
}

let obrint = 0;  // a citation of a text to be marked, waiting to see if a second click selects its word
document.addEventListener("click", (e) => {
  clearTimeout(obrint);
  const a = e.target.closest?.(".cita");
  if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  if (e.detail && !getSelection().isCollapsed) return;  // the end of a selection dragged over it
  const it = entradaCitada(a.dataset.cita);
  const obre = () => openTheory(it.etiqueta, [it]);
  if (!e.detail || a.hasAttribute("href")) return obre();
  if (e.detail === 1) obrint = setTimeout(obre, DOBLE_CLIC);
});
document.addEventListener("keydown", (e) => {
  // The ones without address (errades.js): Enter presses them too.
  if (e.key === "Enter" && !e.defaultPrevented && e.target.matches?.(".cita:not([href])")) e.target.click();
});

/* ---------- the quick look ---------- */

/* With the mouse on a citation (or on any [data-cita]), or on reaching it with Tab, its statement in a panel beside it. It
   waits a little, so that crossing a text opens nothing; the mouse can go into the panel; Esc, scrolling and pressing
   close it. On a touch screen there is none: a tap opens the result. */

const DOBLE_CLIC = 250;  // ms between the two clicks
const ULLADA_ESPERA = 350, ULLADA_GRACIA = 200;  // ms before it opens, and before it closes when the mouse leaves
// `de`: the citation it is about, on screen or on its way; `tanda` changes on closing: what was on its way is dropped.
const ullada = { node: null, de: null, rellotge: 0, tanda: 0 };

function miraCita(a, y = null) {
  clearTimeout(ullada.rellotge);
  if (a === ullada.de && ullada.node) return;
  ullada.rellotge = setTimeout(async () => {
    tancaUllada();
    ullada.de = a;
    const { tanda } = ullada;
    const it = entradaCitada(a.dataset.cita);
    let cos;
    try { cos = it && await textCitat(it, false); } catch { /* pressing it says what went wrong */ }
    if (ullada.tanda !== tanda) return;
    if (!cos || !a.isConnected) { ullada.de = null; return; }
    pintaUllada(a, it, cos, y);
  }, ULLADA_ESPERA);
}

function pintaUllada(a, it, cos, y) {
  const text = el("div", { class: "ullada-text course" }, ...cos);
  const node = el("div", { class: "ullada", id: "ullada", role: "tooltip", popover: "manual" },
    el("p", { class: "ullada-cap" }, el("span", { class: "theory-label", text: it.etiqueta }), it.nom ? math(el("span", { text: ` ${it.nom}` })) : null), text);
  // Inside the dialog, if the citation is in one: the rest of the page is inert.
  (a.closest("dialog") || document.body).append(node);
  node.showPopover?.();
  a.setAttribute("aria-describedby", "ullada");
  ullada.node = node;
  // Under the line of the text it is in (a citation may take two), or above it where there is more room.
  const files = [...a.getClientRects()];
  const fila = files.find((r) => y != null && y >= r.top && y <= r.bottom) || files[0];
  const { width } = node.getBoundingClientRect(), marge = 8;
  const avall = innerHeight - fila.bottom - 4 - marge, amunt = fila.top - 4 - marge;
  const sota = avall >= node.offsetHeight || avall > amunt;
  node.style.maxHeight = `${sota ? avall : amunt}px`;
  if (text.scrollHeight > text.clientHeight + 4) {
    text.classList.add("cut");
    node.append(el("p", { class: "ullada-peu", text: "Prem la citació per llegir-ho tot." }));
  }
  node.style.left = `${Math.max(marge, Math.min(fila.left, document.documentElement.clientWidth - width - marge))}px`;
  node.style.top = `${sota ? fila.bottom + 4 : fila.top - node.offsetHeight - 4}px`;
}

function tancaUllada() {
  clearTimeout(ullada.rellotge);
  ullada.node?.remove();
  ullada.de?.removeAttribute("aria-describedby");
  Object.assign(ullada, { node: null, de: null, tanda: ullada.tanda + 1 });
}

document.addEventListener("pointerover", (e) => {
  if (e.pointerType !== "mouse" || e.buttons) return;
  const a = e.target.closest?.("[data-cita]");
  if (a) return miraCita(a, e.clientY);
  clearTimeout(ullada.rellotge);
  if (ullada.node?.contains(e.target)) return;
  ullada.rellotge = setTimeout(tancaUllada, ullada.node ? ULLADA_GRACIA : 0);
});
document.addEventListener("keyup", (e) => { if (e.key === "Tab" && e.target.matches?.("[data-cita]")) miraCita(e.target); });
document.addEventListener("focusout", (e) => { if (e.target.matches?.("[data-cita]")) tancaUllada(); });
document.addEventListener("pointerdown", (e) => { if (!ullada.node?.contains(e.target)) tancaUllada(); });
document.addEventListener("scroll", (e) => { if (!ullada.node?.contains(e.target)) tancaUllada(); }, true);
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !ullada.node) return;
  e.preventDefault();  // it closes the look and nothing else
  e.stopPropagation();
  tancaUllada();
}, true);
window.addEventListener("hashchange", tancaUllada);
