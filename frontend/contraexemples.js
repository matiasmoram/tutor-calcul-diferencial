"use strict";

/* Contraexemples: the student writes f(x,y) off the origin and f(0,0), plus a certificate for each property that needs one
   (paths, a radial bound, a direction). Every verdict comes from sympy on the server; no model is called.
   A challenge is a workspace: the sheet with the statement and the properties, and beside it the plot of the f being
   written (mountVisual of visual.js), with the paths, the direction or the bound drawn as they are typed.
   Shares el(), math(), api(), crumbs(), show(), workspace(), theoryButton(), linkCitations() and etiquetaDificultat() with
   app.js, createDock() with dock.js and mountVisual() and Vis with the visual files. */

const CE_ESTATS = {
  ok: ["ok", "Demostrat", ""],
  plausible: ["warn", "Plausible", "Comprovat en molts punts, però no demostrat"],
  falla: ["bad", "No es compleix", "És falsa per a la teva funció"],
  indeterminat: ["neutral", "No demostrat", "Potser és certa, però no queda demostrada"],
};
const CE_SINTAXI = "Productes amb *: 2*x, x*y. Potències: x^2. Funcions: sqrt, cbrt, Abs, sin, cos, exp, log. Variables: x i y; als camins, t; a la fita, r. Les arrels d'índex senar són les reals: (x*y)^(1/3). Les constants, entre 10^-6 i 10^6 en valor absolut, o 0.";

// `enviant` is the challenge whose check is in flight (null when none).
const CE = { reptes: null, repte: null, entrada: null, resultat: null, enviant: null, plot: null, dock: null, activa: null };

async function getCeReptes() {
  CE.reptes ??= await api("/api/contraexemples");
  return CE.reptes;
}

function ceTanca() {
  // Leaving a challenge: the plot releases its WebGL context, the page is a page again.
  CE.plot?.destroy();
  CE.plot = null;
  CE.dock?.destroy();
  CE.dock = null;
  const root = $("#view-contraexemples");
  root.className = root.className.replace(/\bwork\b|\bce-work\b|\bdock-open\b/g, "").trim();
  if (!/\bpage\b/.test(root.className)) root.classList.add("page", "errades");
}

/* ---------- list ---------- */

async function viewContraexemplesInici() {
  show("contraexemples");
  ceTanca();
  crumbs([["Inici", "#/"], ["Contraexemples", null]]);
  $("#view-contraexemples").replaceChildren(carregant());
  const reptes = await getCeReptes();
  const temes = [...new Set(reptes.map((r) => r.tema))].sort();
  $("#view-contraexemples").replaceChildren(
    el("h1", { class: "title", text: "Contraexemples" }),
    el("p", { class: "lede", text: "Escriu una funció que compleixi les propietats de cada repte." }),
    ...temes.map((t) => el("section", { class: "ce-tema" },
      el("h2", { text: `Tema ${t}` }),
      el("ul", { class: "ce-items" }, ...reptes.filter((r) => r.tema === t).map((r) => el("li", {},
        el("a", { class: "ce-item", href: `#/contraexemples/${r.id}` },
          math(el("span", { class: "ce-item-name", text: r.titol })),
          el("span", { class: "ce-item-dif", text: etiquetaDificultat(r.dificultat) }))))))),
    el("p", { class: "ce-foot", text: "En proves: pot tenir errors." }));
}

/* ---------- a challenge ---------- */

function ceDraftKey(id) { return `ce:${id}`; }
function ceSaveDraft() {
  try { sessionStorage.setItem(ceDraftKey(CE.repte.id), JSON.stringify(CE.entrada)); } catch { /* storage unavailable */ }
}
function ceLoadDraft(id) {
  try { return JSON.parse(sessionStorage.getItem(ceDraftKey(id)) || "null"); } catch { return null; }
}

function ceCert(prop) {
  CE.entrada.certificats[prop] ??= { camins: [{ x: "", y: "" }, { x: "", y: "" }], fita: "", direccio: { u: "", w: "" }, parcial: "x" };
  return CE.entrada.certificats[prop];
}

