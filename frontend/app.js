"use strict";

const $ = (sel) => document.querySelector(sel);

const LABELS = {
  desorientacio: { en_cami: "en camí", dubte_puntual: "dubte puntual", encallat: "encallat", perdut: "perdut" },
  desorientacioClass: { en_cami: "ok", dubte_puntual: "blue", encallat: "warn", perdut: "bad" },
  intencio: {
    mostra_treball: "mostra treball", demana_pista: "demana pista", demana_solucio: "demana la solució",
    pregunta_conceptual: "pregunta conceptual", proposa_resultat: "proposa resultat",
    fora_de_tema: "fora de tema", frustracio: "frustració",
  },
  accio: {
    redirigir: "redirigir", tancar: "tancar", despres_de_tancar: "després de tancar", demanar_raonament: "demanar raonament", demanar_intent: "demanar un intent", mostrar_conclusio: "mostrar conclusió", demanar_justificacio: "demanar justificació",
    demanar_conclusio: "demanar conclusió", questionar_error: "qüestionar error",
    questionar_resultat: "qüestionar resultat", explicar_concepte: "explicar concepte",
    validar_i_avancar: "validar i avançar", pista: "pista", mostrar_pas: "mostrar pas",
  },
  moviment: { Generic: "genèric", Probing: "pregunta", Focus: "enfoca", Telling: "explica" },
  estat: { no_iniciat: "no iniciat", en_curs: "en curs", completat: "completat", erroni: "erroni" },
  estatIcona: { no_iniciat: "neutral", en_curs: "warn", completat: "ok", erroni: "bad" },
};

const state = { session: null, photo: null };

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else node.setAttribute(k, v);
  }
  for (const c of children) if (c != null) node.append(c);
  return node;
}

function math(node) {
  if (window.renderMathInElement) {
    renderMathInElement(node, {
      delimiters: [
        { left: "$$", right: "$$", display: true },
        { left: "$", right: "$", display: false },
        { left: "\\(", right: "\\)", display: false },
      ],
      throwOnError: false,
    });
    italics(node);
    punctuation(node);
  }
  return node;
}

// A line may break between an inline formula and the comma after it: KaTeX's boxes are inline-blocks. The punctuation that
// touches a formula moves next to its last box (or first, for an opening parenthesis), in a span that does not break; the
// formula itself still breaks between its boxes. The box is hidden from screen readers, so they get their own copy.
function punctuation(node) {
  for (const k of node.querySelectorAll(".katex")) {
    const host = k.parentElement;  // the span auto-render makes for each formula
    const boxes = k.querySelectorAll(".katex-html > .base");
    if (!boxes.length || host.matches(".katex-display") || host.childNodes.length > 1) continue;
    const prev = host.previousSibling, next = host.nextSibling;
    const before = prev?.nodeType === Node.TEXT_NODE ? /[(«¿¡[]+$/.exec(prev.data)?.[0] : null;
    const after = next?.nodeType === Node.TEXT_NODE ? /^[.,;:)!?»\]]+/.exec(next.data)?.[0] : null;
    const glue = (box) => {
      const nb = el("span", { class: "nb" });
      box.replaceWith(nb);
      nb.append(box);
      return nb;
    };
    const mark = (text) => el("span", { class: "nb-mark", text });
    let nb = null;
    if (before) {
      nb = glue(boxes[0]);
      nb.prepend(mark(before));
      prev.data = prev.data.slice(0, -before.length);
      host.before(el("span", { class: "sr", text: before }));
    }
    if (after) {
      const last = boxes[boxes.length - 1];
      (nb && boxes.length === 1 ? nb : glue(last)).append(mark(after));
      next.data = next.data.slice(after.length);
      host.after(el("span", { class: "sr", text: after }));
    }
  }
}

// The collection and the notes also write *term* and **term**, sometimes with formulas inside: the pieces of a text, before
// math(). Only for them: in what a student writes, an asterisk is a product.
function asteriscs(text) {
  const trossos = [];
  let last = 0;
  for (const m of text.matchAll(/\$\$[\s\S]*?\$\$|\$[^$]*\$|\*\*(.+?)\*\*|\*([^*\s](?:[^*]*[^*\s])?)\*/g)) {
    if (m[1] === undefined && m[2] === undefined) continue;  // a formula, whole
    trossos.push(text.slice(last, m.index), el(m[1] ? "strong" : "em", { text: m[1] || m[2] }));
    last = m.index + m[0].length;
  }
  return [...trossos, text.slice(last)];
}

// A statement of the collection: a blank line separates paragraphs, the lines that start with "- " are a list and each
// $$…$$ is a block of its own, as wide as the sheet (the text around it keeps to the measure).
function prose(text, cls = "") {
  const box = el("div", { class: `prose ${cls}`.trim() });
  for (const block of (text || "").split(/\n\s*\n/)) {
    let list = null, par = [];
    const flush = () => {
      for (const chunk of par.join("\n").split(/(\$\$[\s\S]*?\$\$)/)) {
        if (chunk.trim()) box.append(el(chunk.startsWith("$$") ? "div" : "p", {}, ...asteriscs(chunk.trim())));
      }
      par = [];
    };
    for (const line of block.split("\n")) {
      const punt = /^\s*- (.*)/.exec(line);
      if (punt) {
        flush();
        if (!list) box.append(list = el("ul"));
        list.append(el("li", {}, ...asteriscs(punt[1])));
      } else {
        list = null;
        par.push(line);
      }
    }
    flush();
  }
  return math(box);
}

// Content marks emphasis as _term_. Applied after KaTeX has taken the formulas, to the plain text only, so an
// underscore inside math (x_1, a_n) is never touched; the underscores must sit at word boundaries.
const EMPHASIS = /(^|[^\p{L}\p{N}_])_([^_\s](?:[^_]*[^_\s])?)_(?![\p{L}\p{N}_])/gu;
function italics(node) {
  const texts = [];
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT, {
    acceptNode: (t) => t.parentElement?.closest(".katex, code, pre") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  });
  for (let t = walker.nextNode(); t; t = walker.nextNode()) if (t.data.includes("_")) texts.push(t);
  for (const t of texts) {
    const parts = [];
    let last = 0;
    for (const m of t.data.matchAll(EMPHASIS)) {
      const start = m.index + m[1].length;
      parts.push(t.data.slice(last, start), el("em", { text: m[2] }));
      last = start + m[2].length + 2;
    }
    if (parts.length) t.replaceWith(...parts, t.data.slice(last));
  }
}

function tex(src, display = false) {
  const span = el("span");
  if (window.katex) katex.render(src, span, { throwOnError: false, displayMode: display });
  else span.textContent = src;
  return span;
}

// Professor key: open the app once with #prof=<key> and it is remembered in this browser. In the fragment, not the
// query: a fragment never reaches the server or its access log. It is then taken out of the address.
const clauDeLaUrl = (() => {
  const m = /^#prof=(.+)$/.exec(location.hash);
  if (!m) return "";
  const k = decodeURIComponent(m[1]);
  try { localStorage.setItem("clauProfessor", k); } catch { /* private mode: key only for this load */ }
  history.replaceState(history.state, "", `${location.pathname}${location.search}#/`);
  return k;
})();
function clauProfessor() {
  try { return localStorage.getItem("clauProfessor") || clauDeLaUrl; }
  catch { return clauDeLaUrl; }
}
function sortirModeProfessor() {
  try { localStorage.removeItem("clauProfessor"); } catch { /* storage unavailable: the key only lived in this load */ }
  location.reload();
}

// Entering from Atenea: the page of the launch leaves a token in sessionStorage. It is this tab's identity, kept only
// while the tab lives (a shared computer must not remember the previous student), and it never comes from an address.
// A token this tab has not worked with yet is a new entry: another student may be entering in the same tab.
let tokenEntrada = (() => {
  try {
    const t = sessionStorage.getItem("tokenEntrada") || "";
    if (t && sessionStorage.getItem("tokenFeina") !== t) {
      oblidaFeina();
      sessionStorage.setItem("tokenFeina", t);
    }
    return t;
  } catch { return ""; }
})();
function oblidaEntrada() {
  tokenEntrada = "";
  try { sessionStorage.removeItem("tokenEntrada"); } catch { /* storage unavailable: nothing was kept */ }
}

async function surtActivitat() {
  try { await api("/api/acces", { method: "DELETE" }); } catch { /* it ends by itself: forgetting it here is what matters */ }
  oblidaEntrada();
  oblidaFeina();
  location.reload();
}

/* What this tab remembers of the student's work: the last exercise opened (home's «Continua»), the message not sent yet
   in each exercise, the one sent that the server has not answered, its conversation (the server keeps it; here only which one it is) and whether it is finished.
   sessionStorage, like the token: it goes with the tab, and a new entry clears it, whatever each activity kept there.
   localStorage holds only settings, never work: it stays for whoever uses the browser next. */
function oblidaFeina() {
  try {
    for (const k of Object.keys(sessionStorage)) if (k !== "tokenEntrada") sessionStorage.removeItem(k);
  } catch { /* storage unavailable: nothing was kept */ }
}
// The drafts of Cert o fals and Contraexemples used to be in localStorage: those left there may be another student's.
try {
  for (const k of Object.keys(localStorage)) if (/^c[ef]:/.test(k)) localStorage.removeItem(k);
} catch { /* storage unavailable: there are none */ }
function desaText(clau, text) {
  try {
    if (text.trim()) sessionStorage.setItem(clau, text);
    else sessionStorage.removeItem(clau);
  } catch { /* storage unavailable: the text stays in the box */ }
}
function llegeixText(clau) {
  try { return sessionStorage.getItem(clau) || ""; } catch { return ""; }
}
const desaEsborrany = (exId, text) => desaText(`esborrany:${exId}`, text);
const llegeixEsborrany = (exId) => llegeixText(`esborrany:${exId}`);
const desaEnviant = (exId, text) => desaText(`enviant:${exId}`, text);
const llegeixEnviant = (exId) => llegeixText(`enviant:${exId}`);
// A message that was not sent goes back to the box, before whatever the student has written since.
const abansDe = (text, escrit) => [text, escrit].filter((t) => t.trim()).join("\n\n");
function desaSessio(exId, id) {
  try {
    if (id) sessionStorage.setItem(`sessio:${exId}`, id);
    else sessionStorage.removeItem(`sessio:${exId}`);
  } catch { /* storage unavailable: a reload starts a new conversation */ }
}
function llegeixSessio(exId) {
  try { return sessionStorage.getItem(`sessio:${exId}`) || ""; } catch { return ""; }
}
function desaAcabat(exId) {
  try { sessionStorage.setItem(`acabat:${exId}`, "1"); } catch { /* storage unavailable: the sheet shows no mark */ }
}
function acabat(exId) {
  try { return sessionStorage.getItem(`acabat:${exId}`) === "1"; } catch { return false; }
}
function desaUltimExercici(ex) {
  // Only where it is: the statement is read again from the list.
  try { sessionStorage.setItem("ultimExercici", JSON.stringify({ llista: ex.llista, id: ex.id, problema: ex.problema })); }
  catch { /* storage unavailable: home shows no «Continua» */ }
}
function ultimExercici() {
  try { return JSON.parse(sessionStorage.getItem("ultimExercici") || "null"); } catch { return null; }
}

