"use strict";

/* "Troba l'error": a document with hidden errors. Two activities share this view:
   - problema: a worked solution of an exercise ("Resolucions");
   - teoria: a result of the notes (statement + proof) with errors in the statement and in the proof ("Teoremes").
   And two layouts (`format`):
   - sencer: the whole document at once; the student highlights spans, comments why they're wrong, and submits once;
   - per_parts ("Pas a pas"): the document split into parts, some of them with exactly one error each. The student
     reviews one flawed part at a time (earlier parts shown correct, later ones only by title), submits it and sees
     its correction before moving on.
   The page is a workspace: the sheet (the document), the desk (the notes, each beside its paragraph; under 900 px,
   under it) and a bar at the bottom. Shares el(), math(), tex(), api(), statement(), crumbs(), show(), workspace(),
   numeros(), indexTema(), theoryCard() and the difficulty helpers with app.js. The pieces at the beginning (segments,
   icona, verdicte, nota100, compta, fila, titolTema, generant) are also for the other activity pages. */

/* ---------- Pieces shared by the activity pages ---------- */

const compta = (n, un, molts) => `${n} ${n === 1 ? un : molts}`;

function segments({ label, options, actual, cls = "", ocupat = () => false, onPick, auto = false, buida = false }) {
  // One choice among a few, as radios: options are [{ id, label, sub, title, disabled }]. The arrow keys move the focus;
  // with `auto` they also choose (only where choosing loads nothing). `buida`: choosing the current one clears it.
  const wrap = el("div", { class: `seg ${cls}`.trim(), role: "radiogroup", "aria-label": label });
  let sel = actual;
  const botons = options.map((o) => {
    const b = el("button", { type: "button", role: "radio", "data-id": o.id,
      ...(o.title ? { title: o.title } : {}), ...(o.disabled ? { "aria-disabled": "true" } : {}) },
    el("span", {}, o.label, o.sub ? el("small", { class: "seg-sub", text: ` ${o.sub}` }) : null));
    b.addEventListener("click", () => {
      if (o.disabled || ocupat() || (o.id === sel && !buida)) return;
      sel = o.id === sel ? "" : o.id;
      pinta();
      onPick(sel);
    });
    return b;
  });
  function pinta() {
    const i = Math.max(0, options.findIndex((o) => o.id === sel));
    botons.forEach((b, k) => {
      b.setAttribute("aria-checked", String(options[k].id === sel));
      b.tabIndex = k === i ? 0 : -1;
    });
  }
  wrap.addEventListener("keydown", (e) => {
    const i = botons.indexOf(document.activeElement);
    const pas = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (i < 0 || !pas) return;
    e.preventDefault();
    const b = botons[(i + pas + botons.length) % botons.length];
    b.focus();
    if (auto && b.getAttribute("aria-checked") !== "true") b.click();
  });
  pinta();
  wrap.append(...botons);
  return wrap;
}

function opcionsDificultat(disp, sub) {
  // `disp` counts what is ready per difficulty: with nothing ready, only who may generate can choose it.
  return DIFICULTATS.map((d) => ({ id: d.id, label: d.label, sub: sub(d),
    title: disp[d.id] ? "" : "Encara no n'hi ha cap", disabled: !disp[d.id] && !POT_GENERAR }));
}

const ICONES = {
  ok: "M2.5 8.6l3.4 3.4 7.6-8",
  warn: "M2 9.4c1.8-3 3.8-3 6-1.4s4.2 1.6 6-1.4",
  bad: "M3.5 3.5l9 9M12.5 3.5l-9 9",
  neutral: "M3 8h10",
};

function icona(cls) {
  const t = document.createElement("template");
  t.innerHTML = `<svg class="icon ${cls}" viewBox="0 0 16 16" aria-hidden="true"><path d="${ICONES[cls]}"/></svg>`;
  return t.content.firstElementChild;
}

function verdicte(cls, text) {
  // The verdict as a word, with its mark: never the colour alone.
  return el("span", { class: `verdict ${cls}` }, icona(cls), el("span", { text }));
}

const nota100 = (nota) => `${nota} / 100`;

function titolTema(t) {
  return el("h2", {}, el("span", { class: "hang", "aria-hidden": "true", text: String(t.tema) }),
    el("span", {}, el("span", { class: "sr", text: `Tema ${t.tema}. ` }), math(el("span", { text: t.titol }))));
}

function fila({ href, etiqueta, nom = "", llest, buit }) {
  // A row of a list of sources. With nothing ready (and nothing that may be generated) it is text, not a link.
  const cos = [el("span", { class: "pick-label", text: etiqueta }), math(el("span", { class: "pick-name", text: nom })),
    llest ? el("span", { class: "pick-ready", text: llest }) : null];
  return llest || POT_GENERAR ? el("a", { class: "pick", href }, ...cos) : el("div", { class: "pick", title: buit }, ...cos);
}

function generant(text, passos) {
  // A generation takes a minute or two: what is being made, how it is made and for how long. Returns [node, stop].
  const inici = Date.now();
  const temps = el("span", { class: "elapsed", "aria-hidden": "true", text: "0:00" });
  const rellotge = setInterval(() => {
    const s = Math.floor((Date.now() - inici) / 1000);
    temps.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }, 1000);
  return [el("div", { class: "generating" },
    el("p", { class: "muted loading-line" }, el("span", { role: "status", text }), temps),
    el("p", { class: "muted small", text: passos })), () => clearInterval(rellotge)];
}

/* The session this tab has open in each activity, by source and difficulty: a reload or a return to the page goes on with
   the same work instead of another document. In sessionStorage under "sessio:" (a new entry from Atenea clears it, app.js). */
const feinaKey = (clau) => `sessio:feina:${clau}`;

function llegeixFeina(clau) {
  // { dificultat: the last one opened, sessions: {difficulty: session id} }
  let f = null;
  try { f = JSON.parse(sessionStorage.getItem(feinaKey(clau)) || "null"); } catch { /* nothing readable was kept */ }
  return { dificultat: f?.dificultat || "", sessions: f?.sessions || {} };
}

function desaFeina(clau, dificultat, id) {
  const { sessions } = llegeixFeina(clau);
  if (id) sessions[dificultat] = id;
  else delete sessions[dificultat];
  try { sessionStorage.setItem(feinaKey(clau), JSON.stringify({ dificultat, sessions })); }
  catch { /* storage unavailable: a reload opens another one */ }
}

async function obreFeina(clau, dificultat, path) {
  // The session as the student left it; null if there is none or the server no longer has it.
  const id = llegeixFeina(clau).sessions[dificultat];
  if (!id) return null;
  try { return await api(`${path}/${id}`); }
  catch (err) {
    if (err.status !== 404) throw err;
    desaFeina(clau, dificultat, "");
    return null;
  }
}