async function viewContraexemple(id) {
  show("contraexemples");
  ceTanca();
  const hash = location.hash;
  $("#view-contraexemples").replaceChildren(carregant());
  const [repte] = await Promise.all([api(`/api/contraexemples/${id}`), ensureTeoriaIndex()]);
  if (location.hash !== hash) return;  // a slower load must not replace the challenge opened since
  crumbs([["Inici", "#/"], ["Contraexemples", "#/contraexemples"], [repte.titol.replace(/\$([^$]*)\$/g, "$1"), null]]);
  CE.repte = repte;
  CE.resultat = null;
  CE.entrada = ceLoadDraft(id) || { funcio: "", valor: "0", certificats: {} };
  CE.activa = repte.propietats.find((p) => p.certificat !== "cap")?.id || null;
  ceRender();
}

function ceInput(label, value, onInput, attrs = {}) {
  const input = el("input", { type: "text", class: "field ce-input", spellcheck: "false", autocomplete: "off", autocapitalize: "off", value, ...attrs });
  input.addEventListener("input", () => { onInput(input.value); ceSaveDraft(); cePlot(); });
  return el("label", { class: "ce-field" }, math(el("span", { class: "ce-label", text: label })), input);
}

function cePaths(cert, n, prop) {
  return el("div", { class: "ce-paths" }, ...cert.camins.slice(0, n).map((p, i) => el("div", { class: "ce-row", "data-cami": String(i) },
    el("span", { class: "ce-row-label", text: i ? "Camí 2 (si cal)" : "Camí 1" }),
    ceInput("$x(t) =$", p.x, (v) => { p.x = v; }, { "aria-label": `Camí ${i + 1}, x(t)`, "data-prop": prop }),
    ceInput("$y(t) =$", p.y, (v) => { p.y = v; }, { "aria-label": `Camí ${i + 1}, y(t)`, "data-prop": prop }))));
}

function ceCertificate(prop) {
  if (prop.certificat === "cap") return el("p", { class: "ce-help", text: "Es comprova sola." });
  const cert = ceCert(prop.id);
  const body = el("div", { class: "ce-cert" }, math(el("p", { class: "ce-help", text: prop.ajuda })));
  if (prop.certificat === "camins" || prop.certificat === "camins_opcionals") body.append(cePaths(cert, 2, prop.id));
  else if (prop.certificat === "fita") body.append(ceInput("$G(r) =$", cert.fita, (v) => { cert.fita = v; }, { "data-prop": prop.id }));
  else if (prop.certificat === "direccio") {
    body.append(el("div", { class: "ce-row" },
      ceInput("$v = ($", cert.direccio.u, (v) => { cert.direccio.u = v; }, { class: "field ce-input short", "aria-label": "Primera component de v", "data-prop": prop.id }),
      ceInput("$,$", cert.direccio.w, (v) => { cert.direccio.w = v; }, { class: "field ce-input short", "aria-label": "Segona component de v", "data-prop": prop.id }),
      math(el("span", { text: "$)$" }))));
  } else if (prop.certificat === "parcial_cami") {
    const select = el("select", { class: "field ce-input mid", "data-prop": prop.id },
      ...["x", "y"].map((v) => el("option", { value: v, text: `∂f/∂${v}` })));
    select.value = cert.parcial;
    select.addEventListener("change", () => { cert.parcial = select.value; ceSaveDraft(); });
    body.append(el("label", { class: "ce-field" }, el("span", { class: "ce-label", text: "Derivada parcial" }), select), cePaths(cert, 2, prop.id));
  }
  return body;
}

function ceNotes(r, node) {
  // Citations of the notes in a text become links to the PDF page (app.js).
  return linkCitations(node, r.tema);
}

function ceTheoryChips(items, prefix = "") {
  if (!items?.length) return null;
  return el("div", { class: "ce-teoria" },
    prefix ? el("span", { class: "ce-help", text: prefix }) : null,
    ...items.map((it) => theoryButton(it.etiqueta, it.nom || it.etiqueta, [it], "link-btn")));
}

function ceVerdict(v, prop) {
  if (!v) return null;
  const [cls, label, title] = CE_ESTATS[v.estat] || CE_ESTATS.indeterminat;
  const word = verdicte(cls, label);
  if (title) word.title = title;
  return el("div", { class: `ce-verdict ${cls}` }, word,
    ceNotes(CE.repte, math(el("span", { class: "ce-detail", text: v.detall }))),
    ["ok", "plausible"].includes(v.estat) ? null : ceTheoryChips(prop.teoria, "Repassa:"),
    v.calculs.length ? el("details", { class: "ce-calculs" },
      el("summary", { text: "Càlculs" }),
      ...v.calculs.map((c) => math(el("div", { text: `$${c}$` })))) : null);
}