function capcaleres() {
  const h = { "Content-Type": "application/json", "X-Clau-Professor": clauProfessor() };
  if (tokenEntrada) h.Authorization = `Bearer ${tokenEntrada}`;
  return h;
}

// What the student reads when a call fails. A 422 is a text the server does not accept: its own wording is for developers.
const ERRORS_HTTP = {
  429: "Massa peticions seguides. Espera un minut i torna-ho a provar.",
  500: "Hi ha hagut un error. Torna-ho a provar d'aquí a una estona.",
  502: "No s'ha pogut obtenir la resposta. Torna-ho a provar.",
  503: "El servei no està disponible. Torna-ho a provar d'aquí a una estona.",
  504: "La resposta ha trigat massa. Torna-ho a provar.",
};

function missatgeError(status, detail) {
  // A 500 or a 502 is a fault: what the server says of it is technical. The rest say what happened and what to do.
  if (status === 500 || status === 502) return ERRORS_HTTP[status];
  if (Array.isArray(detail)) return "El text és massa llarg o té caràcters que no es poden enviar.";
  if (typeof detail === "string" && detail) return detail;
  return ERRORS_HTTP[status] || `Hi ha hagut un error (${status}). Torna-ho a provar.`;
}

async function api(path, options = {}) {
  let res;
  try {
    res = await fetch(path, {
      headers: capcaleres(),
      ...options,
    });
  } catch {
    const err = new Error("No hi ha connexió amb el servidor. Comprova la xarxa i torna-ho a provar.");
    err.status = 0;
    throw err;
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401) {  // the session from Atenea ended: the server's message says so
      oblidaEntrada();
      CONFIG = null;  // the next page asks again what this viewer may do
    }
    const err = new Error(missatgeError(res.status, data.detail));
    err.status = res.status;
    // A refusal, not a failure: trying again at once changes nothing. Of the 429, only the day's limit says until when.
    err.refusal = res.status === 403 || res.status === 409 || (res.status === 429 && res.headers.has("Retry-After"));
    throw err;
  }
  return data;
}

/* ---------- Views & routing ---------- */

const VIEWS = ["landing", "exercicis", "llistes", "llista", "exercici", "errades", "teoria", "mapa", "professor", "visual", "afirmacions", "contraexemples", "ordena", "error"];
let CONFIG = null;  // /api/config, loaded once by route()
let PROFESSOR = false;  // set from /api/config: only professors get the panel, solutions and traces
let POT_GENERAR = false;  // set from /api/config: may this viewer start a paid generation (TUTOR_GENERACIO)
const cache = { llistes: null, llista: {}, teoria: null };

/* ---------- Links to the course notes ---------- */

async function getTeoria() {
  cache.teoria ??= await api("/api/teoria");
  return cache.teoria;
}

function ensureTeoriaIndex() {
  // Citations still render as plain text when the notes can't be loaded.
  return getTeoria().then((t) => t.byKey || indexTeoria(t)).catch(() => null);
}

// "Teorema 12 del Tema 3", "Definició 6 (Tema 2)", "la proposició 10 del tema 2"; tema optional (defaults to the exercise's).
const CITA = /\b(Definició|Teorema|Proposició|Lema|Corol·lari|Observació|Exemple|Exercici|Nota)\s+(\d+)(?:\s*\([a-z]\))?(?:\s*\((?:del\s+)?tema\s+(\d{1,2})\)|\s+del\s+tema\s+(\d{1,2}))?/gi;

function linkCitations(node, defaultTema) {
  // Turns citations of the notes inside rendered text into links: a click opens the result beside the work (estudi.js), the
  // address is the PDF at its page. What the student wrote or marked stays as it is.
  const byKey = cache.teoria?.byKey;
  if (!byKey) return node;
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT, {
    acceptNode: (t) => t.parentElement.closest(".katex, a, button, .note-student, .note-quote") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
  });
  const texts = [];
  while (walker.nextNode()) texts.push(walker.currentNode);
  for (const t of texts) {
    const s = t.nodeValue;
    CITA.lastIndex = 0;
    if (!CITA.test(s)) continue;
    CITA.lastIndex = 0;
    const frag = document.createDocumentFragment();
    let last = 0;
    for (const m of s.matchAll(CITA)) {
      const tema = Number(m[3] || m[4] || defaultTema);
      if (m[1] === "exercici") continue;  // in lower case it is one of the collection, not of the notes
      const tipus = m[1][0].toUpperCase() + m[1].slice(1).toLowerCase();
      const item = byKey[`${tipus} ${m[2]}|${tema}`];  // the type must match: "Teorema 17" is not "Proposició 17"
      if (!item || item.id === estudi?.reservat) continue;  // the result under review is the answer key
      frag.append(s.slice(last, m.index));
      frag.append(el("a", { class: "cita", "data-id": item.id, href: item.pdf, target: "_blank", rel: "noopener",
        title: `${item.etiqueta}${item.nom ? `: ${item.nom}` : ""}, pàg. ${item.pagina}`, text: m[0] }));
      last = m.index + m[0].length;
    }
    if (!last) continue;
    frag.append(s.slice(last));
    t.replaceWith(frag);
  }
  return node;
}

function relinkCitations(root) {
  // The citations of the notes already on screen under `root`, after the result under review has changed (`reservat`): the
  // links to it go back to text, and what was text because of it becomes a link.
  for (const box of root.querySelectorAll("[data-cites]")) {
    for (const a of box.querySelectorAll("a.cita")) if (a.dataset.id === estudi?.reservat) a.replaceWith(a.textContent);
    box.normalize();
    linkCitations(box, Number(box.dataset.cites));
  }
}

function indexTeoria(data) {
  data.byKey = {};
  // etiqueta = "Teorema 12 (Tema 3)" -> key "Teorema 12|3"
  for (const t of data.temes) for (const it of t.items) if (it.num != null) data.byKey[`${it.etiqueta.split(" (")[0]}|${it.tema}`] = it;
  return data;
}

/* ---------- Theory ---------- */

// Search without accents or case: «definicio» finds «Definició».
function plana(s) { return s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase(); }

function resultatTeoria(it) {
  // One row of the notes; its statement is read and shown in place when the row opens.
  const body = el("div", { class: "result-body", "data-cites": it.tema });
  const d = el("details", { class: "result" },
    el("summary", {},
      el("span", { class: "result-label", text: etiquetaCurta(it.etiqueta) }),
      math(el("span", { class: "result-name", text: it.nom || "" })),
      it.pagina ? el("span", { class: "result-page", text: `pàg. ${it.pagina}` }) : null),
    body);
  llegeixEnObrir(d, body, it);
  return d;
}

function llegeixEnObrir(d, body, it) {
  // The text of a result is read the first time its row or card opens.
  let carregat = false;
  const llegeix = async () => {
    if (!d.open || carregat) return;
    carregat = true;
    body.replaceChildren(carregant());
    try {
      body.replaceChildren(...theoryContent(await api(`/api/teoria/${it.id}`)));
    } catch (err) {
      carregat = false;  // opening it again asks again
      body.replaceChildren(el("p", { class: "error-text", role: "alert", text: err.message }),
        boto("Torna-ho a provar", llegeix, "btn small"),
        ...(it.pdf ? [el("a", { class: "theory-src", href: it.pdf, target: "_blank", rel: "noopener", text: "Obre els apunts (PDF)" })] : []));
    }
  };
  d.addEventListener("toggle", llegeix);
}

async function viewTeoria() {
  show("teoria");
  crumbs([["Inici", "#/"], ["Teoria", null]]);
  const root = $("#view-teoria");
  const req = routeReq;
  root.replaceChildren(carregant());
  const data = await getTeoria();
  if (!data.byKey) indexTeoria(data);  // the results cite each other
  if (req !== routeReq) return;

  const cerca = el("input", { type: "search", class: "field", id: "teoria-cerca", placeholder: "Cerca un resultat", "aria-label": "Cerca un resultat", autocomplete: "off" });
  const cap = el("p", { class: "muted hidden", role: "status", text: "Cap resultat." });
  const files = [];
  const temes = data.temes.map((t) => {
    const titols = Object.fromEntries((t.seccions || []).map((s) => [String(s.id), s.titol]));
    const seccions = new Map();
    for (const it of t.items) {
      if (it.num == null) continue;
      if (!seccions.has(it.seccio)) seccions.set(it.seccio, []);
      seccions.get(it.seccio).push(it);
    }
    const blocs = [...seccions].map(([sec, items]) => {
      const rows = items.map((it) => {
        const row = resultatTeoria(it);
        row.append(el("p", { class: "result-map" }, el("a", { href: `#/teoria/mapa/${it.id}`, text: "En què es recolza i on es fa servir" })));
        files.push({ row, clau: plana(`${it.etiqueta} ${it.nom || ""}`) });
        return row;
      });
      return el("section", { class: "result-section" },
        el("h3", {}, math(el("span", { text: titols[sec] ? `${sec} ${titols[sec]}` : sec || "" }))), ...rows);
    });
    return el("details", { class: "topic" },
      el("summary", {}, el("h2", {}, math(el("span", { text: `Tema ${t.tema}. ${t.titol}` })))),
      el("p", { class: "links" },
        el("a", { href: t.pdf, target: "_blank", rel: "noopener", text: "Apunts (PDF)" }),
        el("a", { href: `#/exercicis/tema-${t.tema}`, text: "Exercicis del tema" })),
      ...blocs);
  });

  let abans = null;  // which topics were open before searching
  cerca.addEventListener("input", () => {
    const q = plana(cerca.value.trim());
    if (q && !abans) abans = temes.map((t) => t.open);
    for (const { row, clau } of files) row.classList.toggle("hidden", !!q && !clau.includes(q));
    let trobats = 0;
    temes.forEach((t, i) => {
      for (const s of t.querySelectorAll(".result-section")) {
        const n = s.querySelectorAll(".result:not(.hidden)").length;
        s.classList.toggle("hidden", !n);
        trobats += n;
      }
      const hiHa = !!t.querySelector(".result:not(.hidden)");
      t.classList.toggle("hidden", !hiHa);
      t.open = q ? hiHa : abans ? abans[i] : t.open;
    });
    if (!q) abans = null;
    cap.classList.toggle("hidden", trobats > 0);
  });

  root.replaceChildren(
    el("header", { class: "page-head" },
      el("h1", { class: "title", text: "Teoria" }),
      el("div", { class: "tools" }, cerca,
        el("a", { class: "btn small", href: "#/teoria/mapa", text: "Mapa del curs" }),
        el("a", { class: "btn small", href: data.problemes_pdf, target: "_blank", rel: "noopener", text: "Col·lecció de problemes (PDF)" }))),
    cap, ...temes);
}