function suau() { return matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"; }

/* ---------- Troba l'error ---------- */

const ERRORS_PER_DIFICULTAT = { facil: 1, normal: 2, dificil: 3 };
// Pas a pas: parts to review = min(errors, parts of the document), and a document has at least 2 parts.
const PARTS_PER_DIFICULTAT = { facil: "1 part", normal: "2 parts", dificil: "fins a 3 parts" };
const FORMATS = [
  { id: "per_parts", label: "Pas a pas", desc: "Revisa una part cada cop, amb la correcció després de cada una." },
  { id: "sencer", label: "Document sencer", desc: "Revisa tot el text; la correcció arriba al final." },
];
const TIPUS_ERROR = {
  calcul: "Càlcul", logica: "Lògica", hipotesi: "Hipòtesi", teorema_mal_aplicat: "Teorema mal aplicat",
  conclusio: "Conclusió", desigualtat: "Desigualtat", quantificador: "Quantificador", implicacio: "Implicació",
  pas_injustificat: "Pas injustificat", cas_oblidat: "Cas oblidat", definicio: "Definició",
};
// In a whole document the hints come after the correction and cost nothing.
const COM_ES_PUNTUA = {
  per_parts: "Trobar un error val el 30 %; explicar-lo bé, la resta. Cada marca en un pas correcte resta 10 punts i cada pista, un 15 %.",
  sencer: "Trobar un error val el 30 %; explicar-lo bé, la resta. Cada marca en un pas correcte resta 10 punts.",
};
const CORRECCIO_AUTOMATICA = "Correcció automàtica: es pot equivocar.";
const MARCA_MAX = 1500;  // characters of an explanation the server accepts (annotation.py)
const ESTRET = matchMedia("(max-width: 900px)");  // each note under its paragraph; the same breakpoint as activities.css
// With the study dock open, its column takes the place of the desk of the notes.
const notesSotaText = () => ESTRET.matches || $("#view-errades").classList.contains("dock-open");

const E = {
  font: "problema", llista: null, ex: null, item: null, dificultat: "normal", sessionId: null, sol: null,
  format: "per_parts", dispFmt: { per_parts: {}, sencer: {} }, disp: {}, avis: null,
  pp: null,  // Pas a pas: the parts seen so far, their results and hints, the part under review
  anotacions: [], actiu: null, resultat: null, revelats: new Set(), pistes: new Set(), seq: 0,
  notes: [],  // the notes on screen, in order: on the desk or under their paragraphs
  req: 0, busy: false,  // req numbers each document load: only the latest one may touch the page
  espera: "",  // what the bar says while a request of this document runs
  represa: false,  // read back from the server, and nothing sent since: a correction may have been running at the reload
};

/* ---------- offsets: backend counts code points, JS strings count UTF-16 units ---------- */

const cpToU16 = (s, cp) => { let i = 0; for (let k = 0; k < cp && i < s.length; k++) i += s.codePointAt(i) > 0xffff ? 2 : 1; return i; };
const u16ToCp = (s, i) => Array.from(s.slice(0, i)).length;

/* ---------- layouts ---------- */

// The layout of the document on screen comes from the server's answer, not from the request.
const perParts = () => E.sol?.format === "per_parts";

function textFrag(n) {
  // Text of the markable fragment n (document-wide numbering): in Pas a pas, only the part under review.
  if (!perParts()) return E.sol.fragments[n - 1];
  const a = E.pp.actual;
  return a.fragments[n - a.primer_fragment];
}

const FORMAT_KEY = "errades.format";
let formatMemoria = "per_parts";  // where the storage is not available, the choice lasts this page

function formatGuardat() {
  try {
    const f = localStorage.getItem(FORMAT_KEY);
    if (FORMATS.some((x) => x.id === f)) return f;
  } catch { /* storage unavailable */ }
  return formatMemoria;
}

function guardaFormat(f) {
  formatMemoria = f;
  try { localStorage.setItem(FORMAT_KEY, f); } catch { /* storage unavailable */ }
}

const nomFormat = (id) => FORMATS.find((f) => f.id === id).label;
const altreFormat = (id) => (id === "per_parts" ? "sencer" : "per_parts");
const teDocuments = (f) => Object.values(E.dispFmt[f] || {}).some(Boolean);
const aquestaFont = () => (E.font === "teoria" ? "Aquest resultat" : "Aquest exercici");

async function perFormats(demana) {
  // {format: what `demana(format)` answers}. A layout the server can't list counts as none ready (null); if it can
  // list none of them, that is the page's error.
  const all = await Promise.allSettled(FORMATS.map((f) => demana(f.id)));
  if (all.every((r) => r.status === "rejected")) throw all[0].reason;
  return Object.fromEntries(FORMATS.map((f, i) => [f.id, all[i].status === "fulfilled" ? all[i].value : null]));
}

function textLlest(dispFmt, format) {
  // What a row says is ready: the difficulties in the chosen layout, or else the ones in the other.
  const aqui = dificultatsPreparades(dispFmt?.[format]);
  if (aqui) return aqui;
  const alla = dificultatsPreparades(dispFmt?.[altreFormat(format)]);
  return alla ? `${nomFormat(altreFormat(format))}: ${alla}` : "";
}

function triaFormat() {
  // The remembered layout, unless this source has none ready in it, nothing may be generated and the other layout
  // has some: then the other one, with a notice. The remembered choice only changes on an explicit click.
  const pref = formatGuardat();
  const altre = altreFormat(pref);
  E.format = pref;
  E.avis = null;
  if (!teDocuments(pref) && !POT_GENERAR && teDocuments(altre)) {
    E.format = altre;
    E.avis = `${aquestaFont()} només té «${nomFormat(altre)}».`;
  }
  triaDocuments();
}

const erFeina = () => `errades:${(E.item || E.ex).id}:${E.format}`;

function triaDocuments() {
  // What is ready in the layout, and the difficulty: the one this tab was on, if there is any.
  E.disp = E.dispFmt[E.format];
  E.dificultat = triaDificultat(E.disp, llegeixFeina(erFeina()).dificultat || E.dificultat);
}

function canviaFormat(f) {
  guardaFormat(f);
  E.format = f;
  E.avis = null;
  triaDocuments();
  renderShell();
  $("#er-controls .er-formats [aria-checked=true]")?.focus({ preventScroll: true });
  carregar({ repren: true });
}

function selectorFormat(actual, onPick) {
  return segments({ label: "Format", cls: "er-formats", actual, onPick, ocupat: () => E.busy,
    options: FORMATS.map((f) => ({ id: f.id, label: f.label, title: f.desc })) });
}

/* ---------- choosing what to review ---------- */

let erTeoria = {};  // format -> /api/errades/teoria

async function getErradesTeoria(format) {
  erTeoria[format] ??= await api(`/api/errades/teoria?format=${format}`);
  return erTeoria[format];
}

const PESTANYES = {
  teoria: { label: "Teoremes", href: "#/errades/teoria", desc: "Enunciats i demostracions dels apunts." },
  problemes: { label: "Resolucions", href: "#/errades/problemes", desc: "Exercicis resolts de la col·lecció." },
};
let pestanya = "teoria";  // #/errades opens the last one used

function viewErradesInici() { return viewErradesTria(pestanya); }
function viewErradesTeoriaLlista() { return viewErradesTria("teoria"); }
function viewResolucions() { return viewErradesTria("problemes"); }

async function viewErradesTria(tab) {
  // One page, two tabs. Each has an address; what is ready depends on the layout chosen above.
  pestanya = tab;
  show("llistes");
  crumbs([["Inici", "#/"], ["Troba l'error", "#/errades"], [PESTANYES[tab].label, null]]);
  const req = routeReq;
  const cos = el("div", { class: "er-tria" }, carregant());
  let pinta = null;
  const formats = segments({ label: "Format", cls: "er-formats", actual: formatGuardat(),
    options: FORMATS.map((f) => ({ id: f.id, label: f.label, title: f.desc })),
    onPick: (f) => { guardaFormat(f); if (pinta) cos.replaceChildren(...pinta(f)); } });
  $("#view-llistes").replaceChildren(
    el("header", { class: "page-head" },
      el("h1", { class: "title", text: "Troba l'error" }), el("div", { class: "tools" }, formats)),
    el("p", { class: "lede", text: "Marca els errors sobre el text i explica per què ho són." }),
    el("nav", { class: "tabs page-tabs", "aria-label": "Què vols revisar" }, ...Object.entries(PESTANYES).map(([id, p]) =>
      el("a", { href: p.href, title: p.desc, ...(id === tab ? { "aria-current": "page" } : {}), text: p.label }))),
    cos);
  pinta = await (tab === "teoria" ? llistaTeoremes() : llistaResolucions());
  if (req !== routeReq) return;
  cos.replaceChildren(...pinta(formatGuardat()));
}

async function llistaTeoremes() {
  erTeoria = {};  // availability changes as documents are generated
  const dades = await perFormats(getErradesTeoria);
  const disp = {};  // item -> {format: {difficulty: n}}
  for (const f of FORMATS) {
    for (const it of dades[f.id]?.temes.flatMap((t) => t.items) || []) (disp[it.id] ??= {})[f.id] = it.disponibles;
  }
  const temes = (dades.sencer || dades.per_parts).temes.filter((t) => t.items.length);
  return (format) => temes.map((t) => el("section", { class: "index-topic" }, titolTema(t),
    el("div", { class: "picks" }, ...t.items.map((it) => fila({
      href: `#/errades/teoria/${it.id}`, etiqueta: etiquetaCurta(it.etiqueta), nom: it.nom,
      llest: textLlest(disp[it.id], format), buit: "Encara no hi ha cap document" })))));
}

async function llistaResolucions() {
  // The index of the collection, with the problems that have something to open.
  const [llistes, dades] = await Promise.all([getLlistes(),
    perFormats((f) => api(`/api/errades/disponibles?format=${f}`))]);
  const senceres = await Promise.all(llistes.map((l) => getLlista(l.id)));
  const dispProblema = (p) => Object.fromEntries(FORMATS.map((f) => {
    const suma = {};
    for (const id of p.exercicis) for (const [d, n] of Object.entries(dades[f.id]?.[id] || {})) suma[d] = (suma[d] || 0) + n;
    return [f.id, suma];
  }));
  return (format) => senceres.map((l) => indexTema(l, {
    href: `#/errades/${l.id}`,
    items: l.problemes.map((p) => {
      const llest = textLlest(dispProblema(p), format);
      return { text: String(p.num), title: llest || "Encara no hi ha cap document",
        ...(llest || POT_GENERAR ? { href: `#/errades/${l.id}/p${p.num}` } : {}) };
    }),
  }, null));
}

/* ---------- entry points ---------- */

function obreTaula() {
  show("errades");
  workspace(true);
  ensureTeoriaIndex();  // for the citations of the corrections
  // A load of the previous page that is still running must not touch this one. A document left half done may be the one
  // this page opens again: only a finished one is avoided (`excepte`).
  E.req++;
  E.busy = false;
  E.espera = "";
  if (!(perParts() ? E.pp && !E.pp.actual : E.resultat)) E.sol = null;
  tancaEstudi();
  posaNotes.dock = false;
  $("#view-errades").replaceChildren(el("div", { class: "marks-scroll" },
    el("div", { class: "marks-grid" }, el("section", { class: "marks-sheet" }, el("div", { class: "work-col" }, carregant())))));
}

async function viewErrades(llistaId, exId) {
  obreTaula();
  const req = routeReq;
  const l = await getLlista(llistaId);
  if (req !== routeReq) return;
  const ex = l.exercicis.find((e) => e.id === exId);
  if (!ex) throw new Error("Aquest exercici no existeix.");
  crumbs([["Inici", "#/"], ["Troba l'error", "#/errades"], [`Exercici ${ex.etiqueta}`, null]]);
  const dades = await perFormats((f) => api(`/api/errades/disponibles?format=${f}`));
  if (req !== routeReq) return;
  Object.assign(E, { font: "problema", llista: l, ex, item: null,
    dispFmt: Object.fromEntries(FORMATS.map((f) => [f.id, dades[f.id]?.[ex.id] || {}])) });
  triaFormat();
  renderShell();
  await carregar({ repren: true });
}

async function viewErradesTeoria(itemId) {
  obreTaula();
  const req = routeReq;
  const troba = (data) => data?.temes.flatMap((t) => t.items).find((it) => it.id === itemId);
  const dades = await perFormats(getErradesTeoria);
  if (req !== routeReq) return;
  const item = troba(dades.sencer) || troba(dades.per_parts);
  if (!item) throw new Error("Aquest resultat no és als apunts.");
  crumbs([["Inici", "#/"], ["Troba l'error", "#/errades"], [item.etiqueta, null]]);
  Object.assign(E, { font: "teoria", llista: null, ex: null, item,
    dispFmt: Object.fromEntries(FORMATS.map((f) => [f.id, troba(dades[f.id])?.disponibles || {}])) });
  triaFormat();
  renderShell();
  await carregar({ repren: true });
}

function renderShell() {
  const teoria = E.font === "teoria";
  const parts = E.format === "per_parts";
  const dificultats = segments({ label: "Dificultat", cls: "er-dificultats", actual: E.dificultat, ocupat: () => E.busy,
    options: opcionsDificultat(E.disp, (d) => parts ? PARTS_PER_DIFICULTAT[d.id] : compta(ERRORS_PER_DIFICULTAT[d.id], "error", "errors")),
    onPick: (id) => { E.dificultat = id; carregar({ repren: true }); } });
  const nova = el("button", { type: "button", class: "btn small", id: "er-nova", text: "Un altre document" });
  nova.addEventListener("click", unAltre);
  const genera = POT_GENERAR ? el("button", { type: "button", class: "btn small", id: "er-genera", text: "Genera'n un de nou" }) : null;
  genera?.addEventListener("click", generaNou);

  const cami = teoria
    ? el("a", { href: "#/errades/teoria", text: "Teoremes" })
    : el("a", { href: `#/errades/${E.llista.id}` }, math(el("span", { text: `${E.llista.etiqueta}. ${E.llista.titol}` })));
  const titol = teoria
    ? el("h1", { class: "doc-title" }, el("span", { class: "doc-label", text: etiquetaCurta(E.item.etiqueta) }),
        E.item.nom ? math(el("span", { text: ` ${E.item.nom}` })) : null)
    : el("h1", { class: "doc-title", text: `Exercici ${E.ex.etiqueta}` });

  // The study dock is of the exercise, not of the document: another format or document leaves it as it is.
  estudi ||= muntaEstudi({ host: $("#view-errades"), tema: (E.item || E.ex).tema, visual: teoria ? null : graficDe(E.ex),
    reservat: teoria ? E.item.id : null });
  const dock = $("#view-errades > .dock");
  $("#view-errades").replaceChildren(
    el("div", { class: "marks-scroll", id: "er-scroll" },
      el("div", { class: "marks-grid" },
        el("section", { class: "marks-sheet" },
          el("div", { class: "work-col" },
            el("div", { class: "work-bar" }, el("span", { class: "work-path" }, cami), genera, nova),
            titol,
            // Not the original statement of a result: it is the answer key.
            teoria ? null : el("section", { class: "doc-statement" },
              el("h2", { class: "doc-sec", text: "Enunciat" }), el("div", { class: "course" }, statement(E.ex, E.ex.format === "latex", true))),
            el("div", { class: "doc-help hidden", id: "er-help" }),
            el("div", { class: "tools", id: "er-controls" }, selectorFormat(E.format, canviaFormat), dificultats),
            el("div", { class: "doc-notice", id: "er-avis", role: "status" }, E.avis ? el("p", { text: E.avis }) : null),
            el("div", { class: "parts-nav hidden", id: "er-parts" }),
            el("section", { class: "result-block hidden", id: "er-result", tabindex: "-1", "aria-label": "Resultat" }),
            el("div", { class: "paper-wrap", id: "er-paper-wrap" },
              el("article", { class: "paper course", id: "er-paper" }),
              el("button", { type: "button", class: "btn small mark-btn hidden", id: "er-mark", text: "Marca com a error" })),
            el("section", { class: "doc-original hidden", id: "er-original", tabindex: "-1" }))),
        el("aside", { class: "marks-desk", id: "er-rail", "aria-label": "Marques" }))),
    el("div", { class: "marks-bar hidden", id: "er-bar" },
      el("div", { class: "work-col" }, el("div", { class: "marks-status", id: "er-status", role: "status" })),
      // In the bar, and not at the top of the sheet: at hand wherever the student is reading.
      el("div", { class: "marks-actions" }, el("span", { class: "dock-tools" }, ...estudi.botons()), el("div", { class: "marks-actions-own", id: "er-actions" }))), dock);
  estudi.pintaBotons();

  // Keep the selection alive (pointerdown also covers touch, where mousedown arrives too late).
  $("#er-mark").addEventListener("mousedown", (e) => e.preventDefault());
  $("#er-mark").addEventListener("pointerdown", (e) => e.preventDefault());
  $("#er-mark").addEventListener("click", crearAnotacio);
  $("#er-paper").addEventListener("pointerup", () => setTimeout(onSelection, 0));
  $("#er-paper").addEventListener("touchend", () => setTimeout(onSelection, 0));
  $("#er-paper").addEventListener("keyup", (e) => { if (e.shiftKey) onSelection(); });
}

// Phones select by long-press and drag handles: no mouseup/keyup, only selectionchange (debounced: it fires
// on every handle move). Registered once, not per document.
let selTimer = null;
document.addEventListener("selectionchange", () => {
  clearTimeout(selTimer);
  selTimer = setTimeout(onSelection, 250);
});

function erBusy(on) {
  // While a document loads or a correction runs: no other paid call can be fired from the page, and the marks that were
  // sent stay as they were sent. Every handler checks E.busy; the controls keep the focus, so they are not disabled.
  E.busy = on;
  const c = $("#er-controls");
  if (!c) return;
  c.classList.toggle("busy", on);
  $("#er-nova").classList.toggle("busy", on);
  document.querySelectorAll("#view-errades .note textarea").forEach((t) => { t.readOnly = on; });
}

function erStale(req, hash) {
  // A response that is not for the latest load, or arrives after the student left this page, is dropped.
  return req !== E.req || location.hash !== hash;
}

function unAltre() {
  // With more than one ready document, "another" picks a different one (no API cost); otherwise generating a new one
  // needs an explicit click, and the document on screen stays until then.
  if (E.busy) return;
  if ((E.disp[E.dificultat] || 0) > 1) return deixaAMitges() ? carregar() : undefined;
  if (!E.sol) return oferirGenerar();
  const acabat = perParts() ? !E.pp.actual : E.resultat;
  const altres = DIFICULTATS.filter((d) => E.disp[d.id] && d.id !== E.dificultat).map((d) => d.label);
  $("#er-avis").replaceChildren(
    el("p", { text: "No n'hi ha cap altre amb aquesta dificultat." }),
    ...(altres.length ? [el("p", { text: `Dificultats disponibles: ${altres.join(", ")}.` })] : []),
    ...(acabat && E.disp[E.dificultat] ? [boto("Torna a fer aquest", () => { if (!E.busy) carregar(); })] : []),
    ...(POT_GENERAR ? [botoGenera()] : []));
  $("#er-avis").scrollIntoView({ block: "nearest", behavior: suau() });
}

/* ---------- loading ---------- */

function resetDoc() {
  Object.assign(E, { sessionId: null, sol: null, pp: null, anotacions: [], actiu: null, resultat: null,
    revelats: new Set(), pistes: new Set(), notes: [], espera: "" });
  estudi?.acaba(false);
  $("#er-nova").classList.remove("hidden");
  for (const id of ["er-help", "er-parts", "er-result", "er-original"]) $(`#${id}`).classList.add("hidden");
  $("#er-mark").classList.add("hidden");
  posaNotes();
  renderBar();
}

function deixaAMitges() {
  // Another document takes the place of the one on screen: whoever is halfway through it is asked first.
  const aMitges = E.resultat ? E.resultat.seguent : E.anotacions.length || (E.pp?.actual && E.pp.fets.size);
  return !aMitges || confirm("Vols deixar aquest document sense acabar?");
}

function generaNou() {
  if (!E.busy && deixaAMitges()) carregar({ nova: true });
}

function botoGenera() {
  const gen = el("button", { type: "button", class: "btn primary", text: "Genera'n un de nou" });
  gen.addEventListener("click", generaNou);
  return el("div", { class: "empty-action" }, gen, el("span", { class: "muted small", text: "Sol trigar entre mig minut i un minut i mig." }));
}

function oferirGenerar() {
  // Generating a document is a paid call of about a minute: it only starts on an explicit click.
  E.req++;  // a load still in flight for another difficulty must not replace this
  erBusy(false);
  resetDoc();
  const paper = $("#er-paper");
  const other = altreFormat(E.format);
  if (!POT_GENERAR && !teDocuments(E.format) && teDocuments(other)) {
    // Nothing at all in this layout and nothing may be generated: offer the layout that has documents.
    const obre = el("button", { type: "button", class: "btn primary", text: `Obre «${nomFormat(other)}»` });
    obre.addEventListener("click", () => canviaFormat(other));
    paper.replaceChildren(el("div", { class: "empty" },
      el("p", { text: `${aquestaFont()} encara no té «${nomFormat(E.format)}».` }), obre));
    return;
  }
  const ready = DIFICULTATS.filter((d) => E.disp[d.id]).map((d) => d.label);
  const teoria = E.font === "teoria";
  paper.replaceChildren(el("div", { class: "empty" },
    el("p", { text: "Encara no hi ha cap document amb aquesta dificultat." }),
    ready.length ? el("p", { text: `Dificultats disponibles: ${ready.join(", ")}.` }) : null,
    POT_GENERAR ? botoGenera() : null,
    ready.length || POT_GENERAR ? null : el("a", { class: "btn", href: teoria ? "#/errades/teoria" : `#/errades/${E.llista.id}`,
      text: teoria ? "Tria un altre resultat" : "Tria un altre exercici" })));
}

async function carregar({ nova = false, repren = false } = {}) {
  // `repren`: the document this tab has open for the source, or else a ready one. `nova`: a newly generated one. With
  // none ready, the student chooses whether to generate one.
  const feina = erFeina();
  const oberta = repren && !!llegeixFeina(feina).sessions[E.dificultat];
  if (!nova && !oberta && !E.disp[E.dificultat]) return oferirGenerar();
  const req = ++E.req;
  const hash = location.hash;
  const anterior = E.sol?.id || null;
  resetDoc();
  if (!E.avis) $("#er-avis").replaceChildren();
  const paper = $("#er-paper");
  const [espera, atura] = nova ? generant("Generant un document nou… Sol trigar entre mig minut i un minut i mig.",
    "Primer s'escriu la resolució correcta, després s'hi amaguen els errors i, al final, es comprova que ho siguin de debò.") : [carregant(), () => {}];
  paper.replaceChildren(espera);
  erBusy(true);
  try {
    const font = E.font === "teoria" ? { teoria_id: E.item.id } : { exercici_id: E.ex.id };
    const deixada = oberta ? await obreFeina(feina, E.dificultat, "/api/errades/sessions") : null;
    if (erStale(req, hash)) return;
    const data = deixada || await api("/api/errades/sessions", {
      method: "POST",
      body: JSON.stringify({ ...font, dificultat: E.dificultat, format: E.format, nova, excepte: anterior }),
    });
    if (erStale(req, hash)) return;
    desaFeina(feina, E.dificultat, data.session_id);
    E.sessionId = data.session_id;
    E.sol = data.solucio;
    if (data.generada_ara) E.disp[E.dificultat] = (E.disp[E.dificultat] || 0) + 1;
    if (perParts()) iniciPerParts();
    if (deixada) recupera(deixada);
    E.represa = !!deixada;
    if (!E.resultat) E.anotacions = llegeixMarques();
    $("#er-scroll").scrollTop = 0;
    renderDoc();
    if (E.resultat && perParts()) vesAPart(E.resultat.part);
    else if (E.resultat) acaba(E.resultat.original);
  } catch (err) {
    if (erStale(req, hash)) return;
    const ready = DIFICULTATS.filter((d) => E.disp[d.id]).map((d) => d.label);
    // 403/409: the server refuses to generate (not allowed, or one already being generated): its message, as is.
    const refusal = err.status === 403 || err.status === 409;
    const torna = el("button", { type: "button", class: "btn", text: "Torna-ho a provar" });
    torna.addEventListener("click", () => { if (!E.busy) carregar({ nova, repren }); });
    // A document that does not open again must not close the exercise in this tab.
    const deNou = oberta && E.disp[E.dificultat] ? boto("Comença'n un altre", () => { if (!E.busy) carregar(); }) : null;
    paper.replaceChildren(el("div", { class: "empty", role: "alert" },
      el("p", { text: refusal ? err.message : `No s'ha pogut ${nova ? "generar" : "obrir"} el document.` }),
      refusal ? null : el("p", { class: "muted", text: err.message }),
      ready.length && nova ? el("p", { text: `Dificultats disponibles: ${ready.join(", ")}.` }) : null,
      refusal ? null : torna, deNou));
  } finally {
    atura();
    if (req === E.req) erBusy(false);
  }
}

function renderDoc() {
  // First: whether the result under review is still the answer key decides if its citations are links.
  estudi?.acaba(!!(perParts() ? E.pp.final : E.resultat));
  renderHelp();
  renderPaper();
  renderPartsNav();
  renderResult();
  renderBar();
  renderRail();
}

function renderHelp() {
  const box = $("#er-help");
  const ajuda = perParts()
    ? "Cada part per revisar té un error: selecciona'l i explica per què ho és."
    : `Selecciona cada error i explica per què ho és.${E.font === "teoria" ? " Almenys un és a l'enunciat." : ""}`;
  box.replaceChildren(el("p", { text: ajuda }),
    el("details", { class: "how" }, el("summary", { text: "Com es puntua" }),
      el("p", { text: COM_ES_PUNTUA[perParts() ? "per_parts" : "sencer"] })));
  box.classList.remove("hidden");
}

/* ---------- unsent marks: a reload of the tab does not lose them ---------- */

// By document and part, in sessionStorage (a new entry from Atenea clears everything under "esborrany:", app.js). They
// come back only if the same document opens and each one still quotes its text.
const marquesKey = () => `esborrany:errades:${E.sol.id}:${perParts() ? E.pp.actual?.part : 0}`;

function desaMarques() {
  try {
    if (!E.anotacions.length) return sessionStorage.removeItem(marquesKey());
    sessionStorage.setItem(marquesKey(), JSON.stringify(E.anotacions.map(({ fragment, s16, e16, cita, comentari }) =>
      ({ fragment, s16, e16, cita, comentari }))));
  } catch { /* storage unavailable: the marks last this page */ }
}

function llegeixMarques() {
  let desades = [];
  try { desades = JSON.parse(sessionStorage.getItem(marquesKey()) || "[]"); } catch { /* nothing readable was kept */ }
  if (!Array.isArray(desades)) return [];
  return desades
    .filter((m) => m?.cita && textFrag(m.fragment)?.slice(m.s16, m.e16) === m.cita)
    .map((m) => ({ id: `a${++E.seq}`, fragment: m.fragment, s16: m.s16, e16: m.e16, cita: m.cita, comentari: String(m.comentari || "") }));
}

function oblidaMarques() {
  try { sessionStorage.removeItem(marquesKey()); } catch { /* storage unavailable: nothing was kept */ }
}

/* ---------- the document ---------- */

function tokenize(text) {
  // Math chunks stay atomic so a selection never splits a formula.
  const out = [];
  const re = /(\$[^$]+\$)|(\s+)|([^\s$]+)/g;
  let m;
  while ((m = re.exec(text))) out.push({ s: m.index, e: m.index + m[0].length, t: m[0], math: !!m[1], ws: !!m[2] });
  return out;
}

function fragNode(text, n, markable) {
  // A markable fragment is split into tokens the student can select; the others are plain text.
  const p = el("div", { class: "frag", "data-frag": String(n) },
    el("span", { class: "frag-num", "aria-hidden": "true", text: String(n) }));
  if (!markable) {
    p.append(math(el("p", { class: "frag-body", text })));
    return p;
  }
  const body = el("p", { class: "frag-body", tabindex: "0", "aria-describedby": "er-tecles" });
  body.addEventListener("keydown", teclesFragment);
  const toks = tokenize(text);
  let nb = null;  // a formula and the punctuation that touches it: no line break between them
  toks.forEach((t, i) => {
    const span = el("span", { class: `tok${t.math ? " m" : ""}${t.ws ? " ws" : ""}`, "data-s": String(t.s), "data-e": String(t.e) });
    if (t.math) span.append(tex(t.t.slice(1, -1)));
    else span.textContent = t.t;
    const seg = toks[i + 1];
    const obre = !t.math && !t.ws && /[(«¿¡[]$/.test(t.t) && seg?.math;
    const tanca = t.math && seg && !seg.math && !seg.ws && /^[.,;:)!?»\]]/.test(seg.t);
    (nb || body).append(span);
    if ((obre || tanca) && !nb) {
      nb = el("span", { class: "nb" });
      span.replaceWith(nb);
      nb.append(span);
    } else if (!obre && !tanca) nb = null;
  });
  p.append(body);
  return p;
}

function renderPaper() {
  if (perParts()) return renderParts();
  const paper = $("#er-paper");
  const nEn = E.sol.n_enunciat || 0;
  const frags = E.sol.fragments.map((text, i) => fragNode(text, i + 1, true));
  if (nEn) {
    // Theory: the statement first, then the proof (headings sit outside the fragments, so they can't be selected).
    frags.splice(nEn, 0, el("h2", { class: "doc-sec", text: "Demostració" }));
    frags.unshift(el("h2", { class: "doc-sec", text: "Enunciat" }));
  }
  paper.replaceChildren(...frags);
  paintHighlights();
}

// In Pas a pas a graded part always shows its error; in the whole document only the ones the student asks for.
const revelat = (id) => perParts() || E.revelats.has(id);

const MARQUES_CSS = ["hl", "hl-wrong", "hl-right", "hl-partial", "active", "err-missed"];

function paintHighlights(r = E.resultat) {
  const paper = $("#er-paper");
  paper.querySelectorAll(".tok").forEach((t) => {
    t.classList.remove(...MARQUES_CSS);
    delete t.dataset.ann;
    t.onclick = null;
  });
  const mark = (frag, s, e, cls, annId) => {
    paper.querySelectorAll(`.frag[data-frag="${frag}"] .tok`).forEach((t) => {
      if (+t.dataset.s < e && +t.dataset.e > s) {
        t.classList.add(...cls);
        if (annId && !t.dataset.ann) t.dataset.ann = annId;
      }
    });
  };
  // Missed errors (after the correction, once shown) go underneath the student's highlights.
  if (r) {
    for (const err of r.errors) {
      const text = textFrag(err.fragment);
      const found = r.anotacions.some((a) => a.error === err.id);
      if (!found && revelat(err.id)) mark(err.fragment, cpToU16(text, err.inici), cpToU16(text, err.fi), ["err-missed"]);
    }
  }
  for (const a of E.anotacions) {
    const cls = ["hl"];
    const x = r?.anotacions.find((y) => y.id === a.id);
    if (x) cls.push(x.error === "cap" ? "hl-wrong" : x.explicacio === "correcta" ? "hl-right" : "hl-partial");
    if (E.actiu === a.id) cls.push("active");
    mark(a.fragment, a.s16, a.e16, cls, a.id);
  }
  paper.querySelectorAll(".tok[data-ann]").forEach((t) => {
    t.onclick = () => activar(t.dataset.ann);
  });
}

/* ---------- Pas a pas: one flawed part at a time ---------- */

function iniciPerParts() {
  E.pp = {
    textos: new Map(),  // part -> its correct fragments, as they become visible
    fets: new Map(),    // part -> { r: its grading, anotacions: the marks it graded }
    pistes: new Map(),  // part -> hint text
    actual: E.sol.actual,  // { part, primer_fragment, fragments (with its error), anteriors }; null at the end
    final: null,
  };
  absorbeix(E.sol.actual.anteriors);
}

function absorbeix(parts) {
  // [{part, fragments}]; the final resolution may also come as one list of fragments per part, in order.
  (parts || []).forEach((p, i) => {
    if (Array.isArray(p)) E.pp.textos.set(i + 1, p);
    else E.pp.textos.set(p.part, p.fragments);
  });
}

function anotaCorreccio(r) {
  // The correction of what is on screen (in Pas a pas, of the part under review): the unsent marks are no longer needed.
  oblidaMarques();
  E.resultat = r;
  E.actiu = null;
  if (!perParts()) return;
  E.pp.fets.set(r.part, { r, anotacions: E.anotacions });
  if (r.correcte) E.pp.textos.set(r.part, r.correcte);
  E.pp.final = r.final;
}

function avanca() {
  // From the correction of a part to the next one to review, or to the end.
  const { seguent, final } = E.resultat;
  absorbeix(seguent ? seguent.anteriors : final.resolucio);
  E.pp.actual = seguent;
  Object.assign(E, { anotacions: [], actiu: null, resultat: null });
}

async function mostraCorregit() {
  // After a reload during a correction, sending again gets the grading of what was sent before it, which may not be what
  // is on screen: the page shows what the server graded.
  const carrega = carregar({ repren: true });
  const req = E.req;
  await carrega;
  if (req === E.req) E.represa = false;  // otherwise another document has been opened since
}

function recupera(deixada) {
  // The work already corrected, gone through again in order; it stops at the last correction the student got.
  const marques = (anotacions) => anotacions.map((a) => {
    const text = textFrag(a.fragment);
    const s16 = cpToU16(text, a.inici), e16 = cpToU16(text, a.fi);
    E.seq = Math.max(E.seq, Number(a.id.slice(1)) || 0);  // the ids of the next marks are not these
    return { id: a.id, fragment: a.fragment, s16, e16, cita: text.slice(s16, e16), comentari: a.comentari };
  });
  for (const [part, pista] of Object.entries(deixada.pistes)) E.pp.pistes.set(Number(part), pista);
  for (const p of perParts() ? deixada.parts : [deixada]) {
    if (!p.resultat) break;
    if (E.resultat) avanca();
    E.anotacions = marques(p.anotacions);
    anotaCorreccio(p.resultat);
  }
}

function estatPart(r) {
  // [class, short label, sentence] of a graded part, from its best match with the part's error.
  const best = r.anotacions.filter((a) => a.error !== "cap").sort((x, y) => y.punts - x.punts)[0];
  if (!best) return ["bad", "No trobat", "no has trobat l'error"];
  if (best.explicacio === "correcta") return ["ok", "Trobat", "has trobat l'error i l'has explicat bé"];
  return ["warn", "Parcial", best.explicacio === "absent"
    ? "has trobat l'error, però no l'has explicat" : "has trobat l'error, però no l'has explicat bé"];
}

function estatPartNode(r) {
  const [cls, label] = estatPart(r);
  return el("span", { class: "part-state" }, verdicte(cls, label), el("span", { text: nota100(r.nota) }));
}

function liniaCorreccio(err) {
  // A part already reviewed: what it said, struck through, and the correction.
  return el("div", { class: "er-fix" },
    math(el("del", { text: err.cita })),
    ambCites(el("p", {}, el("span", { class: "er-fix-label", text: "Correcció: " }), math(el("span", { text: err.correccio })))));
}

function renderParts() {
  const paper = $("#er-paper");
  const pp = E.pp;
  const actual = pp.actual ? pp.actual.part : Infinity;  // the final screen shows every part
  let n = 1;  // document-wide number of the next fragment
  paper.replaceChildren(...E.sol.parts.map((p) => {
    const fet = pp.fets.get(p.part);
    const head = el("h2", { class: "part-head", tabindex: "-1" },
      el("span", { class: "part-n", text: `Part ${p.part}` }),
      math(el("span", { class: "part-title", text: p.titol })));
    const sec = el("section", { class: "doc-part", "data-part": String(p.part) }, head);
    if (p.part === actual) {
      sec.classList.add("current");
      head.append(E.resultat ? estatPartNode(E.resultat) : el("span", { class: "part-state", text: "Té un error" }));
      const pista = pp.pistes.get(p.part);
      if (pista) sec.append(math(el("p", { class: "hint-text", id: "er-pista", tabindex: "-1", text: `Pista: ${pista}` })));
      pp.actual.fragments.forEach((t, i) => sec.append(fragNode(t, pp.actual.primer_fragment + i, true)));
      n = pp.actual.primer_fragment + pp.actual.fragments.length;
      if (E.resultat) {
        sec.append(el("div", { class: "part-result" },
          E.resultat.resum ? ambCites(math(el("p", { text: E.resultat.resum }))) : null,
          el("p", { class: "muted small", text: CORRECCIO_AUTOMATICA })));
      }
    } else if (p.part < actual && pp.textos.has(p.part)) {
      sec.classList.add("done");
      if (fet) head.append(estatPartNode(fet.r));
      const frags = pp.textos.get(p.part);
      frags.forEach((t, i) => sec.append(fragNode(t, n + i, false)));
      n += frags.length;
      if (fet) sec.append(...fet.r.errors.map(liniaCorreccio));
    } else {
      // Later parts are correct and would give the error away: only their titles until the student gets there.
      sec.classList.add("later");
      if (p.revisar) head.append(el("span", { class: "part-state", text: "a revisar" }));
      sec.append(el("p", { class: "part-hidden", text: "Es mostrarà quan hi arribis." }));
    }
    return sec;
  }));
  paintHighlights();
}

function vesAPart(part, focus = false) {
  const sec = $(`#er-paper .doc-part[data-part="${part}"]`);
  sec?.scrollIntoView({ behavior: suau(), block: "start" });
  if (focus) sec?.querySelector(".part-head").focus({ preventScroll: true });
}

function renderPartsNav() {
  const box = $("#er-parts");
  box.classList.toggle("hidden", !perParts());
  if (!perParts()) return box.replaceChildren();
  const actual = E.pp.actual?.part;
  const nav = numeros("Parts", E.sol.parts.map((p) => ({ text: String(p.part), onClick: () => vesAPart(p.part, true) })),
    actual ? String(actual) : null);
  E.sol.parts.forEach((p, i) => {
    const b = nav.children[i];
    const fet = E.pp.fets.get(p.part);
    const estat = fet ? estatPart(fet.r) : null;
    const diu = [`Part ${p.part}`, p.titol.replace(/\$/g, ""), estat ? estat[1] : p.revisar ? "a revisar" : ""].filter(Boolean).join(", ");
    b.setAttribute("aria-label", diu);
    b.title = diu;
    if (!p.revisar) b.classList.add("clean");
    if (estat) b.append(icona(estat[0]));
  });
  box.replaceChildren(el("span", { class: "parts-nav-label", "aria-hidden": "true", text: "Parts" }), nav);
}

async function demanaPista() {
  if (E.busy || !E.sessionId || !E.pp?.actual) return;
  const req = E.req;
  const hash = location.hash;
  const part = E.pp.actual.part;
  espera("Carregant…");
  try {
    const { pista } = await api(`/api/errades/sessions/${E.sessionId}/parts/${part}/pista`, { method: "POST" });
    if (erStale(req, hash)) return;
    E.pp.pistes.set(part, pista);
    E.espera = "";
    renderPaper();
    renderBar();
    renderRail();
    $("#er-pista")?.scrollIntoView({ block: "nearest", behavior: suau() });
    $("#er-pista")?.focus({ preventScroll: true });
  } catch (err) {
    if (!erStale(req, hash)) fallada(err);
  } finally {
    if (req === E.req) erBusy(false);
  }
}

async function enviarPart() {
  if (E.busy || !E.sessionId || !E.pp?.actual) return;
  const req = E.req;
  const hash = location.hash;
  const part = E.pp.actual.part;
  espera("Corregint…");
  try {
    const r = await api(`/api/errades/sessions/${E.sessionId}/parts/${part}/correccio`, {
      method: "POST",
      body: JSON.stringify({ anotacions: payloadAnotacions() }),
    });
    if (erStale(req, hash)) return;
    if (E.represa) return await mostraCorregit();
    E.espera = "";
    anotaCorreccio(r);
    renderDoc();
    // With nothing marked, the error may be outside the window.
    if (r.errors.length) $(`#er-paper .frag[data-frag="${r.errors[0].fragment}"]`)?.scrollIntoView({ block: "nearest", behavior: suau() });
  } catch (err) {
    if (!erStale(req, hash)) fallada(err);
  } finally {
    if (req === E.req) erBusy(false);
  }
}

function continuar() {
  if (E.busy || !E.resultat) return;
  const pp = E.pp;
  avanca();
  if (pp.actual) E.anotacions = llegeixMarques();
  renderDoc();
  if (pp.actual) vesAPart(pp.actual.part, true);
  else acaba(pp.final.original);
}

/* ---------- selecting and annotating ---------- */

let pendingSel = null;

function tokOf(container, offset, isEnd) {
  // A boundary can sit inside a text node (normal drag) or between elements (triple click, keyboard).
  let node = container;
  if (node?.nodeType === 1 && !node.closest(".tok")) {
    node = node.childNodes[isEnd ? offset - 1 : offset] ?? node;
    if (node?.nodeType === 1 && !node.classList.contains("tok")) {
      const toks = node.querySelectorAll(".tok");
      node = toks[isEnd ? toks.length - 1 : 0] ?? node;
    }
  }
  const elNode = node?.nodeType === 3 ? node.parentElement : node;
  return elNode?.closest?.(".tok");
}

function onSelection() {
  const btn = $("#er-mark");
  if (!btn) return;
  if (E.resultat || !E.sol || E.busy) { btn.classList.add("hidden"); return; }
  const sel = getSelection();
  if (!sel || sel.isCollapsed || !sel.rangeCount) { btn.classList.add("hidden"); return; }
  const range = sel.getRangeAt(0);
  const paper = $("#er-paper");
  if (!paper.contains(range.commonAncestorContainer)) { btn.classList.add("hidden"); return; }

  let a = tokOf(range.startContainer, range.startOffset, false);
  let b = tokOf(range.endContainer, range.endOffset, true);
  const fragA = (a || (range.startContainer.nodeType === 1 ? range.startContainer : range.startContainer.parentElement))?.closest?.(".frag");
  if (!fragA) { btn.classList.add("hidden"); return; }
  const toks = [...fragA.querySelectorAll(".tok")];
  // Only tokenized fragments take marks (in Pas a pas, the part under review).
  if (!toks.length) { btn.classList.add("hidden"); return; }
  a ??= toks[0];
  // A selection running into the next paragraph is clipped to the first one.
  if (!b || b.closest(".frag") !== fragA) b = toks[toks.length - 1];
  let i = toks.indexOf(a), j = toks.indexOf(b);
  if (i > j) [i, j] = [j, i];
  while (i <= j && toks[i].classList.contains("ws")) i++;
  while (j >= i && toks[j].classList.contains("ws")) j--;
  if (i > j) { btn.classList.add("hidden"); return; }

  pendingSel = { fragment: +fragA.dataset.frag, s16: +toks[i].dataset.s, e16: +toks[j].dataset.e };
  // Above the selection; under it on a touch screen (the system's own menu is above) and near the top of the window.
  const tacte = matchMedia("(pointer: coarse)").matches;
  const rect = range.getBoundingClientRect();
  const wrap = $("#er-paper-wrap").getBoundingClientRect();
  const sota = tacte || rect.top - $("#er-scroll").getBoundingClientRect().top < 100;
  btn.classList.remove("hidden");
  btn.style.left = `${Math.max(0, Math.min(rect.left - wrap.left + rect.width / 2 - btn.offsetWidth / 2, wrap.width - btn.offsetWidth))}px`;
  btn.style.top = `${sota ? rect.bottom - wrap.top + (tacte ? 30 : 8) : rect.top - wrap.top - btn.offsetHeight - 8}px`;
}

// Without a mouse: in a paragraph, the arrow keys choose a word or a formula, Shift extends and Enter marks.
let teclat = { body: null, a: -1, b: -1 };

function teclesFragment(e) {
  const body = e.currentTarget;
  if (e.key === "Enter" && !$("#er-mark").classList.contains("hidden")) {
    e.preventDefault();
    return crearAnotacio();
  }
  if (e.key === "Escape") return getSelection().removeAllRanges();
  const pas = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (!pas || e.ctrlKey || e.altKey || e.metaKey || E.resultat || E.busy) return;
  e.preventDefault();
  const toks = [...body.querySelectorAll(".tok:not(.ws)")];
  if (teclat.body !== body || getSelection().isCollapsed) teclat = { body, a: -1, b: pas > 0 ? -1 : toks.length };
  const b = Math.max(0, Math.min(toks.length - 1, teclat.b + pas));
  const a = e.shiftKey && teclat.a >= 0 ? teclat.a : b;
  teclat = { body, a, b };
  const range = document.createRange();
  range.setStartBefore(toks[Math.min(a, b)]);
  range.setEndAfter(toks[Math.max(a, b)]);
  getSelection().removeAllRanges();
  getSelection().addRange(range);
  onSelection();
}

function crearAnotacio() {
  if (!pendingSel || E.busy || E.resultat) return;
  const text = textFrag(pendingSel.fragment);
  const a = {
    id: `a${++E.seq}`,
    ...pendingSel,
    cita: text.slice(pendingSel.s16, pendingSel.e16),
    comentari: "",
  };
  E.anotacions.push(a);
  pendingSel = null;
  getSelection().removeAllRanges();
  $("#er-mark").classList.add("hidden");
  E.actiu = a.id;
  desaMarques();
  paintHighlights();
  renderRail();
  renderBar();
  const nota = $(`#view-errades [data-card="${a.id}"]`);
  nota?.querySelector("textarea").focus({ preventScroll: true });
  requestAnimationFrame(() => nota?.scrollIntoView({ block: "nearest", behavior: suau() }));  // after alignRail places it
}

function esborrar(id) {
  if (E.busy || E.resultat) return;
  const frag = E.anotacions.find((a) => a.id === id)?.fragment;
  E.anotacions = E.anotacions.filter((a) => a.id !== id);
  if (E.actiu === id) E.actiu = null;
  desaMarques();
  paintHighlights();
  renderRail();
  renderBar();
  $(`#er-paper .frag[data-frag="${frag}"] .frag-body`)?.focus({ preventScroll: true });
}

function activar(id) {
  E.actiu = id;
  paintHighlights();
  // After the correction the note of a mark that found an error is the error's.
  const x = E.resultat?.anotacions.find((a) => a.id === id);
  const carta = x && x.error !== "cap" ? `err-${x.error}` : id;
  for (const n of E.notes) n.classList.toggle("active", n.dataset.card === carta);
}

function payloadAnotacions() {
  return E.anotacions.map((a) => {
    const text = textFrag(a.fragment);
    return { id: a.id, fragment: a.fragment, inici: u16ToCp(text, a.s16), fi: u16ToCp(text, a.e16), comentari: a.comentari };
  });
}

/* ---------- the bar ---------- */

let tornaFocus = false;  // the focus was on a button of the bar that has gone

function barra(estat, accions) {
  const status = $("#er-status");
  const nou = el("div", {}, ...estat);
  if (status.innerHTML !== nou.innerHTML) status.replaceChildren(...nou.childNodes);  // a live region: only real changes
  const box = $("#er-actions");
  if (box.contains(document.activeElement)) tornaFocus = true;
  box.replaceChildren(...accions.filter(Boolean));
  if (tornaFocus && accions.length) {
    tornaFocus = false;
    const a = document.activeElement;
    if (!a || a === document.body || !a.isConnected) (box.querySelector(".primary") || box.firstElementChild)?.focus({ preventScroll: true });
  }
}

function espera(text) {
  E.espera = text;
  erBusy(true);
  $("#er-mark").classList.add("hidden");
  renderBar();
}

function fallada(err) {
  // The marks stay as they were: the student can send them again.
  E.espera = "";
  renderBar();
  $("#er-status").append(el("span", { class: "error-text", text: err.message }));
}

const falsos = (n) => compta(n, "marca en un pas correcte", "marques en passos correctes");
const trobats = (r) => `Has trobat ${r.trobats} de ${compta(r.total, "error", "errors")}`;

function boto(text, onClick, cls = "btn") {
  const b = el("button", { type: "button", class: cls, text });
  b.addEventListener("click", onClick);
  return b;
}

function accionsFinals() {
  return [
    E.font === "problema" ? el("a", { class: "btn", href: `#/exercicis/${E.llista.id}/${E.ex.id}`, text: "Resol l'exercici amb el tutor" }) : null,
    boto("Un altre document", unAltre, "btn primary")].filter(Boolean);
}

function renderBar() {
  const bar = $("#er-bar");
  bar.classList.toggle("hidden", !E.sol);
  if (!E.sol) return barra([], []);
  if (E.espera) return barra([el("span", { class: "loading-line", text: E.espera })], []);
  if (perParts()) return renderBarParts();
  if (E.resultat) return barra([el("strong", { text: nota100(E.resultat.nota) }), el("span", { text: trobats(E.resultat) })], accionsFinals());
  const marcats = E.anotacions.length;
  const sense = E.anotacions.filter((a) => !a.comentari.trim()).length;
  const submit = boto("Envia les marques", enviar, "btn primary");
  submit.disabled = marcats === 0;
  barra([el("span", { text: `${compta(E.sol.n_errors, "error", "errors")}, ${compta(marcats, "marca", "marques")}` }),
    sense ? el("span", { class: "warn-text", text: `${sense} sense explicació` }) : null], [submit]);
}

function renderBarParts() {
  const pp = E.pp;
  const r = E.resultat;
  if (!pp.actual) {
    return barra([el("strong", { text: nota100(pp.final.nota) }), el("span", { text: trobats(pp.final) })], accionsFinals());
  }
  if (r) {
    return barra([el("strong", { text: nota100(r.nota) }), el("span", { text: `Part ${r.part}: ${estatPart(r)[2]}` }),
      r.falsos_positius ? el("span", { text: falsos(r.falsos_positius) }) : null,
      pp.pistes.has(r.part) ? el("span", { class: "muted", text: "amb pista" }) : null],
    [boto(r.seguent ? "Part següent" : "Resultat final", continuar, "btn primary")]);
  }
  const part = pp.actual.part;
  const revisar = E.sol.parts.filter((p) => p.revisar);
  const idx = revisar.findIndex((p) => p.part === part) + 1;
  const marcats = E.anotacions.length;
  const sense = E.anotacions.filter((a) => !a.comentari.trim()).length;
  const ambPista = pp.pistes.has(part);
  const pista = ambPista ? null : boto("Pista (−15 %)", demanaPista);
  if (pista) pista.title = "La nota d'aquesta part baixa un 15 %.";
  // With nothing marked the student can still move on: the part is graded as not found and shown corrected.
  const submit = boto(marcats ? "Envia la part" : "No el trobo (0 punts)", enviarPart, marcats ? "btn primary" : "btn");
  barra([el("span", { text: `Part ${part} (${idx} de ${revisar.length} per revisar)` }),
    el("span", { text: compta(marcats, "marca", "marques") }),
    sense ? el("span", { class: "warn-text", text: `${sense} sense explicació` }) : null,
    ambPista ? el("span", { class: "muted", text: "amb pista" }) : null],
  [pista, submit]);
}

async function enviar() {
  if (E.busy || !E.sessionId) return;
  const req = E.req;
  const hash = location.hash;
  espera("Corregint…");
  try {
    const resultat = await api(`/api/errades/sessions/${E.sessionId}/correccio`, {
      method: "POST",
      body: JSON.stringify({ anotacions: payloadAnotacions() }),
    });
    if (erStale(req, hash)) return;
    if (E.represa) return await mostraCorregit();
    E.espera = "";
    anotaCorreccio(resultat);
    renderDoc();
    acaba(resultat.original);
  } catch (err) {
    if (!erStale(req, hash)) fallada(err);
  } finally {
    if (req === E.req) erBusy(false);
  }
}

/* ---------- the result ---------- */

function acaba(original) {
  // The whole document is corrected: its result, at the top of the sheet. «Un altre document» is now in the bar.
  $("#er-nova").classList.add("hidden");
  renderOriginal(original);
  const box = $("#er-result");
  $("#er-scroll").scrollTo({ top: box.offsetTop - $("#er-parts").offsetHeight, behavior: suau() });
  tornaFocus = false;
  box.focus({ preventScroll: true });
}

function renderResult() {
  // Only when nothing is left to review. In Pas a pas, the nota of each part; in a whole document, of each error.
  const box = $("#er-result");
  const r = perParts() ? (E.pp.actual ? null : E.pp.final) : E.resultat;
  box.classList.toggle("hidden", !r);
  if (!r) return box.replaceChildren();
  const files = perParts()
    ? r.parts.map((p) => {
        const fet = E.pp.fets.get(p.part);
        return [`Part ${p.part}`, fet ? verdicte(...estatPart(fet.r).slice(0, 2)) : verdicte("neutral", "Corregida"), p.pista ? "amb pista" : "", nota100(p.nota)];
      })
    : r.errors.map((err, k) => {
        const best = millor(r, err);
        return [`Error ${k + 1}`, verdicte(...estatError(best)), "", nota100(Math.round(100 * (best?.punts || 0)))];
      });
  box.replaceChildren(
    el("p", { class: "score", text: nota100(r.nota) }),
    el("div", { class: "result-body-text" },
      el("p", { class: "result-found", text: trobats(r) }),
      r.falsos_positius ? el("p", { text: `${falsos(r.falsos_positius)} (−${10 * r.falsos_positius} punts)` }) : null,
      r.resum ? ambCites(math(el("p", { text: r.resum }))) : null),
    el("table", { class: "score-table" },
      el("caption", { class: "sr", text: perParts() ? "Nota de cada part" : "Nota de cada error" }),
      el("tbody", {}, ...files.map(([nom, v, pista, nota]) => el("tr", {},
        el("th", { scope: "row", text: nom }), el("td", {}, v), el("td", { class: "muted", text: pista }), el("td", { class: "num", text: nota }))))),
    el("p", { class: "muted small", text: CORRECCIO_AUTOMATICA }));
}

function renderOriginal(orig) {
  // Theory: after the correction, the item as the notes state and prove it.
  const box = $("#er-original");
  if (!box || !orig) return;
  box.replaceChildren(el("h2", { class: "doc-sec", text: "Compara amb els apunts" }), el("div", { class: "course" }, theoryCard(orig, true)));
  box.classList.remove("hidden");
  $("#er-result").append(boto("Compara amb els apunts", () => {
    box.scrollIntoView({ block: "start", behavior: suau() });
    box.focus({ preventScroll: true });
  }, "link-btn"));
}

/* ---------- notes ---------- */

function quote(text) {
  return math(el("blockquote", { class: "note-quote", text }));
}

const millor = (r, err) => r.anotacions.filter((a) => a.error === err.id).sort((x, y) => y.punts - x.punts)[0];

function estatError(best) {
  // [class, label] of an error, from the best mark that found it.
  if (!best) return ["bad", "No trobat"];
  return {
    correcta: ["ok", "Trobat i ben explicat"],
    parcial: ["warn", "Trobat, explicació parcial"],
    absent: ["warn", "Trobat, sense explicació"],
  }[best.explicacio] || ["warn", "Trobat, explicació incorrecta"];
}

function renderRail() {
  if (!E.sol) E.notes = [];
  else if (perParts() && !E.pp.actual) E.notes = [...E.pp.fets.values()].flatMap((f) => notesResultat(f.r, f.anotacions));
  else E.notes = E.resultat ? notesResultat(E.resultat, E.anotacions) : notesAnotacions();
  if (E.sol && !E.resultat && !E.notes.length) {
    E.notes = [el("div", { class: "notes-empty" },
      el("p", { text: "Selecciona un tros del text i prem «Marca com a error»." }))];
  }
  if (E.notes.length && !E.resultat) {
    E.notes.push(el("p", { class: "sr", id: "er-tecles", text: "Amb el teclat: fletxes per triar una paraula, majúscules i fletxes per ampliar, retorn per marcar." }));
  }
  posaNotes();
}

function posaNotes() {
  // On a wide screen, the desk; on a narrow one, each note under its paragraph.
  const rail = $("#er-rail");
  const paper = $("#er-paper");
  if (!rail || !paper) return;
  const focus = E.notes.some((n) => n.contains(document.activeElement)) ? document.activeElement : null;
  const [ini, fi] = focus?.matches("textarea") ? [focus.selectionStart, focus.selectionEnd] : [];
  $("#er-paper-wrap").querySelectorAll(".frag-notes").forEach((s) => s.remove());
  if (!notesSotaText()) rail.replaceChildren(...E.notes);
  else {
    const desk = [];
    for (const n of E.notes) {
      if (n.classList.contains("notes-empty")) {
        paper.before(el("div", { class: "frag-notes" }, n));
        continue;
      }
      const frag = n.dataset.frag && paper.querySelector(`.frag[data-frag="${n.dataset.frag}"]`);
      if (!frag) { desk.push(n); continue; }
      if (!frag.nextElementSibling?.matches(".frag-notes")) frag.after(el("div", { class: "frag-notes" }));
      frag.nextElementSibling.append(n);
    }
    rail.replaceChildren(...desk);
  }
  if (focus?.isConnected && document.activeElement !== focus) {
    focus.focus({ preventScroll: true });
    if (ini != null) focus.setSelectionRange(ini, fi);
  }
  requestAnimationFrame(alignRail);
}

function notesAnotacions() {
  return E.anotacions.map((a, k) => {
    const titol = `Marca ${k + 1}, paràgraf ${a.fragment}`;
    const ta = el("textarea", { class: "field", rows: "2", maxlength: String(MARCA_MAX), "aria-label": `Explicació de la marca ${k + 1}`,
      placeholder: "Per què està malament? Què hauria de dir?" });
    ta.value = a.comentari;
    ta.addEventListener("input", () => {
      a.comentari = ta.value;
      desaMarques();
      renderBar();
      requestAnimationFrame(alignRail);  // the box grows with the text
    });
    ta.addEventListener("focus", () => activar(a.id));
    const del = el("button", { type: "button", class: "icon-btn", title: "Esborra la marca", "aria-label": "Esborra la marca", text: "×" });
    del.addEventListener("click", () => esborrar(a.id));
    const card = el("section", { class: `note${E.actiu === a.id ? " active" : ""}`, "data-card": a.id, "data-frag": String(a.fragment), "aria-label": titol },
      el("div", { class: "note-head" }, el("span", { class: "note-title", text: titol }), del),
      quote(a.cita), ta);
    card.addEventListener("mouseenter", () => activar(a.id));
    return card;
  });
}

const ambCites = (node) => linkCitations(node, (E.item || E.ex).tema);

function notesResultat(r, anotacions) {
  const cards = [];
  for (const [k, err] of r.errors.entries()) {
    const best = millor(r, err);
    const mine = best && anotacions.find((a) => a.id === best.id);
    const found = !!best;
    const card = el("section", { class: "note", "data-frag": String(err.fragment), "data-card": `err-${err.id}` },
      el("p", { class: "note-title", text: `${perParts() ? `Part ${r.part}` : `Error ${k + 1}`}. ${TIPUS_ERROR[err.tipus] || err.tipus}` }),
      verdicte(...estatError(best)));

    if (found || revelat(err.id)) {
      card.append(quote(err.cita),
        math(el("p", { text: err.explicacio })),
        el("div", { class: "note-block" }, el("span", { class: "note-label", text: "Correcció" }), math(el("p", { text: err.correccio }))));
      if (mine && mine.comentari.trim()) {
        card.append(el("div", { class: "note-block" }, el("span", { class: "note-label", text: "La teva explicació" }),
          math(el("p", { class: "note-student", text: mine.comentari }))));
      }
      if (best?.feedback) card.append(math(el("p", { text: best.feedback })));
    } else {
      card.append(el("p", { class: "muted", text: `És al paràgraf ${err.fragment}.` }));
      if (E.pistes.has(err.id)) card.append(math(el("p", { class: "hint-text", text: err.pista })));
      // Free here: the nota is already given.
      const pista = E.pistes.has(err.id) ? null : boto("Pista", () => { E.pistes.add(err.id); renderRail(); focusNota(err.id); }, "btn small");
      const mostra = boto("Mostra l'error", () => { E.revelats.add(err.id); paintHighlights(); renderRail(); focusNota(err.id); }, "btn small");
      card.append(el("div", { class: "note-actions" }, pista, mostra));
    }
    cards.push(card);
  }
  for (const a of r.anotacions.filter((x) => x.error === "cap")) {
    // A stored grading can carry ids that are not this page's marks (e.g. graded from another tab): show the
    // server's verdict without the local quote instead of failing.
    const mine = anotacions.find((x) => x.id === a.id);
    const card = el("section", { class: "note", "data-card": a.id },
      el("p", { class: "note-title", text: mine ? `La teva marca, paràgraf ${mine.fragment}` : "Una marca teva" }),
      verdicte("neutral", "Aquí no hi ha cap error"),
      mine ? quote(mine.cita) : null,
      a.feedback ? math(el("p", { text: a.feedback })) : null);
    if (mine) card.dataset.frag = String(mine.fragment);
    cards.push(card);
  }
  return cards.map(ambCites);
}

function focusNota(errId) {
  // The button that was pressed has gone: the focus stays in its note.
  const n = E.notes.find((x) => x.dataset.card === `err-${errId}`);
  if (!n) return;
  n.tabIndex = -1;
  (n.querySelector("button") || n).focus({ preventScroll: true });
}

function alignRail() {
  // On the desk each note sits next to its paragraph, pushed down to avoid overlaps (like doc comments).
  const rail = $("#er-rail");
  const paper = $("#er-paper");
  if (!rail || !paper) return;
  if (notesSotaText()) {
    for (const n of E.notes) n.style.top = "";
    rail.style.minHeight = "";
    return;
  }
  const base = rail.getBoundingClientRect().top;
  const items = E.notes.filter((n) => n.classList.contains("note")).map((c) => {
    const target = paper.querySelector(`.tok[data-ann="${c.dataset.card}"]`) || paper.querySelector(`.frag[data-frag="${c.dataset.frag}"]`);
    return { c, want: target ? target.getBoundingClientRect().top - base - 8 : 0 };
  }).sort((x, y) => x.want - y.want);
  let y = 0;
  for (const it of items) {
    const top = Math.max(it.want, y);
    it.c.style.top = `${top}px`;
    y = top + it.c.offsetHeight + 8;
  }
  rail.style.minHeight = items.length ? `${y + 24}px` : "";
}

window.addEventListener("resize", () => requestAnimationFrame(alignRail));
ESTRET.addEventListener("change", posaNotes);
$("#view-errades").addEventListener("dockchange", (e) => {
  // Only when the dock opens or closes: a change of tab moves nothing.
  const obert = !!e.detail.open;
  if (obert === posaNotes.dock) return;
  posaNotes.dock = obert;
  posaNotes();
});
// The fonts change the height of the paragraphs after the first paint.
document.fonts?.ready.then(() => alignRail());