function ceRender() {
  const r = CE.repte;
  const res = CE.resultat;
  const root = $("#view-contraexemples");
  // A workspace: the sheet, and the plot in the dock beside it.
  root.className = "work ce-work";
  workspace(true);
  const funcio = el("div", { class: "ce-funcio" },
    ceInput("$f(x,y) =$", CE.entrada.funcio, (v) => { CE.entrada.funcio = v; }, { placeholder: "x^2 + y^2", class: "field ce-input wide", "aria-label": "f(x,y) fora de l'origen" }),
    math(el("span", { class: "ce-help", text: "$(x,y)\\neq(0,0)$" })),
    ceInput("$f(0,0) =$", CE.entrada.valor, (v) => { CE.entrada.valor = v; }, { class: "field ce-input short", "aria-label": "f(0,0)" }));
  const props = r.propietats.map((p, i) => el("article", {
    class: `ce-prop${res ? (["ok", "plausible"].includes(res.veredictes[i]?.estat) ? " right" : " wrong") : ""}`, "data-prop": p.id },
  el("div", { class: "ce-prop-head" },
    el("span", { class: "ce-num", text: String(i + 1) }),
    math(el("span", { class: "ce-prop-label", text: p.etiqueta }))),
  ceCertificate(p),
  ceVerdict(res?.veredictes[i], p)));

  const comprova = el("button", { type: "button", class: "btn primary", id: "ce-comprova", text: "Comprova" });
  comprova.addEventListener("click", ceComprova);
  const pista = el("details", { class: "ce-more" }, el("summary", { text: "Pista" }), ceNotes(r, math(el("p", { text: r.pista }))));
  const sintaxi = el("details", { class: "ce-more ce-sintaxi" }, el("summary", { text: "Sintaxi" }), el("p", { text: CE_SINTAXI }));

  const sheet = el("section", { class: "work-sheet ce-sheet" },
    el("div", { class: "ce-scroll" },
      el("div", { class: "work-col ce-col" },
        el("header", { class: "ce-head" },
          el("div", { class: "ce-title-row" }, math(el("h1", { class: "title ce-title", text: r.titol })), el("span", { class: "ce-item-dif", text: etiquetaDificultat(r.dificultat) })),
          ceNotes(r, math(el("p", { class: "ce-enunciat course", text: r.enunciat }))),
          ceTheoryChips(r.teoria, "Teoria:")),
        el("section", { class: "ce-form" }, funcio, el("p", { class: "ce-error", id: "ce-error", role: "alert" }), sintaxi),
        el("div", { class: "ce-props" }, ...props),
        res ? ceResum(res) : null,
        pista,
        ceExemple(res?.exemple || r.exemple, !!res?.superat))),
    el("div", { class: "ce-bar" }, el("div", { class: "work-col ce-bar-in" }, comprova, el("span", { class: "ce-status", id: "ce-status", role: "status" }))));

  // replaceChildren() would turn a null into the text "null".
  root.replaceChildren(sheet);
  root.querySelectorAll("[data-prop]").forEach((n) => n.addEventListener("focusin", () => {
    const id = n.closest("[data-prop]").dataset.prop;
    if (CE.activa !== id) { CE.activa = id; cePlot(true); }
  }));
  ceDock(root);
}

/* ---------- the plot ---------- */

function ceDock(root) {
  if (typeof createDock !== "function" || typeof mountVisual !== "function") return;
  CE.dock = createDock({ host: root, storageKey: "amplada-dock", tabs: [{ id: "grafic", label: "Gràfic", mount: (panel) => {
    CE.plot = mountVisual(panel, { ...cePlotOptions(), compact: true, readOnly: true, reveal: "never", actions: ceAmbCami() ? [{ id: "cami", label: "Fes servir aquest camí", run: ceUsaCami }] : [] });
    return () => { CE.plot?.destroy(); CE.plot = null; };
  } }] });
  // Open beside the sheet on a wide screen; on a phone the student opens it.
  if (!matchMedia("(max-width: 900px)").matches) CE.dock.open("grafic", { focus: false });
  const obre = el("button", { type: "button", class: "btn small", text: "Gràfic" });
  obre.addEventListener("click", () => CE.dock.open("grafic"));
  const tools = el("div", { class: "ce-dock-tools" }, obre);
  root.querySelector(".ce-bar-in").append(tools);
}