/* ---------- Shell ---------- */

// Two ways to practise the same exercise lists.
const MODES = {
  exercicis: { label: "Exercicis", title: "Exercicis" },
  errades: { label: "Troba l'error", title: "Resolucions" },
};

// A workspace fills the window: the sheet and the dock scroll inside, the document does not.
function workspace(on) { document.body.classList.toggle("workspace", on); }

function show(view) {
  for (const v of VIEWS) $(`#view-${v}`).classList.toggle("hidden", v !== view);
  workspace(view === "exercici");
  if (view !== "exercici") tancaEstudi();
  $("#nav-professor").classList.toggle("hidden", !PROFESSOR);
  $("#avis-entrada").classList.toggle("hidden", !CONFIG?.cal_entrar);
  const acces = CONFIG?.acces;
  $("#activitat").classList.toggle("hidden", !acces);
  $("#sortir-activitat").classList.toggle("hidden", !acces);
  $("#activitat").textContent = acces ? `${acces.activitat || "Atenea"}${acces.rol === "professor" ? " (professorat)" : ""}` : "";
  // Demo mode makes everyone a professor without a key: there is nothing to sign out of.
  $("#sortir-prof").classList.toggle("hidden", !(PROFESSOR && clauProfessor()));
}

function crumbs(items) {
  // The topbar leads to every activity, so the path is shown only where there is a level between the activity and the page.
  const path = items.filter(([, href]) => href !== "#/");
  const nav = $("#crumbs");
  nav.classList.toggle("hidden", path.length < 3);
  nav.replaceChildren(...path.map(([label, href]) =>
    href ? el("a", { href, text: label }) : el("span", { "aria-current": "page", text: label })));
  const last = items.at(-1)?.[0];
  document.title = last && path.length ? `${last} – Tutor socràtic` : "Tutor socràtic";
}

function marcaNav(mode) {
  for (const a of document.querySelectorAll("#nav a")) {
    if (a.dataset.mode === mode) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
}

function menu(open) {
  $("#nav").classList.toggle("open", open);
  $("#menu-btn").setAttribute("aria-expanded", String(open));
}
$("#menu-btn").addEventListener("click", () => menu(!$("#nav").classList.contains("open")));
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !$("#nav").classList.contains("open")) return;
  e.preventDefault();  // it closes the menu and nothing else
  menu(false);
  $("#menu-btn").focus();
});
document.addEventListener("pointerdown", (e) => {
  if ($("#nav").classList.contains("open") && !e.target.closest(".topbar")) menu(false);
});

/* ---------- Statements and theory items ---------- */

function enunciat(ex, display = false) {
  // Pure-LaTeX statements render with KaTeX directly; prose statements carry $...$ math.
  return ex.format === "latex" ? tex(ex.enunciat, display) : prose(ex.enunciat);
}

function indicacio(ex) {
  return ex.indicacio && !ex.enunciat.includes(ex.indicacio)
    ? math(el("p", { class: "hint", text: `Indicació: ${ex.indicacio}` }))
    : null;
}

function statement(ex, display = false, full = false) {
  // `full` prepends the problem's shared preamble (sub-parts only make sense with it).
  const own = enunciat(ex, display);
  if (!full) return own;
  const hint = indicacio(ex);
  if (!ex.preambul) return hint ? el("div", { class: "statement-full" }, own, hint) : own;
  return el("div", { class: "statement-full" },
    prose(ex.preambul, "preambul"),
    ex.apartat ? el("div", { class: "apartat" }, el("span", { class: "apartat-label", text: `(${ex.apartat})` }), own) : own,
    hint);
}

function theoryText(text) {
  // The notes describe their figures in a line "[Figura: …]": it reads as the caption of a figure that is in the PDF.
  return text.split(/^[ \t]*\[Figura: (.*)\][ \t]*$/m).map((part, i) => {
    if (i % 2) return math(el("p", { class: "theory-figure", text: `Figura dels apunts: ${part}` }));
    return part.trim() ? prose(part.trim(), "theory-text") : null;
  });
}

function theoryContent(item) {
  // Statement, proof (if any) and link to the notes of an item.
  const body = el("div", {}, ...theoryText(item.enunciat));
  if (item.demostracio) {
    body.append(el("details", { class: "theory-proof" },
      el("summary", { text: "Demostració" }), ...theoryText(item.demostracio)));
  }
  body.append(el("a", { class: "theory-src", href: item.pdf, target: "_blank", rel: "noopener",
    text: `Apunts del Tema ${item.tema}${item.pagina ? `, pàg. ${item.pagina}` : ""}` }));
  linkCitations(body, item.tema);
  return [...body.childNodes];
}

function theoryCard(item, open = false) {
  // One item of the course notes: label + name, expandable to its statement (and proof, if any).
  const d = el("details", { class: "theory-card" },
    el("summary", {}, el("span", { class: "theory-label", text: item.etiqueta }),
      item.nom ? math(el("span", { class: "theory-name", text: ` ${item.nom}` })) : null),
    el("div", { class: "theory-body", "data-cites": item.tema }, ...theoryContent(item)));
  if (open) d.open = true;
  return d;
}

function theoryPopup(title, items) {
  // For the pages without a dock: closes with Esc, the × button or a click on the backdrop.
  let dlg = $("#theory-dialog");
  if (!dlg) {
    dlg = el("dialog", { id: "theory-dialog", class: "dialog", "aria-labelledby": "theory-dialog-title" });
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
    document.body.append(dlg);
  }
  const close = el("button", { type: "button", class: "icon-btn", "aria-label": "Tanca", text: "×" });
  close.addEventListener("click", () => dlg.close());
  dlg.replaceChildren(
    el("div", { class: "dialog-head" }, el("h2", { id: "theory-dialog-title" }, math(el("span", { text: title }))), close),
    el("div", { class: "dialog-body course" }, ...items.map((it) => cartaTeoria(it, items.length === 1))));
  if (!dlg.open) dlg.showModal();  // a citation inside the dialog takes its place
}

function openTheory(title, items) {
  // Beside the work where there is a study dock; elsewhere, in a dialog.
  if (estudi) estudi.mostra(items);
  else theoryPopup(title, items);
}

function theoryButton(label, title, items, cls = "link-btn") {
  const b = el("button", { type: "button", class: cls, text: label });
  b.addEventListener("click", () => openTheory(title, items));
  return b;
}

/* ---------- The index of the collection ---------- */

async function getLlistes() {
  cache.llistes ??= await api("/api/llistes");
  return cache.llistes;
}

async function getLlista(id) {
  cache.llista[id] ??= await api(`/api/llistes/${id}`);
  return cache.llista[id];
}

function anella() {
  // The ring a student draws around a number of the sheet: the exercise in hand.
  const t = document.createElement("template");
  t.innerHTML = '<svg class="ring" viewBox="0 0 36 36" preserveAspectRatio="none" aria-hidden="true"><path d="M24 4.2C15 1.6 4.6 7.6 3.6 17.4 2.6 27.4 11.6 33.4 20 32.6 28.6 31.8 34 24.6 32.6 16 31.4 8.6 24 2.6 14.6 4.4"/></svg>';
  return t.content.firstElementChild;
}

function numeros(label, items, actual) {
  // items: [{ text, href | onClick, title }]; one without href or onClick is plain text.
  return el("nav", { class: "nums", "aria-label": label }, ...items.map(({ text, href, onClick, title }) => {
    const attrs = { ...(title ? { title } : {}), ...(text === actual ? { "aria-current": "true" } : {}) };
    const n = href ? el("a", { href, ...attrs }) : onClick ? el("button", { type: "button", ...attrs }) : el("span", attrs);
    if (onClick) n.addEventListener("click", onClick);
    n.append(el("span", {}, text === actual ? anella() : null, text));
    return n;
  }));
}

function rang(n) { return Array.from({ length: n }, (_, i) => i + 1); }

function indexTema(l, files, actual) {
  return el("section", { class: "index-topic" },
    el("h2", {},
      el("span", { class: "hang", "aria-hidden": "true", text: String(l.tema ?? "") }),
      el("a", { href: files.href }, el("span", { class: "sr", text: `${l.etiqueta}. ` }), math(el("span", { text: l.titol }))),
      el("span", { class: "index-count", text: `${l.n_exercicis} exercicis` })),
    numeros(`Exercicis del ${l.etiqueta}`, files.items, actual));
}

// What there is to practise, each with a line of what the student will find inside, and what there is to look things up in.
// The samples are drawn, not read: a screen reader has the name and the description.
const PRACTICA = [
  ["Exercicis", "#/exercicis", "Resol la col·lecció amb un tutor que pregunta i dona pistes.",
    () => el("span", { class: "nums" }, ...["6", "7", "8", "9"].map((n) => el("span", {}, el("span", {}, n === "7" ? anella() : null, n))))],
  ["Troba l'error", "#/errades", "Marca què falla en una resolució o en una demostració.",
    () => el("span", {}, tex("\\partial_x(x^2y)=\\,"), el("span", { class: "sample-wrong" }, tex("2x")))],
  ["Cert o fals", "#/afirmacions", "Decideix si cada afirmació és certa i justifica-ho.",
    () => el("span", { class: "seg" }, el("span", { text: "Cert" }), el("span", { text: "Fals" }))],
  ["Contraexemples", "#/contraexemples", "Escriu una funció amb propietats que semblen incompatibles.",
    () => el("span", { class: "sample-props" }, verdicte("ok", "contínua"), verdicte("bad", "diferenciable"))],
  ["Ordena la demostració", "#/ordena", "Refés una demostració dels apunts amb les línies barrejades.",
    () => el("span", { class: "sample-lines" }, "2", tex("(f\\circ\\alpha)'(0)=0"), "1", tex("\\alpha(0)=a"))],
];
const CONSULTA = [
  ["Visualitzador", "#/visual", "Gràfica, corbes de nivell i punts crítics d'una funció."],
  ["Teoria", "#/teoria", "Els resultats dels apunts, per temes."],
  ["Mapa del curs", "#/teoria/mapa", "Tots els resultats en un dibuix: què es recolza en què."],
];

async function continua() {
  // The last exercise opened in this tab, or null. One that no longer exists is forgotten.
  const ultim = ultimExercici();
  if (!ultim) return null;
  let l;
  try {
    l = await getLlista(ultim.llista);
  } catch (err) {
    if (err.status !== 404) throw err;
    l = null;
  }
  const ex = l?.exercicis.find((e) => e.id === ultim.id), fet = ex && acabat(ex.id);
  const seguent = fet && l.exercicis.slice(l.exercicis.indexOf(ex) + 1).find((e) => !acabat(e.id));
  if (!ex) {
    try { sessionStorage.removeItem("ultimExercici"); } catch { /* storage unavailable */ }
    return null;
  }
  // Finished, the way on is the next one of the list.
  const mostra = seguent || ex;
  return el("section", { class: "resume", "aria-label": seguent ? "Exercici següent" : "Últim exercici obert" },
    el("div", { class: "course" },
      el("p", { class: "resume-where", text: `${l.etiqueta}, exercici ${mostra.etiqueta}` }),
      el("div", { class: "resume-text" }, mostra.preambul ? prose(mostra.preambul) : null, enunciat(mostra))),
    el("a", { class: "btn primary", href: `#/exercicis/${l.id}/${mostra.id}`, text: seguent ? "Exercici següent" : fet ? "Torna-hi" : "Continua" }));
}

async function viewLanding() {
  show("landing");
  crumbs([]);
  const root = $("#view-landing");
  const req = routeReq;
  if (!root.hasChildNodes()) root.replaceChildren(el("div", { class: "home-sheet" }, carregant()));
  const [llistes, ultimBloc] = await Promise.all([getLlistes(), continua()]);
  if (req !== routeReq) return;
  // Which model answers is for whoever runs the session, not for students.
  let status = "";
  if (PROFESSOR && CONFIG.stages) {
    const models = [...new Set(Object.values(CONFIG.stages).map((s) => s.model))].join(", ");
    status = CONFIG.api_key ? `Model: ${models} (${CONFIG.provider})` : `Sense clau d'API (${CONFIG.provider}): el tutor no pot respondre.`;
  }
  root.replaceChildren(
    el("div", { class: "home-sheet" },
      el("h1", { class: "title", text: "Càlcul Diferencial" }),
      el("p", { class: "lede", text: "Practica els sis temes del curs, amb pistes i correccions." }),
      ultimBloc,
      el("ul", { class: "activities" }, ...PRACTICA.map(([nom, href, text, mostra]) => el("li", {},
        el("a", { href }, el("span", { class: "activity-name", text: nom }), el("span", { class: "activity-text", text }),
          el("span", { class: "sample", "aria-hidden": "true" }, mostra()))))),
      el("section", { class: "home-topics" }, el("h2", { text: "Exercicis per temes" }),
        el("ol", {}, ...llistes.map((l) => el("li", {},
          el("a", { href: `#/exercicis/${l.id}` }, el("span", { class: "topic-num", "aria-hidden": "true", text: String(l.tema ?? "") }),
            el("span", {}, el("span", { class: "sr", text: `${l.etiqueta}. ` }), math(el("span", { text: l.titol })))))))),
      el("section", { class: "home-topics" }, el("h2", { text: "Per consultar" }),
        el("ul", { class: "others" }, ...CONSULTA.map(([nom, href, text]) =>
          el("li", {}, el("a", { href, text: nom }), el("p", { text }))))),
      el("details", { class: "how" },
        el("summary", { text: "Com funciona" }),
        el("p", { text: "El tutor és una IA: compara el que escrius amb la solució i et guia amb preguntes i pistes." }),
        el("p", { text: "Els documents de Troba l'error i les afirmacions de Cert o fals els ha escrit una IA i els ha verificat una altra." }),
        el("p", { text: "Les respostes i les correccions es poden equivocar." })),
      status ? el("p", { class: "small muted", id: "api-status", text: status }) : null,
      el("footer", { class: "institution" },
        el("p", { text: "Facultat de Matemàtiques i Estadística" }), el("p", { text: "Universitat Politècnica de Catalunya" }))),
    ...[typeof figuraCorbes === "function" ? figuraCorbes() : null].filter(Boolean));
}

async function viewExercicisInici() {
  // The index of the collection: every topic with the numbers of its problems.
  show("exercicis");
  crumbs([["Inici", "#/"], ["Exercicis", null]]);
  const root = $("#view-exercicis");
  const req = routeReq;
  if (!root.hasChildNodes()) root.replaceChildren(carregant());
  const [llistes, ultimBloc] = await Promise.all([getLlistes(), continua()]);
  if (req !== routeReq) return;
  const ultim = ultimExercici();
  root.replaceChildren(
    el("header", { class: "page-head" }, el("h1", { class: "title", text: "Exercicis" })),
    ultimBloc || el("p", { class: "lede", text: "Tria un exercici de la col·lecció i resol-lo amb el tutor, pas a pas." }),
    ...llistes.map((l) => indexTema(l, {
      href: `#/exercicis/${l.id}`,
      items: rang(l.n_problemes).map((n) => ({ text: String(n), href: `#/exercicis/${l.id}/p${n}` })),
    }, ultim?.llista === l.id ? String(ultim.problema) : null)));
}

// {exercise id: {difficulty: n}} of «Resolucions».
const documentsPreparats = () => api("/api/errades/disponibles?format=per_parts");

function dificultatsPreparades(disp) {
  return DIFICULTATS.filter((d) => disp?.[d.id]).map((d) => d.label).join(", ");
}

// Troba l'error › Resolucions (#/errades/problemes) is a tab of Troba l'error: viewResolucions() is in errades.js.

/* ---------- One list: the problem sheet ---------- */

// A part takes the whole row of the sheet when it has a display formula or does not fit its column in one line: a formula is
// never cut. Measured once drawn, and again when the width or the fonts change.
function ajustaParts() {
  const root = $("#view-llista");
  if (!root.clientWidth) return;
  const parts = [...root.querySelectorAll(".part:not(.whole)")];
  root.classList.add("measuring");  // every body at its natural width, in one line (style.css)
  const fits = parts.map((p) => {
    const body = p.querySelector(".part-body"), box = p.getBoundingClientRect(), b = body.getBoundingClientRect();
    const ready = p.querySelector(".part-ready");
    const column = parseFloat(getComputedStyle(p.parentElement).gridTemplateColumns);
    const room = column - (b.left - box.left) - parseFloat(getComputedStyle(p).paddingRight)
      - (ready ? ready.offsetWidth + parseFloat(getComputedStyle(ready).marginLeft) : 0);
    return !body.querySelector(".katex-display") && b.width <= room;
  });
  root.classList.remove("measuring");
  parts.forEach((p, i) => p.classList.toggle("long", !fits[i]));
}
let partsWidth = 0;
new ResizeObserver(([e]) => {
  if (e.contentRect.width === partsWidth) return;  // only the width decides
  partsWidth = e.contentRect.width;
  ajustaParts();
}).observe($("#view-llista"));
document.fonts.addEventListener("loadingdone", ajustaParts);

async function viewLlista(mode, id, problema = null) {
  show("llista");
  const m = MODES[mode];
  const root = $("#view-llista");
  const req = routeReq;
  root.replaceChildren(carregant());
  const [l, llistes, preparats] = await Promise.all([getLlista(id), getLlistes(), mode === "errades" ? documentsPreparats() : null]);
  if (req !== routeReq) return;
  crumbs(mode === "errades"
    ? [["Inici", "#/"], [m.label, "#/errades"], [m.title, "#/errades/problemes"], [l.etiqueta, null]]
    : [["Inici", "#/"], ["Exercicis", "#/exercicis"], [l.etiqueta, null]]);

  const byId = Object.fromEntries(l.exercicis.map((e) => [e.id, e]));
  const ultim = mode === "exercicis" ? ultimExercici() : null;
  const actual = ultim?.llista === id ? String(ultim.problema) : null;

  const part = (ex) => {
    const llest = preparats ? dificultatsPreparades(preparats[ex.id]) : "";
    const attrs = { class: `part course${ex.apartat ? "" : " whole"}` };
    const body = [
      ex.apartat ? el("span", { class: "part-label", text: `(${ex.apartat})` }) : null,
      el("span", { class: "part-body" }, enunciat(ex)),
      llest ? el("span", { class: "part-ready", text: llest }) : null,
      mode === "exercicis" && acabat(ex.id) ? el("span", { class: "part-ready done", text: "Acabat" }) : null];
    // Nothing to open: text, not a link.
    if (preparats && !llest && !POT_GENERAR) return el("div", { ...attrs, title: "Encara no hi ha cap document" }, ...body);
    return el("a", { ...attrs, href: `#/${mode}/${id}/${ex.id}`, ...(actual && ex.id === ultim.id ? { "aria-current": "true" } : {}) }, ...body);
  };
  const problemes = l.problemes.map((p) => {
    const exs = p.exercicis.map((e) => byId[e]);
    const num = el("h2", { class: "problem-num" },
      el("span", { class: "sr", text: "Exercici " }), String(p.num) === actual ? anella() : null, String(p.num));
    return el("section", { class: "problem", id: `problema-${p.num}`, tabindex: "-1" }, num,
      el("div", {},
        p.preambul ? prose(p.preambul, "course problem-intro") : null,
        el("div", { class: "parts" }, ...exs.map(part)),
        p.font ? el("p", { class: "source", text: p.font }) : null));
  });
  const salta = (num) => {
    const s = $(`#problema-${num}`);
    if (!s) return;
    s.scrollIntoView({ block: "start" });
    s.focus({ preventScroll: true });
  };
  const apunts = el("a", { class: "btn small hidden", target: "_blank", rel: "noopener", text: "Apunts (PDF)" });
  root.replaceChildren(
    el("header", { class: "page-head" },
      el("h1", { class: "title" }, math(el("span", { text: `${l.etiqueta}. ${l.titol}` }))),
      el("div", { class: "tools" },
        el("nav", { class: "seg", "aria-label": "Tema" }, ...llistes.map((x) =>
          el("a", { href: `#/${mode}/${x.id}`, "aria-label": x.etiqueta, ...(x.id === id ? { "aria-current": "page" } : {}), text: String(x.tema ?? x.etiqueta) }))),
        apunts)),
    el("div", { class: "jump" }, numeros("Exercicis d'aquesta pàgina",
      l.problemes.map((p) => ({ text: String(p.num), onClick: () => salta(p.num) })), actual)),
    ...problemes);
  ajustaParts();
  if (problema != null) salta(problema);
  // The notes' index is not needed to read the list: the link appears when it arrives.
  ensureTeoriaIndex().then((t) => {
    const tema = t && cache.teoria.temes.find((x) => x.tema === l.tema);
    if (!tema) return;
    apunts.href = tema.pdf;
    apunts.classList.remove("hidden");
  });
}