function ceProp() { return CE.repte.propietats.find((p) => p.id === CE.activa) || null; }

function cePlotOptions() {
  // What the plot shows follows the property the student is working on.
  const p = ceProp(), c = p ? ceCert(p.id) : null, kind = p?.certificat;
  const valor = Number.isFinite(Number(CE.entrada.valor)) ? Number(CE.entrada.valor) : CE.entrada.valor || null;
  const o = { f: CE.entrada.funcio.trim() || null, a: [0, 0], fa: valor, mode: "limit", paths: [], bound: null, direction: null };
  if (kind === "camins" || kind === "camins_opcionals" || kind === "parcial_cami") o.paths = c.camins.filter((q) => q.x.trim() && q.y.trim()).map((q, i) => ({ x: q.x, y: q.y, label: `Camí ${i + 1}` }));
  if (kind === "fita" && c.fita.trim()) o.bound = { G: c.fita, kind: /diferenciable/i.test(p.etiqueta) ? "dif" : "cont" };
  if (kind === "direccio") {
    const u = Number(c.direccio.u), w = Number(c.direccio.w);
    o.mode = "derivades";
    if (Number.isFinite(u) && Number.isFinite(w) && (u || w)) o.direction = [u, w];
  }
  if (/diferenciable|parcial|direccional/i.test(p?.etiqueta || "") && kind !== "camins") o.mode = "derivades";
  if (CE.repte.varietat) o.paths.push({ ...CE.repte.varietat, name: "M" });  // what the extrema are conditioned to
  return o;
}

let ceTimer = 0;
function cePlot(now = false) {
  clearTimeout(ceTimer);
  ceTimer = setTimeout(() => { if (CE.plot) CE.plot.set(cePlotOptions()); }, now ? 0 : 150);
}

const CE_CAMINS = ["camins", "camins_opcionals", "parcial_cami"];
function ceAmbCami() {
  // The property a path of the plot can go to: the one being worked on, or else the first that takes one.
  const amb = CE.repte.propietats.filter((q) => CE_CAMINS.includes(q.certificat));
  return amb.find((q) => q.id === CE.activa) || amb[0];
}

function ceUsaCami() {
  // The path drawn on the plot goes to the first empty path of the property (or replaces the last one).
  const p = ceAmbCami();
  if (!p || !CE.plot) return;
  const c = ceCert(p.id), path = CE.plot.path(), i = c.camins.findIndex((q) => !q.x.trim() && !q.y.trim());
  const k = i >= 0 ? i : c.camins.length - 1;
  c.camins[k] = { x: path.x, y: path.y };
  ceSaveDraft();
  const row = $(`#view-contraexemples [data-prop="${p.id}"] [data-cami="${k}"]`);
  if (row) { const [x, y] = row.querySelectorAll("input"); x.value = path.x; y.value = path.y; y.focus(); }
  CE.activa = p.id;
  cePlot(true);
}

/* ---------- results ---------- */

function ceResum(res) {
  const text = res.superat
    ? (res.rigoros ? "Repte superat: totes les propietats estan demostrades."
      : "Repte superat, però alguna propietat només és plausible. Per demostrar una fita, escriu $f$ en polars i fita el factor angular.")
    : "Encara no: alguna propietat no es compleix o no està demostrada.";
  return math(el("div", { class: `ce-resum ${res.superat ? "ok" : "bad"}`, text }));
}

function ceExemple(ex, superat) {
  if (!ex) return null;
  const certs = Object.entries(ex.certificats || {}).map(([prop, c]) => {
    const parts = [];
    (c.camins || []).forEach((p, i) => parts.push(`camí ${i + 1}: (${p.x}, ${p.y})`));
    if (c.fita) parts.push(`G(r) = ${c.fita}`);
    if (c.direccio) parts.push(`v = (${c.direccio.u}, ${c.direccio.w})`);
    if (c.parcial) parts.push(`∂f/∂${c.parcial}`);
    const label = CE.repte.propietats.find((pp) => pp.id === prop)?.etiqueta || prop;
    return el("li", {}, math(el("span", { text: `${label}: ` })), el("code", { text: parts.join(", ") }));
  });
  return el("details", { class: "ce-more ce-exemple", ...(superat ? { open: "" } : {}) },
    el("summary", { text: superat ? "Una solució" : "Una solució (professorat)" }),
    el("p", {}, el("code", { text: `f(x,y) = ${ex.funcio}` }), el("span", { text: ", " }), el("code", { text: `f(0,0) = ${ex.valor}` })),
    certs.length ? el("ul", { class: "ce-help" }, ...certs) : null,
    ceNotes(CE.repte, math(el("p", { text: ex.explicacio }))),
    ceTheoryChips(ex.teoria_reservada, "Exemple semblant:"));
}