/* ---------- The tutor's workspace ---------- */

// Each opening of an exercise gets a number: a slower earlier load never overwrites the one on screen.
let sessionReq = 0;

let panellTancat = false;  // the professor closed the dock in this page load

async function obreProblema(llistaId, num, req) {
  // #/exercicis/tema-2/p7: the first part of problem 7. The address becomes the exercise's own.
  const l = await getLlista(llistaId);
  if (req !== routeReq) return;
  const p = l.problemes.find((x) => x.num === num);
  if (!p) throw new Error(`${l.etiqueta} no té l'exercici ${num}.`);
  history.replaceState(history.state, "", `#/exercicis/${llistaId}/${p.exercicis[0]}`);
  await viewExercici(llistaId, p.exercicis[0]);
}

async function viewExercici(llistaId, exId) {
  const req = ++sessionReq;
  state.session = null;  // nothing is sent to (or lands in) the previous exercise while this one loads
  show("exercici");
  tancaEstudi();
  $("#work-path").replaceChildren();
  $("#partsel").replaceChildren();
  $("#dock-tools").replaceChildren();
  $("#statement").replaceChildren(carregant());
  $("#messages").replaceChildren();
  $("#progres").classList.add("hidden");
  ompleCompositor("");
  clearPhoto();
  const l = await getLlista(llistaId);
  if (req !== sessionReq) return;
  const ex = l.exercicis.find((e) => e.id === exId);
  crumbs([["Inici", "#/"], [l.etiqueta, `#/exercicis/${llistaId}`], [`Exercici ${ex?.etiqueta || exId}`, null]]);
  const i = l.problemes.findIndex((p) => p.exercicis.includes(exId));
  const salt = (p, text) => (p ? el("a", { href: `#/exercicis/${llistaId}/p${p.num}`, "aria-label": `${text}: exercici ${p.num}`, text }) : null);
  $("#work-path").replaceChildren(
    el("a", { class: "work-list", href: `#/exercicis/${llistaId}` },
      el("span", { text: l.etiqueta }), math(el("span", { class: "work-list-title", text: `. ${l.titol}` }))),
    el("span", { class: "work-next" }, salt(l.problemes[i - 1], "Anterior"), i >= 0 ? salt(l.problemes[i + 1], "Següent") : null));
  const parts = i >= 0 ? l.problemes[i].exercicis.map((id) => l.exercicis.find((e) => e.id === id)) : [];
  if (parts.length > 1) {
    $("#partsel").replaceChildren(...parts.map((p) => {
      const a = el("a", { href: `#/exercicis/${llistaId}/${p.id}`, "aria-label": `Apartat ${p.apartat}`, ...(p.id === exId ? { "aria-current": "page" } : {}) });
      if (p.id === exId) a.append(anella());
      a.append(p.apartat || p.etiqueta);
      return a;
    }));
    const actual = $("#partsel [aria-current]");
    if (actual) $("#partsel").scrollLeft = actual.offsetLeft - $("#partsel").clientWidth / 2;
  }
  $("#partsel").classList.toggle("hidden", parts.length < 2);
  pintaLlistaLateral(l, llistaId, exId);
  await startSession(exId, req);
}

function pintaLlistaLateral(l, llistaId, exId) {
  // Every exercise of the topic beside the sheet (style.css shows it on wide screens), the open one in view.
  const rail = $("#rail");
  const list = el("ol", { class: "rail-list" }, ...l.exercicis.map((e) => el("li", {},
    el("a", { class: "rail-ex", href: `#/exercicis/${llistaId}/${e.id}`, ...(e.id === exId ? { "aria-current": "page" } : {}) },
      el("span", { class: "rail-label", text: e.etiqueta }),
      el("span", { class: "rail-math course" }, statement(e))))));
  rail.replaceChildren(
    el("a", { class: "rail-head", href: `#/exercicis/${llistaId}` }, math(el("span", { text: `${l.etiqueta}. ${l.titol}` }))),
    list);
  if (!rail.offsetWidth) return;  // hidden on this screen
  // A long statement is cut after three lines, with a fade that says so.
  // Measured against the box's limit, not its height: KaTeX's roots and fractions overhang a short box by a few pixels.
  const limit = (m) => parseFloat(getComputedStyle(m).maxHeight);
  for (const m of list.querySelectorAll(".rail-math")) m.classList.toggle("cut", m.scrollHeight > limit(m) + 4);
  const cur = list.querySelector("[aria-current]");
  if (cur) list.scrollTop = cur.offsetTop - list.clientHeight / 2 + cur.offsetHeight / 2;
}

async function startSession(id, req) {
  $("#send").disabled = true;
  $("#attach").disabled = true;
  let data, torns, enCurs;
  try {
    [{ sessio: data, torns, en_curs: enCurs }] = await Promise.all([obreSessio(id), ensureTeoriaIndex()]);
  } catch (err) {
    if (req !== sessionReq) return;  // the student already left: don't throw them back to the error page
    throw err;
  }
  if (req !== sessionReq) return;
  state.session = { ...data, traces: torns.map((t) => t.trace) };
  desaSessio(id, data.session_id);
  const ex = data.exercici;
  $("#send").disabled = false;
  $("#attach").disabled = false;  // a transcription of the previous exercise may have left it disabled
  desaUltimExercici(ex);
  renderEnunciat(ex);
  muntaDock(ex, data);
  pintaConversa(torns);
  ompleCompositor(llegeixEsborrany(ex.id));
  if (enCurs) {
    esperaTorn(id, req);
    return;
  }
  recuperaEnviat(ex.id, torns);
  // On a touch screen the focus would bring the keyboard up over the statement.
  if (matchMedia("(pointer: fine)").matches) $("#input").focus({ preventScroll: true });
}

function pintaConversa(torns) {
  const ex = state.session.exercici;
  pintaProgres();  // before the messages: the head takes its height and the conversation goes to its real end
  $("#messages").replaceChildren();
  addMessage("tutor", "Explica'm què has provat i on t'has encallat. Si encara no has començat, què faries primer?");
  for (const t of torns) {
    addMessage("alumne", t.alumne);
    addResposta(t, ex.tema, t === torns.at(-1) ? teoriaDeLaSolucio() : null);
  }
  renderProf();
}

function recuperaEnviat(exId, torns) {
  // A message that was sent and never became a turn goes back to the box.
  const enviat = llegeixEnviant(exId);
  if (enviat && torns[torns.length - 1]?.alumne !== enviat.trim()) {
    ompleCompositor(abansDe(enviat, $("#input").value));
    desaEsborrany(exId, $("#input").value);
  }
  desaEnviant(exId, "");
}

function esperaTorn(exId, req) {
  // The student left (or reloaded) while the tutor was answering: when it has, only the conversation is painted again.
  // The dock and what the student has written meanwhile stay as they are.
  const text = llegeixEnviant(exId);
  if (text) addMessage("alumne", text);
  addMessage("thinking", "El tutor està escrivint…");
  $("#send").disabled = true;
  $("#attach").disabled = true;
  const sess = state.session;
  sess.sending = true;
  const mira = async () => {
    if (req !== sessionReq) return;
    let ara;
    try {
      ara = await api(`/api/sessions/${sess.session_id}`);
    } catch (err) {
      if (!err.status || err.status === 429) { setTimeout(mira, 3000); return; }  // the connection may come back
      if (req === sessionReq) route();  // the page says what is wrong, or opens another conversation
      return;
    }
    if (req !== sessionReq) return;
    if (ara.en_curs) { setTimeout(mira, 3000); return; }
    state.session = { ...ara.sessio, traces: ara.torns.map((t) => t.trace) };
    $("#send").disabled = false;
    $("#attach").disabled = false;
    pintaConversa(ara.torns);
    recuperaEnviat(exId, ara.torns);
  };
  setTimeout(mira, 3000);
}

async function obreSessio(exId) {
  // The conversation this tab had on the exercise, if the server still has it; otherwise a new one.
  const id = llegeixSessio(exId);
  if (id) {
    try { return await api(`/api/sessions/${id}`); }
    catch (err) {
      if (err.status !== 404) {
        err.sessio = exId;  // the error page offers to leave it: otherwise the exercise could stay closed in this tab
        throw err;
      }
      desaSessio(exId, "");
    }
  }
  return { sessio: await api("/api/sessions", { method: "POST", body: JSON.stringify({ exercici_id: exId }) }), torns: [], en_curs: false };
}

function pintaProgres() {
  // How far the student is: one mark per step, and by name only those already done (a pending one could give the way away).
  const s = state.session;
  const { fets, total, tancat } = s.progres;
  const root = $("#progres");
  root.classList.toggle("hidden", !s.traces.length);
  if (!s.traces.length) return;
  if (tancat) desaAcabat(s.exercici.id);
  estudi?.acaba(tancat);
  const nou = el("button", { type: "button", class: "link-btn", text: "Comença de nou" });
  nou.addEventListener("click", () => {
    if (!confirm("Vols deixar aquesta conversa i començar l'exercici de nou?")) return;
    desaSessio(s.exercici.id, "");
    route();
  });
  const text = tancat ? "Exercici acabat" : `${fets.length} de ${total} passos`;
  root.replaceChildren(
    el("details", { class: "progress-steps" },
      el("summary", {}, el("span", { class: "progress-marks", "aria-hidden": "true" },
        ...rang(total).map((n) => el("span", { class: n <= fets.length ? "on" : "" }))), el("span", { text })),
      fets.length
        ? el("ul", {}, ...fets.map((t) => math(el("li", { text: t }))))
        : el("p", { text: "Aquí sortiran els passos que vagis resolent." })),
    nou);
}

function renderEnunciat(ex) {
  const doblega = el("button", { type: "button", class: "link-btn stmt-fold", "aria-expanded": "true", "aria-controls": "stmt-preamble", text: "Amaga l'enunciat" });
  doblega.addEventListener("click", () => doblegaEnunciat(!$("#work-head").classList.contains("folded")));
  $("#work-head").classList.remove("folded");
  $("#statement").replaceChildren(
    el("h1", { class: "sr", text: `Exercici ${ex.etiqueta}` }),
    el("span", { class: "stmt-num", "aria-hidden": "true", text: String(ex.problema) }),
    el("div", { class: "stmt-body course" },
      el("div", { class: "stmt-preamble", id: "stmt-preamble" },
        ex.font ? el("p", { class: "source", text: ex.font }) : null,
        ex.preambul ? prose(ex.preambul) : null),
      el("div", { class: `ask${ex.apartat ? "" : " whole"}` }, ex.apartat ? el("span", { class: "part-label", text: `(${ex.apartat})` }) : null, enunciat(ex, true)),
      indicacio(ex),
      ex.preambul ? doblega : null));
}

function doblegaEnunciat(on) {
  // Phones only (style.css): the statement keeps its part line and the conversation gets the room.
  const b = $("#statement .stmt-fold");
  if (!b) return;  // a statement without a preamble has nothing to fold
  $("#work-head").classList.toggle("folded", on);
  b.setAttribute("aria-expanded", String(!on));
  b.textContent = on ? "Mostra l'enunciat" : "Amaga l'enunciat";
}

/* ---------- The tutor's dock ---------- */

function graficDe(ex) {
  // The plot is in its own files: without them (a blocked download) the work goes on, without the tab.
  return typeof visualForExercise === "function" && typeof mountVisual === "function" ? visualForExercise(ex) : null;
}

function muntaDock(ex, data) {
  estudi = muntaEstudi({ host: $("#view-exercici"), tema: ex.tema, mapa: ex.id, visual: graficDe(ex), teoria: data.teoria,
    tabs: PROFESSOR ? [{ id: "panell", label: "Panell", mount: muntaPanell }] : [],
    accions: (v) => [{ id: "cita", label: "Cita al missatge", run: (payload) => insereix(payload?.text ?? v().cite().text) }] });
  $("#dock-tools").replaceChildren(...estudi.botons());
  // Closed on arrival, also where the drawing is the answer: the student decides to look. Professors see their panel.
  if (PROFESSOR && !panellTancat && !matchMedia(DOCK_DRAWER).matches) estudi.dock.open("panell", { focus: false });
}

$("#view-exercici").addEventListener("dockchange", (e) => { if (PROFESSOR) panellTancat = !e.detail.open; });

function muntaPanell(panel) {
  panel.append(el("div", { class: "prof" }, el("h2", { text: "Panell del professorat" }), el("div", { id: "prof-summary" }), el("div", { id: "prof-traces" })));
  renderProf();
}

/* ---------- Professor review ---------- */

const FLAG_LABELS = { fallbacks: "respostes de reserva", rebutjos_guardia: "esborranys rebutjats", bucles: "bucles",
  mostrar_pas: "passos mostrats", frustracio: "frustració" };

function nomesProfessorat(root) {
  if (PROFESSOR) return false;
  root.replaceChildren(el("p", { class: "muted", text: "Aquesta pàgina és només per al professorat." }));
  return true;
}

function pestanyesProfessorat(actual) {
  return el("nav", { class: "tabs prof-tabs", "aria-label": "Pàgines del professorat" },
    ...[["converses", "#/professor", "Converses"], ["estadistiques", "#/professor/estadistiques", "Estadístiques"]].map(([id, href, text]) =>
      el("a", { href, text, ...(id === actual ? { "aria-current": "page" } : {}) })));
}

async function viewProfessor() {
  show("professor");
  crumbs([["Inici", "#/"], ["Professorat", null]]);
  const root = $("#view-professor");
  if (nomesProfessorat(root)) return;
  const req = routeReq;
  root.replaceChildren(carregant());
  const sessions = await api("/api/professor/sessions");
  if (req !== routeReq) return;
  const rows = sessions.map((s) => el("tr", {},
    el("td", {}, el("a", { href: `#/professor/${s.id}`, text: new Date(s.darrer * 1000).toLocaleString("ca") })),
    el("td", { text: s.alumne ? s.alumne.slice(0, 6) : "anònim" }),
    el("td", { text: s.exercici }),
    el("td", { class: "num", text: String(s.torns) }),
    el("td", { text: s.tancat ? "sí" : "no" }),
    el("td", {}, ...Object.keys(FLAG_LABELS).filter((k) => s[k] > 0)
      .map((k) => badge(`${FLAG_LABELS[k]}: ${s[k]}`, k === "frustracio" || k === "bucles" || k === "fallbacks" ? "bad" : "warn")))));
  root.replaceChildren(...[
    pestanyesProfessorat("converses"),
    el("h1", { class: "title", text: "Converses" }),
    el("p", { class: "muted", text: "Cada alumne surt amb un codi, sense nom." }),
    sessions.length
      ? el("div", { class: "table-wrap", role: "region", "aria-label": "Converses", tabindex: "0" },
          el("table", { class: "table" },
            el("thead", {}, el("tr", {}, ...["Darrer missatge", "Alumne", "Exercici", "Torns", "Resolt", "Avisos"].map((h) =>
              el("th", { scope: "col", ...(h === "Torns" ? { class: "num" } : {}), text: h })))),
            el("tbody", {}, ...rows)))
      : el("p", { class: "muted", text: "Encara no hi ha converses." }),
    clauExportacio()].filter(Boolean));
}

function clauExportacio() {
  // Only a professor who entered from an activity has a key: it opens that activity's record and nothing else.
  if (CONFIG?.acces?.rol !== "professor") return null;
  const sortida = el("p", { class: "muted", role: "status" });
  const genera = el("button", { type: "button", class: "btn", text: "Genera una clau nova" });
  const anulla = el("button", { type: "button", class: "btn", text: "Anul·la la clau" });
  const accio = (boto, fes) => boto.addEventListener("click", async () => {
    genera.disabled = anulla.disabled = true;
    try { await fes(); } catch (err) { sortida.replaceChildren(err.message); }
    genera.disabled = anulla.disabled = false;
  });
  accio(genera, async () => {
    const { clau, caduca } = await api("/api/professor/clau", { method: "POST" });
    sortida.replaceChildren("Copia-la ara: no es tornarà a mostrar. ", el("code", { text: clau }),
      ` Caduca el ${new Date(caduca * 1000).toLocaleDateString("ca")}. Tracta-la com una contrasenya.`);
  });
  accio(anulla, async () => {
    await api("/api/professor/clau", { method: "DELETE" });
    sortida.replaceChildren("Clau anul·lada.");
  });
  return el("section", { class: "prof-export" },
    el("h2", { text: "Exportació" }),
    el("p", { class: "muted", text: "Amb la clau pots baixar el registre d'aquesta activitat (Exercicis, Troba l'error i Cert o fals). Cada clau nova anul·la l'anterior." }),
    el("div", { class: "tools" }, genera, anulla), sortida);
}

async function viewProfessorSessio(id) {
  show("professor");
  crumbs([["Inici", "#/"], ["Professorat", "#/professor"], [`Sessió ${id.slice(0, 8)}`, null]]);
  const root = $("#view-professor");
  if (nomesProfessorat(root)) return;
  const req = routeReq;
  root.replaceChildren(carregant());
  const torns = await api(`/api/professor/sessions/${id}`);
  if (req !== routeReq) return;
  root.replaceChildren(
    el("h1", { class: "title", text: `Sessió ${id.slice(0, 8)}${torns[0]?.exercici ? `, ${torns[0].exercici}` : ""}` }),
    el("ol", { class: "transcript" }, ...torns.map((t) => {
      const p = t.trace.pla;
      const rebutjats = t.trace.intents.length - 1;
      return el("li", {},
        el("div", { class: "transcript-turn" }, missatge("alumne", t.alumne), missatge("tutor", t.tutor)),
        el("div", { class: "transcript-note" },
          el("p", {},
            badge(LABELS.accio[p.accio] || p.accio, "blue"),
            p.pas_objectiu ? badge(`pas ${p.pas_objectiu}`) : null,
            p.nivell_pista ? badge(`pista ${p.nivell_pista}`) : null,
            p.moviment ? badge(LABELS.moviment[p.moviment] || p.moviment) : null,
            t.trace.fallback ? badge("resposta de reserva", "bad") : null,
            t.trace.tolerat != null ? badge("enviada amb objeccions lleus", "warn") : null,
            rebutjats > 0 ? badge(`${rebutjats} ${rebutjats > 1 ? "esborranys rebutjats" : "esborrany rebutjat"}`, "warn") : null),
          el("p", { text: p.motiu })));
    })));
}