/* ---------- check ---------- */

function ceSympy(text, vars, what) {
  // One syntax for the student: what the plot reads (2x, x², |x|, √x…) is sent in the checker's own syntax.
  const s = String(text).trim();
  if (!s) return s;
  try { return Vis.fn(s, { vars, allow: false }).sympy(); } catch (e) { throw new Error(`${what}: ${e.message}`); }
}

function cePayload() {
  const r = CE.repte;
  const certificats = {};
  for (const p of r.propietats) {
    if (p.certificat === "cap") continue;
    const c = ceCert(p.id);
    const camins = c.camins.filter((cm) => cm.x.trim() || cm.y.trim())
      .map((cm, i) => ({ x: ceSympy(cm.x, ["t"], `Camí ${i + 1}`), y: ceSympy(cm.y, ["t"], `Camí ${i + 1}`) }));
    const cert = {};
    if (["camins", "camins_opcionals", "parcial_cami"].includes(p.certificat) && camins.length) cert.camins = camins;
    if (p.certificat === "parcial_cami") cert.parcial = c.parcial;
    if (p.certificat === "fita" && c.fita.trim()) cert.fita = ceSympy(c.fita, ["r"], "G(r)");
    if (p.certificat === "direccio" && (c.direccio.u.trim() || c.direccio.w.trim())) {
      cert.direccio = { u: ceSympy(c.direccio.u, [], "v"), w: ceSympy(c.direccio.w, [], "v") };
    }
    certificats[p.id] = cert;
  }
  return { funcio: ceSympy(CE.entrada.funcio, ["x", "y"], "f(x,y)"), valor: ceSympy(CE.entrada.valor || "0", [], "f(0,0)"), certificats };
}

async function ceComprova() {
  const r = CE.repte;
  if (CE.enviant === r) return;
  let body;
  try {
    body = typeof Vis !== "undefined" ? cePayload() : { funcio: CE.entrada.funcio, valor: CE.entrada.valor || "0", certificats: {} };
  } catch (err) {
    $("#ce-error").textContent = err.message;
    return;
  }
  $("#ce-error").textContent = "";
  CE.enviant = r;
  $("#ce-comprova").disabled = true;
  $("#ce-status").textContent = "Comprovant…";
  try {
    const resultat = await api(`/api/contraexemples/${r.id}/comprova`, { method: "POST", body: JSON.stringify(body) });
    // Verdicts are indexed by property position: they must never be painted onto another challenge.
    if (CE.repte !== r) return;
    CE.resultat = resultat;
    CE.plot?.destroy();
    CE.plot = null;
    CE.dock?.destroy();
    CE.dock = null;
    const { scrollTop } = $(".ce-scroll");
    const camps = () => [...$(".ce-scroll").querySelectorAll("input, select, textarea")];
    const camp = document.activeElement, n = camps().indexOf(camp);
    const seleccio = n >= 0 && camp.matches("input[type=text], textarea") ? [camp.selectionStart, camp.selectionEnd] : null;
    ceRender();
    // The sheet is a new one: the student goes on where they were, and the bar says how it went.
    $(".ce-scroll").scrollTop = scrollTop;
    const ara = camps()[n] || $("#ce-comprova");
    ara.focus({ preventScroll: true });
    if (seleccio) ara.setSelectionRange(...seleccio);
    const be = resultat.veredictes.filter((v) => ["ok", "plausible"].includes(v.estat)).length;
    const avis = $("#ce-status");
    // The bar is new too: a screen reader only announces what changes in it once it is there.
    setTimeout(() => { avis.textContent = resultat.superat ? "Repte superat" : `Encara no: ${be} de ${resultat.veredictes.length}`; }, 100);
  } catch (err) {
    if (CE.repte !== r) return;
    $("#ce-status").textContent = err.message;
  } finally {
    if (CE.enviant === r) {
      CE.enviant = null;
      const b = $("#ce-comprova");
      if (b) b.disabled = false;
    }
  }
}

window.addEventListener("hashchange", () => { if (!location.hash.startsWith("#/contraexemples/")) ceTanca(); });