function viewError(err) {
  show("error");
  crumbs([["Inici", "#/"], ["Error", null]]);
  const retry = el("button", { type: "button", class: "btn primary", text: "Torna-ho a provar" });
  retry.addEventListener("click", route);
  const nova = err?.sessio ? el("button", { type: "button", class: "btn", text: "Comença l'exercici de nou" }) : null;
  nova?.addEventListener("click", () => { desaSessio(err.sessio, ""); route(); });
  const atHome = !location.hash.replace(/^#\/?/, "");
  $("#view-error").replaceChildren(
    el("h1", { class: "title", text: "No s'ha pogut carregar la pàgina" }),
    el("p", { role: "alert", text: err?.message || String(err) }),
    el("div", { class: "tools" }, retry, nova, atHome ? null : el("a", { class: "btn", href: "#/", text: "Torna a l'inici" })));
}

// Each navigation gets a number: an error from a page the student already left is not shown.
let routeReq = 0;
const PROBLEMA = /^p(\d+)$/;  // #/exercicis/tema-2/p7

async function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const [, llista, ex] = parts;
  const mode = parts[0]?.split("?")[0];
  const req = ++routeReq;
  sessionReq++;  // any exercise still loading belongs to the page we're leaving
  menu(false);
  marcaNav(mode);
  window.scrollTo(0, 0);
  try {
    if (!CONFIG) {
      const cfg = await api("/api/config");
      PROFESSOR = cfg.panell_professor;
      POT_GENERAR = cfg.pot_generar;
      CONFIG = cfg;
      if (req !== routeReq) return;  // the student moved on meanwhile: that navigation draws its own page
    }
    const problema = PROBLEMA.exec(ex || "")?.[1];
    if (mode === "teoria") await (llista === "mapa" ? viewMapa(ex) : viewTeoria());
    else if (mode === "visual") await viewVisual(location.hash.replace(/^#\/?visual\/?/, ""));  // "", "explorador?f=…", "?f=…"
    else if (mode === "afirmacions") await (llista ? viewAfirmacions(llista) : viewAfirmacionsInici());
    else if (mode === "contraexemples") await (llista ? viewContraexemple(llista) : viewContraexemplesInici());
    else if (mode === "ordena") await (llista ? viewOrdena(llista) : viewOrdenaInici());
    else if (mode === "professor" && llista === "estadistiques") await viewEstadistiques();
    else if (mode === "professor") await (llista ? viewProfessorSessio(llista) : viewProfessor());
    else if (mode === "errades" && !llista) await viewErradesInici();
    else if (mode === "errades" && llista === "teoria") await (ex ? viewErradesTeoria(ex) : viewErradesTeoriaLlista());
    else if (mode === "errades" && llista === "problemes") await viewResolucions();
    else if (mode === "errades" && ex && !problema) await viewErrades(llista, ex);
    else if (mode === "exercicis" && problema) await obreProblema(llista, Number(problema), req);
    else if (mode === "exercicis" && ex) await viewExercici(llista, ex);
    else if (mode === "exercicis" && !llista) await viewExercicisInici();
    else if (mode in MODES && llista) await viewLlista(mode, llista, problema ? Number(problema) : null);
    else await viewLanding();
  } catch (err) {
    if (req !== routeReq) return;
    viewError(err);
  }
  if (req === routeReq) focusPage();
}

function focusPage() {
  // After a navigation the focus would stay on a link of the hidden page: take it to the new one, for the keyboard and
  // for screen readers. Not on the first load, nor where the page already put it somewhere (the tutor's message box).
  const first = focusPage.done !== true;
  focusPage.done = true;
  const main = document.querySelector("main:not(.hidden)");
  if (first || !main || main.contains(document.activeElement)) return;
  main.focus({ preventScroll: true });
}

/* ---------- Chat ---------- */

function missatge(rol, text) {
  const qui = { alumne: "Tu: ", tutor: "Tutor: " }[rol];
  return el("div", { class: `msg ${rol}` },
    qui ? el("span", { class: "sr", text: qui }) : null,
    math(el("div", { class: "msg-text", text })));
}

function addMessage(rol, text, ...extra) {
  const node = missatge(rol, text);
  for (const x of extra) if (x) node.append(x);
  $("#messages").append(node);
  baixaConversa(node);
  return node;
}

function teoriaDeLaSolucio() {
  // Once the exercise is closed: what its solution rests on, each with a link to where it leads in the map of the course.
  const items = (state.session.progres.teoria || []).map((id) => cache.teoria?.temes.flatMap((t) => t.items).find((it) => it.id === id));
  const ambNom = items.filter((it) => it?.num != null);
  if (!ambNom.length) return null;
  return el("div", { class: "msg-map" },
    el("p", { text: "La solució es recolza en això. Al mapa veuràs on més es fa servir:" }),
    el("ul", {}, ...ambNom.map((it) => el("li", {},
      el("a", { href: `#/teoria/mapa/${it.id}`, target: "_blank" }, `${it.etiqueta}${it.nom ? ". " : ""}`, math(el("span", { text: it.nom ? nomMapa(it) : "" })))))));
}

function addResposta({ missatge: text, referencies }, tema, extra = null) {
  const refs = referencies.length
    ? el("div", { class: "msg-refs" }, ...referencies.map((it) => theoryButton(it.etiqueta, it.nom || it.etiqueta, [it])))
    : null;
  linkCitations(addMessage("tutor", text, refs, extra).querySelector(".msg-text"), tema);
}

function baixaConversa(node) {
  // A reply taller than the window shows from its beginning; the rest, up to the last line.
  // On a phone the first exchange folds the statement.
  if ($("#messages").children.length === 2) doblegaEnunciat(true);
  const log = $("#log");
  const tall = node.offsetHeight > log.clientHeight;
  alFinal = !tall;
  const top = tall ? node.offsetTop - 16 : log.scrollHeight;
  log.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

// The conversation stays at its last line when its window changes height: the message box grows, the keyboard opens, the
// statement folds. Not if the student has scrolled up to read.
let alFinal = false, ultimScroll = 0;
$("#log").addEventListener("scroll", (e) => {
  const log = e.currentTarget;
  if (log.scrollHeight - log.clientHeight - log.scrollTop < 4) alFinal = true;
  else if (log.scrollTop < ultimScroll) alFinal = false;
  ultimScroll = log.scrollTop;
});
new ResizeObserver(() => { if (alFinal) $("#log").scrollTop = $("#log").scrollHeight; }).observe($("#log"));

async function send(text) {
  // Everything below belongs to the session that was open when the message was sent: a reply that
  // arrives after the student has switched exercise must not land in the new chat.
  const sess = state.session;
  if (!sess || sess.sending || !text.trim()) return;
  sess.sending = true;
  $("#send").disabled = true;
  $("#messages .msg.error")?.remove();
  const photo = state.photo;
  const bubble = addMessage("alumne", text);
  if (photo) bubble.prepend(el("img", { class: "msg-photo", src: photo.dataUrl, alt: "Foto de la llibreta" }));
  ompleCompositor("");
  clearPhoto();
  desaEsborrany(sess.exercici.id, "");
  desaEnviant(sess.exercici.id, text);  // until the server has it: a reload meanwhile must not lose it
  const pending = addMessage("thinking", "El tutor està escrivint…");
  try {
    const data = await api(`/api/sessions/${sess.session_id}/missatges`, {
      method: "POST",
      body: JSON.stringify({ text, origen: photo ? "foto" : "text" }),
    });
    if (state.session !== sess) return;  // the page that is waiting for this reply finds it on the server
    desaEnviant(sess.exercici.id, "");
    pending.remove();
    sess.traces.push(data.trace);
    sess.progres = data.progres;
    pintaProgres();
    $("#messages .msg-map")?.remove();  // it goes under the last reply
    addResposta(data, sess.exercici.tema, teoriaDeLaSolucio());
    renderProf();
  } catch (err) {
    if (state.session !== sess) return;
    pending.remove();
    bubble.remove();
    ompleCompositor(abansDe(text, $("#input").value));
    desaEsborrany(sess.exercici.id, $("#input").value);
    desaEnviant(sess.exercici.id, "");
    if (photo && !state.photo) {
      state.photo = photo;
      renderAttachment(photo.dataUrl, [el("strong", { text: "Revisa la transcripció abans d'enviar-la." })], "ok");
    }
    // 0: no connection; 429 and 5xx: the same message may go through in a while. The rest (403, 422…) would fail again.
    const again = el("button", { type: "button", class: "link-btn", text: "Torna-ho a provar" });
    again.addEventListener("click", () => send($("#input").value));
    addMessage("error", err.message, !err.refusal && (!err.status || err.status === 429 || err.status >= 500) ? again : null);
  } finally {
    sess.sending = false;
    if (state.session === sess) {
      $("#send").disabled = false;
      if (matchMedia("(pointer: fine)").matches) $("#input").focus({ preventScroll: true });
    }
  }
}

/* ---------- The message box ---------- */

function previsualitza() {
  const v = $("#input").value;
  const preview = $("#preview");
  if (v.includes("$")) {
    preview.textContent = v;
    math(preview);
  } else preview.replaceChildren();
}

function ajustaCaixa() {
  // Browsers without field-sizing: the box grows with its text (the limit is in style.css).
  if (CSS.supports("field-sizing", "content")) return;
  const input = $("#input");
  input.style.height = "auto";
  input.style.height = `${input.scrollHeight + 2}px`;
}

function ompleCompositor(text) {
  $("#input").value = text;
  previsualitza();
  ajustaCaixa();
}

function insereix(text) {
  // Text from the plot («Cita el punt…») goes in at the caret, apart from what surrounds it.
  const input = $("#input");
  const { selectionStart: a, selectionEnd: b, value } = input;
  const abans = a > 0 && !/\s$/.test(value.slice(0, a)) ? " " : "";
  const despres = value.slice(b) && !/^\s/.test(value.slice(b)) ? " " : "";
  input.setRangeText(abans + text + despres, a, b, "end");
  input.dispatchEvent(new Event("input"));
  if (matchMedia(DOCK_DRAWER).matches) estudi?.dock.close({ focus: false });  // the drawer covers the box
  input.focus();
}

$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  send($("#input").value);
});
$("#input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send($("#input").value);
  }
});
$("#input").addEventListener("input", () => {
  previsualitza();
  ajustaCaixa();
  if (state.session) desaEsborrany(state.session.exercici.id, $("#input").value);
});

/* ---------- Photo of the notebook ---------- */

const MAX_SIDE = 1800;

function loadImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("No s'ha pogut llegir la imatge.")); };
    img.src = url;
  });
}

async function shrink(file) {
  // Phone photos are 4-12 MB; handwriting stays legible at ~1800 px and the upload stays small.
  const img = await loadImage(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(img.naturalWidth * scale);
  canvas.height = Math.round(img.naturalHeight * scale);
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 0.85);
}

function clearPhoto() {
  state.photo = null;
  $("#attachment").replaceChildren();
  $("#attachment").classList.add("hidden");
}

function renderAttachment(dataUrl, status, cls = "") {
  const box = $("#attachment");
  box.classList.remove("hidden");
  const remove = el("button", { type: "button", class: "icon-btn", title: "Treu la foto", "aria-label": "Treu la foto", text: "×" });
  remove.addEventListener("click", clearPhoto);
  box.replaceChildren(
    el("img", { src: dataUrl, alt: "Foto adjunta" }),
    el("div", { class: `attach-status ${cls}` }, ...status),
    remove);
}

async function attachPhoto(file) {
  const sess = state.session;  // a transcription that arrives after switching exercise is dropped
  // One transcription at a time: paste and drop don't go through the (disabled) Foto button.
  if (!sess || !file || sess.transcribing) return;
  if (!file.type.startsWith("image/")) {
    addMessage("error", "Només es poden adjuntar imatges.");
    return;
  }
  sess.transcribing = true;
  $("#attach").disabled = true;
  let dataUrl;
  try {
    dataUrl = await shrink(file);
  } catch (err) {
    sess.transcribing = false;
    if (state.session === sess) {
      $("#attach").disabled = false;
      addMessage("error", err.message);
    }
    return;
  }
  if (state.session !== sess) { sess.transcribing = false; return; }
  state.photo = null;
  renderAttachment(dataUrl, [el("strong", { text: "Transcrivint la foto…" })], "busy");
  try {
    const t = await api(`/api/sessions/${sess.session_id}/transcripcio`, {
      method: "POST",
      body: JSON.stringify({ imatge: dataUrl }),
    });
    if (state.session !== sess) return;
    if (t.contingut !== "treball_matematic" || !t.transcripcio) {
      renderAttachment(dataUrl, [el("strong", { text: "No s'hi llegeix cap text matemàtic." }),
        el("span", { class: "muted", text: "Prova amb una foto més propera i ben il·luminada." })], "bad");
      return;
    }
    state.photo = { dataUrl, transcripcio: t };
    const input = $("#input");
    input.value = input.value.trim() ? `${input.value.trim()}\n\n${t.transcripcio}` : t.transcripcio;
    input.dispatchEvent(new Event("input"));
    const lines = [el("strong", { text: "Revisa la transcripció abans d'enviar-la." })];
    if (t.llegibilitat !== "bona") {
      lines.push(el("span", { class: "warn-text",
        text: t.dubtes.length ? `Comprova-ho: ${t.dubtes.join("; ")}.` : "Hi ha parts que no s'han llegit bé." }));
    }
    renderAttachment(dataUrl, lines, t.llegibilitat === "bona" ? "ok" : "warn");
    input.focus();
  } catch (err) {
    if (state.session !== sess) return;
    renderAttachment(dataUrl, [el("strong", { text: "No s'ha pogut transcriure la foto." }),
      el("span", { class: "muted", text: err.message })], "bad");
  } finally {
    sess.transcribing = false;
    if (state.session === sess) $("#attach").disabled = false;
  }
}

$("#attach").addEventListener("click", () => $("#photo-input").click());
$("#photo-input").addEventListener("change", (e) => {
  attachPhoto(e.target.files[0]);
  e.target.value = "";
});
$("#input").addEventListener("paste", (e) => {
  const file = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
  if (file) {
    e.preventDefault();
    attachPhoto(file);
  }
});
$("#composer").addEventListener("dragover", (e) => {
  e.preventDefault();
  $("#composer").classList.add("dragging");
});
$("#composer").addEventListener("dragleave", () => $("#composer").classList.remove("dragging"));
$("#composer").addEventListener("drop", (e) => {
  e.preventDefault();
  $("#composer").classList.remove("dragging");
  attachPhoto([...e.dataTransfer.files].find((f) => f.type.startsWith("image/")));
});

$("#sortir-prof").addEventListener("click", sortirModeProfessor);
$("#sortir-activitat").addEventListener("click", surtActivitat);

/* ---------- Professor panel ---------- */

function badge(text, cls = "") {
  return el("span", { class: `badge ${cls}`, text });
}

/* ---------- Pieces shared by the activity pages ---------- */

function carregant(text = "Carregant…") {
  return el("p", { class: "muted loading-line", text });
}

// "Teorema 12 (Tema 3)" -> "Teorema 12", or "Teorema 12" + suffix.
function etiquetaCurta(etiqueta, suffix = "") {
  return etiqueta.replace(/ \(Tema \d+\)$/, suffix);
}

const DIFICULTATS = [
  { id: "facil", label: "Fàcil" },
  { id: "normal", label: "Normal" },
  { id: "dificil", label: "Difícil" },
];

function etiquetaDificultat(id) {
  return DIFICULTATS.find((d) => d.id === id)?.label || id;
}

function triaDificultat(disp, current) {
  // Keep the student's choice when it is ready; otherwise open a ready one (no wait, no generation).
  if (disp[current]) return current;
  return ["normal", "facil", "dificil"].find((d) => disp[d]) || current;
}

function meter(level) {
  const m = el("div", { class: `meter ${level >= 4 ? "max" : level >= 3 ? "hot" : ""}`, title: `Nivell de pista ${level}/4` });
  for (let i = 1; i <= 4; i++) m.append(el("span", { class: i <= level ? "on" : "" }));
  return m;
}

function kv(pairs) {
  const dl = el("dl", { class: "kv" });
  for (const [k, v] of pairs) {
    if (v == null || v === "") continue;
    dl.append(el("dt", { text: k }), typeof v === "string" ? math(el("dd", { text: v })) : el("dd", {}, v));
  }
  return dl;
}

function renderSummary() {
  const s = state.session;
  const last = s.traces.at(-1);
  const completats = last ? last.estat.completats : [];
  const nivells = last ? last.estat.nivell_per_pas : {};
  const estats = last ? Object.fromEntries(last.diagnosi.estat_passos.map((e) => [e.pas, e.estat])) : {};

  const steps = el("ul", { class: "steps" });
  for (const p of s.passos) {
    // The diagnosis of one turn may call a step complete that the tutor has not accepted: it is still under way.
    const st = completats.includes(p.id) ? "completat" : estats[p.id] === "completat" ? "en_curs" : estats[p.id] || "no_iniciat";
    steps.append(el("li", { title: LABELS.estat[st] },
      icona(LABELS.estatIcona[st]), el("span", { class: "sr", text: `${LABELS.estat[st]}: ` }),
      math(el("span", { text: p.titol })),
      el("span", { class: "lvl", text: nivells[p.id] ? `pista ${nivells[p.id]}` : "" })));
  }
  const card = el("div", { class: "card" },
    el("h3", { text: "Estat de l'alumne" }), steps,
    kv([["Resultat", s.resultat], ["Nota", s.nota_professor]]));
  if (s.teoria_fitxa.length) {
    const ul = el("ul", { class: "theory-list" });
    for (const t of s.teoria_fitxa) {
      ul.append(el("li", {},
        el("strong", { text: t.etiqueta }), math(el("span", { text: t.nom ? ` ${t.nom}` : "" })),
        el("span", { class: "small muted", text: t.on.length ? ` (${t.on.join(", ")})` : "" }),
        t.reservada ? badge("reservada: resol l'exercici", "warn") : null));
    }
    card.append(el("div", { class: "section-title", text: "Teoria de la fitxa" }), ul);
  }
  if (last) {
    const d = last.diagnosi;
    card.append(el("div", { class: "badges" },
      badge(LABELS.desorientacio[d.nivell_desorientacio], LABELS.desorientacioClass[d.nivell_desorientacio]),
      badge(LABELS.intencio[d.intencio]),
      badge(`acció: ${LABELS.accio[last.pla.accio]}`, "blue")));
  }
  return card;
}

function renderAttempt(a, i, tolerat) {
  if (!a.missatge) {
    return el("div", { class: "attempt rejected" },
      el("div", { class: "section-title", text: `Esborrany ${i + 1}: error` }),
      el("div", { text: a.error }));
  }
  const ok = !a.determinista.length && a.llm && a.llm.veredicte === "ok";
  const node = el("div", { class: `attempt ${ok ? "ok" : "rejected"}` },
    el("div", { class: "section-title", text: `Esborrany ${i + 1}: ${ok ? "acceptat" : tolerat ? "enviat amb objeccions lleus" : "rebutjat"}` }),
    math(el("div", { class: "draft", text: a.missatge })));
  const problems = [...a.determinista.map((p) => `[regla] ${p}`)];
  if (a.llm && a.llm.veredicte !== "ok") {
    problems.push(...a.llm.infraccions.map((p) => `[guardià] ${p}`));
    if (a.llm.explicacio) problems.push(`[guardià] ${a.llm.explicacio}`);
  }
  if (problems.length) {
    const ul = el("ul");
    problems.forEach((p) => ul.append(el("li", { text: p })));
    node.append(ul);
  }
  return node;
}

function renderTrace(t, open) {
  const d = t.diagnosi;
  const p = t.pla;
  const errors = d.errors_detectats.length
    ? el("span", {}, ...d.errors_detectats.map((e) => badge(e, "bad")))
    : "cap";
  const body = el("div", { class: "body" },
    t.origen === "foto" ? badge("Missatge transcrit d'una foto", "blue") : null,
    el("div", { class: "section-title", text: "1. Diagnosi" }),
    kv([
      ["Desorientació", badge(LABELS.desorientacio[d.nivell_desorientacio], LABELS.desorientacioClass[d.nivell_desorientacio])],
      ["Intenció", LABELS.intencio[d.intencio]],
      ["Pas actual", d.pas_actual],
      ["Errors", errors],
      ["Altres errors", d.error_altre],
      ["Resultat", `${d.resultat_proposat}${d.resultat_justificat ? ", justificat" : ""}`],
      ["Resum", d.resum_alumne],
      ["Evidència", d.evidencia ? `«${d.evidencia.replace(/^[«"“\s]+|[»"”\s]+$/g, "")}»` : ""],
    ]),
    el("div", { class: "section-title", text: "2. Pla" }),
    kv([
      ["Acció", badge(LABELS.accio[p.accio], "blue")],
      ["Pas objectiu", p.pas_objectiu || "—"],
      ["Nivell pista", el("div", {}, meter(p.nivell_pista), el("span", { class: "small muted", text: `${p.nivell_pista}/4` }))],
      ["Motiu", p.motiu],
      ["Expressions vetades", String(p.regex_prohibides.length)],
      ["Teoria permesa", (t.teoria_permesa || []).join(", ") || "cap"],
    ]),
    el("div", { class: "section-title", text: "3. Contingut permès" }),
    el("pre", { class: "block", text: t.contingut_permes }),
    el("div", { class: "section-title", text: "4. Redacció i guardià" }),
    ...t.intents.map((a, i) => renderAttempt(a, i, t.tolerat === i)),
    t.fallback ? badge("Resposta de reserva", "warn") : null,
    el("div", { class: "calls", text:
      [...t.crides.map((c) => `${c.stage} ${(c.latency_ms / 1000).toFixed(1)} s, ${c.input_tokens} + ${c.output_tokens} tokens`),
        `Total ${(t.latencia_ms / 1000).toFixed(1)} s`].join("\n") }));

  const rejected = t.intents.filter((a, i) => i !== t.tolerat && !(a.missatge && !a.determinista.length && a.llm && a.llm.veredicte === "ok")).length;
  const summary = el("summary", {},
    el("span", { class: "n", text: `Torn ${t.torn}` }),
    badge(LABELS.desorientacio[d.nivell_desorientacio], LABELS.desorientacioClass[d.nivell_desorientacio]),
    badge(LABELS.accio[p.accio], "blue"),
    p.nivell_pista ? badge(`pista ${p.nivell_pista}`) : null,
    rejected ? badge(`${rejected} rebutjat${rejected > 1 ? "s" : ""}`, "bad") : null);
  const det = el("details", { class: "turn" }, summary, body);
  if (open) det.open = true;
  return det;
}

function renderProf() {
  const s = state.session;
  if (!s || !PROFESSOR || !$("#prof-summary")) return;  // the panel is mounted when its tab opens
  $("#prof-summary").replaceChildren(renderSummary());
  const traces = [...s.traces].reverse();
  $("#prof-traces").replaceChildren(...traces.map((t, i) => renderTrace(t, i === 0)));
}

// A button, not a link to an anchor: the fragment is the route.
$("#skip").addEventListener("click", () => document.querySelector("main:not(.hidden)")?.focus());
window.addEventListener("hashchange", route);
window.addEventListener("load", route);
