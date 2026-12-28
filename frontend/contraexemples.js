"use strict";

/* Contraexemples: the student writes f(x,y) off the origin and f(0,0), plus a certificate for each property that needs one
   (paths, a radial bound, a direction). Every verdict comes from sympy on the server; no model is called.
   A challenge is a workspace: the sheet with the statement and the properties, and beside it the plot of the f being
   written (mountVisual of visual.js), with the paths, the direction or the bound drawn as they are typed.
   Shares el(), math(), api(), crumbs(), show(), workspace(), theoryButton(), linkCitations(), etiquetaDificultat() and acabat() with
   app.js, createDock() with dock.js and mountVisual() and Vis with the visual files. */

const CE_ESTATS = {
  ok: ["ok", "Demostrat", ""],
  plausible: ["warn", "Plausible", "Comprovat en molts punts, però no demostrat"],
  falla: ["bad", "No es compleix", "És falsa per a la teva funció"],
  indeterminat: ["neutral", "No demostrat", "Potser és certa, però no queda demostrada"],
};
const CE_AJUDA = [
  "La mateixa $f$ ha de complir totes les propietats. Algunes demanen també un certificat, la dada que les prova: uns camins, una fita o una direcció.",
  "Cada propietat surt com a «Demostrat», «Plausible» (comprovat en molts punts, sense demostració), «No demostrat» (no se sap) o «No es compleix».",
  "Escriu com a la llibreta: xy/(x²+y²), √(x²+y²), ∛(xy), |x|, 2x. O bé amb el teclat: x*y/(x^2+y^2), sqrt(…), cbrt(…), abs(x). També pots enganxar LaTeX.",
  "Funcions: sin, cos, tan, exp, log (el neperià), arctan, sign (el signe: 1, 0 o −1), max(…, …), min(…, …).",
  "Posa entre parèntesis tot el denominador i tot el que va dins d'una arrel. A «Es llegeix» veus com s'ha entès.",
  "Variables: x i y a la funció; t als camins; r a la fita.",
  "La fórmula ha de valer a tot el pla fora de l'origen: sin(1/x) no serveix, perquè no està definida a l'eix x = 0.",
  "Constants entre 10⁻⁶ i 10⁶, i com a molt 300 caràcters.",
];

// `enviant` is the challenge whose check is in flight (null when none).
const CE = { reptes: null, repte: null, entrada: null, resultat: null, enviant: null, plot: null, dock: null, activa: null, versio: 0 };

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
  CE.repte = null;  // a check still running has nowhere to be shown
  CE.resultat = null;
  const root = $("#view-contraexemples");
  root.className = root.className.replace(/\bwork\b|\bce-work\b|\bce-buit\b|\bdock-open\b/g, "").trim();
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
    el("p", { class: "lede", text: "Cada repte demana una funció amb propietats a l'origen que semblen incompatibles. L'escrius tu, i cada propietat es comprova per separat." }),
    ...temes.map((t) => el("section", { class: "ce-tema" },
      el("h2", { text: `Tema ${t}` }),
      el("ul", { class: "ce-items" }, ...reptes.filter((r) => r.tema === t).map((r) => el("li", {},
        el("a", { class: "ce-item", href: `#/contraexemples/${r.id}` },
          math(el("span", { class: "ce-item-name", text: r.titol })),
          el("span", { class: "ce-item-dif" }, el("span", { "data-estat": r.id }, ceEstatLlista(r.id)), el("span", { text: etiquetaDificultat(r.dificultat) })))))))));
}

function ceEstatLlista(id) {
  if (acabat(ceDraftKey(id))) return verdicte("ok", "Superat");
  return ceLoadDraft(id)?.funcio.trim() ? el("span", { text: "Començat" }) : null;
}

/* ---------- a challenge ---------- */

function ceDraftKey(id) { return `ce:${id}`; }
function ceSaveDraft() {
  try { sessionStorage.setItem(ceDraftKey(CE.repte.id), JSON.stringify(CE.entrada)); } catch { /* storage unavailable */ }
}
function ceLoadDraft(id) {
  // Only what has the shape of an answer: a draft of an older version of the page must not break this one.
  let d;
  try { d = JSON.parse(sessionStorage.getItem(ceDraftKey(id)) || "null"); } catch { return null; }
  if (typeof d?.funcio !== "string" || typeof d.valor !== "string") return null;
  const text = (v) => (typeof v === "string" ? v : "");
  const certificats = Object.fromEntries(Object.entries(d.certificats || {}).map(([prop, c]) => [prop, {
    camins: [0, 1].map((i) => ({ x: text(c?.camins?.[i]?.x), y: text(c?.camins?.[i]?.y) })),
    fita: text(c?.fita), direccio: { u: text(c?.direccio?.u), w: text(c?.direccio?.w) }, parcial: c?.parcial === "y" ? "y" : "x" }]));
  return { funcio: d.funcio, valor: d.valor, certificats };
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
  const [repte] = await Promise.all([api(`/api/contraexemples/${id}`), ensureTeoriaIndex(), getCeReptes()]);
  if (location.hash !== hash) return;  // a slower load must not replace the challenge opened since
  crumbs([["Inici", "#/"], ["Contraexemples", "#/contraexemples"], [repte.titol.replace(/\$([^$]*)\$/g, "$1"), null]]);
  CE.repte = repte;
  CE.resultat = null;
  CE.entrada = ceLoadDraft(id) || { funcio: "", valor: "0", certificats: {} };
  CE.activa = repte.propietats.find((p) => p.certificat !== "cap")?.id || null;
  ceRender();
}

function ceInput(label, value, onInput, attrs = {}) {
  const input = el("input", { type: "text", class: "field ce-input", spellcheck: "false", autocomplete: "off", autocapitalize: "off", maxlength: String(CE_MAX), value, ...attrs });
  input.addEventListener("input", () => { onInput(input.value); ceCanvi(); });
  return el("label", { class: "ce-field" }, math(el("span", { class: "ce-label", text: label })), input);
}

const CE_CANVIAT = "Has canviat la resposta: torna a comprovar.";

function ceCanvi() {
  // Every edit of the answer goes through here: the function, f(0,0), a certificate, the partial derivative chosen.
  CE.versio++;
  ceSaveDraft();
  cePlot();
  ceError(null);
  ceRetira();
}

function ceRetira() {
  // A verdict is about the text that was sent. Once the text is another one there is no verdict: nothing of it stays, nor
  // the solution that passing had opened.
  if (!CE.resultat) return;
  CE.resultat = null;
  cePinta();
  $("#ce-status").textContent = CE_CANVIAT;
}

function ceLectura(parts, inputs) {
  // How the formulas typed were understood, drawn as mathematics: xy/x²+y² is not xy/(x²+y²), and here it shows.
  // parts() gives [name, text, variables] of each field; a field that is empty or not finished yet shows nothing.
  const node = el("div", { class: "ce-lectura" });
  const pinta = () => {
    const tex = parts().flatMap(([nom, text, vars]) => {
      if (!String(text).trim()) return [];
      try { return [`${nom} = ${Vis.toTex(ceAst(text, vars))}`]; } catch { return []; }
    });
    node.replaceChildren();
    if (tex.length) node.append(math(el("span", { text: `Es llegeix: $${tex.join(",\\quad ")}$` })));
  };
  inputs.addEventListener("input", pinta);
  pinta();
  return node;
}

function cePaths(cert, prop, calen) {
  return el("div", { class: "ce-paths" }, ...cert.camins.map((p, i) => el("div", { class: "ce-row", "data-cami": String(i) },
    math(el("span", { class: "ce-row-label", text: `Camí ${i + 1}${i && !calen ? ", si cal" : ""}: $(x(t),y(t))=$` })),
    ceInput("$($", p.x, (v) => { p.x = v; }, { "aria-label": `Camí ${i + 1}, x(t)`, "data-prop": prop, "data-camp": `${prop}.${i}.x` }),
    ceInput("$,$", p.y, (v) => { p.y = v; }, { "aria-label": `Camí ${i + 1}, y(t)`, "data-prop": prop, "data-camp": `${prop}.${i}.y` }),
    math(el("span", { text: "$)$" })))));
}

function ceCertificate(prop) {
  if (prop.certificat === "cap") return null;
  const cert = ceCert(prop.id);
  const body = el("div", { class: "ce-cert" }, math(el("p", { class: "ce-help", text: prop.ajuda })));
  if (prop.certificat === "camins" || prop.certificat === "camins_opcionals") body.append(cePaths(cert, prop.id, prop.id === "no_extrem_lliure"));
  else if (prop.certificat === "fita") body.append(ceInput("$G(r) =$", cert.fita, (v) => { cert.fita = v; }, { "data-prop": prop.id, "data-camp": `${prop.id}.fita` }));
  else if (prop.certificat === "direccio") {
    body.append(el("div", { class: "ce-row" },
      ceInput("$v = ($", cert.direccio.u, (v) => { cert.direccio.u = v; }, { class: "field ce-input short", "aria-label": "Primera component de v", "data-prop": prop.id, "data-camp": `${prop.id}.u` }),
      ceInput("$,$", cert.direccio.w, (v) => { cert.direccio.w = v; }, { class: "field ce-input short", "aria-label": "Segona component de v", "data-prop": prop.id, "data-camp": `${prop.id}.w` }),
      math(el("span", { text: "$)$" }))));
  } else if (prop.certificat === "parcial_cami") {
    const select = el("select", { class: "field ce-input mid", "data-prop": prop.id, "data-camp": `${prop.id}.parcial` },
      ...["x", "y"].map((v) => el("option", { value: v, text: `∂f/∂${v}` })));
    select.value = cert.parcial;
    select.addEventListener("change", () => { cert.parcial = select.value; ceCanvi(); });
    body.append(el("label", { class: "ce-field" }, el("span", { class: "ce-label", text: "Derivada parcial" }), select), cePaths(cert, prop.id, false));
  }
  if (prop.certificat === "fita") body.append(ceLectura(() => [["G(r)", cert.fita, ["r"]]], body));
  else if (prop.certificat !== "direccio") {
    body.append(ceLectura(() => cert.camins.flatMap((c, i) => [[`x_${i + 1}(t)`, c.x, ["t"]], [`y_${i + 1}(t)`, c.y, ["t"]]]), body));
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

function ceSenseCertificat(prop) {
  if (prop.certificat === "cap") return false;
  const c = ceCert(prop.id);
  return ![c.fita, c.direccio.u, c.direccio.w, ...c.camins.flatMap((p) => [p.x, p.y])].some((text) => text.trim());
}

function ceSeguent(v, prop) {
  // What the student can do now. "Not proved" is about the certificate, "does not hold" about the function.
  if (v.estat === "falla") return `Canvia $f$: amb aquesta la propietat és falsa${prop.certificat === "cap" ? "" : ", posis el certificat que posis"}.`;
  if (v.estat === "plausible") return "Compta per superar el repte. Per estar-ne segur, demostra-ho tu a mà.";
  if (v.estat !== "indeterminat" || ceSenseCertificat(prop)) return "";  // nothing written yet: the reason says it
  return prop.certificat === "cap"
    ? "No vol dir que sigui falsa: prova d'escriure $f$ d'una manera més simple, o una altra $f$."
    : "No vol dir que sigui falsa: canvia primer el certificat i, si no en trobes cap que serveixi, la funció.";
}

function ceVerdict(v, prop) {
  // A formula that is not a function off the origin is one problem, told once under the formula.
  if (!v || v.funcio_invalida) return null;
  const seguent = ceSeguent(v, prop);
  return el("div", { class: "ce-verdict" },
    ceNotes(CE.repte, math(el("span", { class: "ce-detail", text: v.detall }))),
    seguent ? math(el("span", { class: "ce-detail ce-seguent", text: seguent })) : null,
    ["ok", "plausible"].includes(v.estat) ? null : ceTheoryChips(ceTeoriaNova(prop), "Repassa:"),
    v.calculs.length ? el("details", { class: "ce-calculs" },
      el("summary", { text: "Càlculs" }),
      ...v.calculs.map((c) => math(el("div", { text: `$${c}$` })))) : null);
}

function ceTeoriaNova(prop) {
  // What the head of the sheet does not link already.
  return prop.teoria.filter((t) => !CE.repte.teoria.some((q) => q.id === t.id));
}

function ceParaula(v, prop) {
  // On the line of the property: its verdict, or that nothing has to be written for it.
  if (!v || v.funcio_invalida) return prop.certificat === "cap" ? el("span", { class: "ce-help", text: "Es comprova sola" }) : null;
  const [cls, label, title] = CE_ESTATS[v.estat] || CE_ESTATS.indeterminat;
  const word = verdicte(cls, label);
  if (title) word.title = title;
  return word;
}

function ceClau() {
  // The brace of a function given by cases, as tall as its lines.
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 10 100");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "ce-clau");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", "M9 1 C5 1 5 4 5 10 L5 40 C5 47 4 49 1 50 C4 51 5 53 5 60 L5 90 C5 96 5 99 9 99");
  svg.append(path);
  return svg;
}

function ceSeguentRepte() {
  // The next challenge of the list that is not passed, from this one on and round.
  const r = CE.reptes, i = r.findIndex((q) => q.id === CE.repte.id);
  return [...r.slice(i + 1), ...r.slice(0, i)].find((q) => !acabat(ceDraftKey(q.id))) || null;
}

function ceRender() {
  // The sheet of the challenge, without results: cePinta() writes them in their places, now and after every check, so that
  // the fields, the folds and the plot stay as the student left them.
  const r = CE.repte;
  const root = $("#view-contraexemples");
  // A workspace: the sheet, and the plot in the dock beside it.
  root.className = "work ce-work";
  workspace(true);
  const cas = (value, set, attrs, quan) => el("div", { class: "ce-cas" }, ceInput("", value, set, attrs), math(el("span", { class: "ce-quan", text: quan })));
  const funcio = el("div", { class: "ce-funcio" },
    math(el("span", { class: "ce-label", text: "$f(x,y)=$" })), ceClau(),
    el("div", { class: "ce-casos" },
      cas(CE.entrada.funcio, (v) => { CE.entrada.funcio = v; }, { placeholder: "p. ex. x^2 + y^2", class: "field ce-input wide", "aria-label": "f(x,y) fora de l'origen", "data-camp": "funcio" }, "si $(x,y)\\neq(0,0)$"),
      cas(CE.entrada.valor, (v) => { CE.entrada.valor = v; }, { class: "field ce-input short", "aria-label": "f(0,0)", "data-camp": "valor" }, "si $(x,y)=(0,0)$")));
  const props = r.propietats.map((p, i) => el("article", { class: "ce-prop", "data-prop": p.id, "aria-labelledby": `ce-nom-${i} ce-estat-${i}` },
    el("div", { class: "ce-prop-head" },
      el("span", { class: "ce-num", text: String(i + 1) }),
      math(el("h2", { class: "ce-prop-label", id: `ce-nom-${i}`, text: p.etiqueta })),
      el("span", { class: "ce-estat", id: `ce-estat-${i}` })),
    ceCertificate(p),
    el("div", { class: "ce-resultat" })));

  const comprova = el("button", { type: "button", class: "btn", id: "ce-comprova", text: "Comprova" });
  comprova.addEventListener("click", ceComprova);
  const pista = el("details", { class: "ce-more" }, el("summary", { text: "Pista" }), ceNotes(r, math(el("p", { text: r.pista }))));
  const ajuda = el("details", { class: "ce-more ce-ajuda" }, el("summary", { text: "Com s'escriu i com es comprova" }), el("ul", {}, ...CE_AJUDA.map((s) => math(el("li", { text: s })))));

  root.replaceChildren(el("section", { class: "work-sheet ce-sheet" },
    el("div", { class: "ce-scroll" },
      el("div", { class: "work-col ce-col" },
        el("header", { class: "ce-head" },
          el("div", { class: "ce-title-row" }, math(el("h1", { class: "title ce-title", text: r.titol })), el("span", { class: "ce-item-dif", text: etiquetaDificultat(r.dificultat) })),
          ceNotes(r, math(el("p", { class: "ce-enunciat course", text: r.enunciat }))),
          ceTheoryChips(r.teoria, "Teoria:")),
        el("section", { class: "ce-form" }, funcio, ceLectura(() => [["f(x,y)", CE.entrada.funcio, ["x", "y"]]], funcio),
          el("p", { class: "ce-error", id: "ce-error", role: "alert" }), el("div", { id: "ce-invalida" }), ajuda),
        el("div", { class: "ce-props" }, ...props),
        el("div", { id: "ce-resum" }),
        pista,
        el("div", { id: "ce-exemple" }))),
    el("div", { class: "ce-bar" }, el("div", { class: "work-col ce-bar-in" }, comprova, el("a", { class: "btn primary", id: "ce-seguent", hidden: "" }), el("span", { class: "ce-status", id: "ce-status", role: "status" })))));
  root.querySelectorAll("[data-prop]").forEach((n) => n.addEventListener("focusin", () => {
    const id = n.closest("[data-prop]").dataset.prop;
    if (CE.activa !== id) { CE.activa = id; cePlot(true); }
  }));
  root.querySelectorAll("input").forEach((n) => n.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); ceComprova(); }
  }));
  cePinta();
  ceDock(root);
}

function cePinta() {
  // What the last check said (CE.resultat), or nothing: every place of a result is written here and only here.
  const r = CE.repte, res = CE.resultat;
  const posa = (node, ...kids) => node.replaceChildren(...kids.filter(Boolean));
  $("#view-contraexemples").querySelectorAll(".ce-prop").forEach((n, i) => {
    const p = r.propietats[i], v = res?.veredictes[i];
    n.classList.toggle("wrong", v?.estat === "falla" && !v.funcio_invalida);
    posa(n.querySelector(".ce-estat"), ceParaula(v, p));
    const resultat = n.querySelector(".ce-resultat"), calculs = !!resultat.querySelector(".ce-calculs[open]");
    posa(resultat, ceVerdict(v, p));
    if (calculs) resultat.querySelector(".ce-calculs")?.setAttribute("open", "");
  });
  const invalida = res?.veredictes.find((v) => v.funcio_invalida);
  posa($("#ce-invalida"), invalida && math(el("p", { class: "ce-invalida" }, verdicte("bad", "Aquesta fórmula no serveix"), " ", el("span", { text: invalida.detall }))));
  posa($("#ce-resum"), res?.superat && ceResum(res));
  const exemple = $("#ce-exemple"), superat = String(!!res?.superat);
  if (exemple.dataset.superat !== superat) {  // the same one stays as the reader left it
    exemple.dataset.superat = superat;
    posa(exemple, ceExemple(res?.exemple || r.exemple, !!res?.superat));
  }
  // One next step: to check or, once passed, the next challenge.
  const seguent = $("#ce-seguent");
  seguent.hidden = !res?.superat;
  $("#ce-comprova").classList.toggle("primary", !res?.superat);
  if (!res?.superat) return;
  const repte = ceSeguentRepte();
  seguent.setAttribute("href", repte ? `#/contraexemples/${repte.id}` : "#/contraexemples");
  seguent.textContent = repte ? "Repte següent" : "Torna a la llista";
}

/* ---------- the plot ---------- */

function ceDock(root) {
  if (typeof createDock !== "function" || typeof mountVisual !== "function") return;
  CE.dock = createDock({ host: root, storageKey: "amplada-dock", tabs: [{ id: "grafic", label: "Gràfic", mount: (panel) => {
    CE.plot = mountVisual(panel, { ...cePlotOptions(), compact: true, readOnly: true, reveal: "never", actions: ceAmbCami() ? [{ id: "cami", path: true, label: "Fes servir aquest camí", run: ceUsaCami }] : [] });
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

function cePerPintar(text, vars) {
  // For the plot, what the checker would get (LaTeX too). A text the plot cannot read either goes as it is, and the plot
  // says why; one that it would read in another way than the checker is not drawn.
  try { return Vis.toSympy(ceAst(text, vars)); } catch { /* not finished, or refused */ }
  const net = ceNet(text);
  try { Vis.parse(net, { vars, params: false }); return null; } catch { return net || null; }
}

function ceEsLlegeix(text) {
  try { ceAst(text, ["x", "y"]); return true; } catch { return false; }
}

function cePlotOptions() {
  // What the plot shows follows the property the student is working on.
  $("#view-contraexemples").classList.toggle("ce-buit", !ceEsLlegeix(CE.entrada.funcio));  // nothing drawn: neither its controls
  const p = ceProp(), c = p ? ceCert(p.id) : null, kind = p?.certificat;
  const valor = ceNumero(CE.entrada.valor) ?? (CE.entrada.valor || null);
  const o = { f: cePerPintar(CE.entrada.funcio, ["x", "y"]), a: [0, 0], fa: valor, mode: "limit", paths: [], bound: null, direction: null };
  if (kind === "camins" || kind === "camins_opcionals" || kind === "parcial_cami") o.paths = c.camins.filter((q) => q.x.trim() && q.y.trim()).map((q, i) => ({ x: cePerPintar(q.x, ["t"]), y: cePerPintar(q.y, ["t"]), partial: kind === "parcial_cami" ? c.parcial : null })).filter((q) => q.x && q.y);
  if (kind === "fita" && cePerPintar(c.fita, ["r"])) o.bound = { G: cePerPintar(c.fita, ["r"]), kind: /diferenciable/i.test(p.etiqueta) ? "dif" : "cont" };
  if (kind === "direccio") {
    const u = ceNumero(c.direccio.u), w = ceNumero(c.direccio.w);
    o.mode = "derivades";
    if (u != null && w != null && (u || w)) o.direction = [u, w];
  }
  // The paths and the bound are drawn in the mode of the limit.
  if (kind === "cap" && /diferenciable|parcial|direccional/i.test(p.etiqueta)) o.mode = "derivades";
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
  Object.assign(c.camins[k], { x: path.x, y: path.y });  // the fields write on this very object
  if (matchMedia("(max-width: 900px)").matches) CE.dock.close({ focus: false });  // it covers the field
  const row = $(`#view-contraexemples [data-prop="${p.id}"] [data-cami="${k}"]`);
  if (row) { const [x, y] = row.querySelectorAll("input"); x.value = path.x; y.value = path.y; y.focus(); y.dispatchEvent(new Event("input", { bubbles: true })); }
  CE.activa = p.id;
  cePlot(true);
}

/* ---------- results ---------- */

function ceResum(res) {
  const fita = res.veredictes.some((v) => v.estat === "plausible" && CE.repte.propietats.find((p) => p.id === v.propietat)?.certificat === "fita");
  const tots = ceSeguentRepte() ? "" : " Has superat tots els reptes.";
  const text = res.rigoros ? "Repte superat: totes les propietats estan demostrades."
    : `Repte superat, però alguna propietat només és plausible: s'ha comprovat en molts punts i no s'ha demostrat.${fita ? " Per demostrar la fita, escriu $f$ en polars i fita el factor que depèn de $\\theta$." : ""}`;
  return math(el("p", { class: "ce-resum", text: text + tots }));
}

function ceExemple(ex, superat) {
  if (!ex) return null;
  const tex = (text, vars) => Vis.toTex(ceAst(text, vars));
  const certs = Object.entries(ex.certificats || {}).map(([prop, c]) => {
    const parts = [];
    (c.camins || []).forEach((p, i) => parts.push(`camí ${i + 1}, $(${tex(p.x, ["t"])},\\,${tex(p.y, ["t"])})$`));
    if (c.fita) parts.push(`$G(r)=${tex(c.fita, ["r"])}$`);
    if (c.direccio) parts.push(`$v=(${tex(c.direccio.u, [])},\\,${tex(c.direccio.w, [])})$`);
    if (c.parcial) parts.push(`$\\partial f/\\partial ${c.parcial}$`);
    const label = CE.repte.propietats.find((pp) => pp.id === prop)?.etiqueta || prop;
    return math(el("li", { text: `${label}: ${parts.join("; ")}` }));
  });
  return el("details", { class: "ce-more ce-exemple", ...(superat ? { open: "" } : {}) },
    el("summary", { text: superat ? "Una solució" : "Una solució (professorat)" }),
    math(el("p", { class: "ce-lectura", text: `$f(x,y)=${tex(ex.funcio, ["x", "y"])}$ si $(x,y)\\neq(0,0)$, i $f(0,0)=${tex(ex.valor, [])}$.` })),
    certs.length ? el("ul", { class: "ce-help" }, ...certs) : null,
    ceNotes(CE.repte, math(el("p", { text: ex.explicacio }))),
    ceTheoryChips(ex.teoria_reservada, "Exemple semblant:"));
}

/* ---------- check ---------- */

const CE_MAX = 300;  // characters of a formula, as the server counts them

class CeError extends Error {
  // A formula that cannot be read, and the field it is in.
  constructor(message, camp) { super(message); this.camp = camp; }
}

const CE_NOMS = { signe: "sign", sinus: "sin", cosinus: "cos", arrel: "sqrt" };

function ceNet(text) {
  // What a phone or a copied formula adds around the mathematics: invisible characters, $…$, a capital X, "x(t) =", a full stop.
  const s = String(text ?? "").replace(/[\u200B-\u200D\u2060\uFEFF]/g, "").trim().replace(/^\$+|\$+$/g, "").replace(/[.;,]\s*$/, "").trim()
    .replace(/^[a-zA-Z]\s*\(\s*[a-zA-Z]\s*\)\s*=\s*/, "");
  if (s.includes("\\")) return s;
  return s.replace(/[XYTR]/g, (c) => c.toLowerCase()).replace(/signe|cosinus|sinus|arrel/gi, (n) => CE_NOMS[n.toLowerCase()]);
}

function ceNumero(text) {
  // The value of a constant (1/√2 too), or null.
  try { const v = Vis.fn({ ast: ceAst(text || "0", []), params: [] }, { vars: [] }).f(); return Number.isFinite(v) ? v : null; } catch { return null; }
}

function ceAst(text, vars) {
  // The formula as a tree. Throws with what to change, in the words of this screen.
  let s = ceNet(text);
  if (s.includes("\\")) {
    s = s.replace(/^(?:\\left)?[a-zA-Z]\s*(?:\\left)?\([^()]*(?:\\right)?\)\s*=\s*/, "");
    try { s = Vis.latex.toExpr(s, vars); } catch { throw new Error("aquest LaTeX no s'entén. Deixa-hi només la fórmula, sense entorns ni text, o escriu-la amb el teclat, com x^2*y/(x^4+y^2)"); }
  }
  const e = /\d[eE][-+]?\d+/.exec(s);
  if (e) throw new Error(`«${e[0]}» es pot llegir de dues maneres. Escriu les potències de 10 com 10^(-3)`);
  if (/[=<>≤≥≠]/.test(s.replace(/^\s*(?:[a-zA-Z]\s*\([^()]*\)|[zf])\s*=/, ""))) {
    throw new Error("escriu només la fórmula, sense igualtats ni condicions. Una funció a trossos es pot escriure sovint amb |x|, sign(x), max(…, …) o min(…, …)");
  }
  try { return ceBasic(Vis.parse(s, { vars, params: false }).ast); } catch (err) {
    if (vars.includes("x") && /^«r/.test(err.message)) throw new Error("aquí no hi ha r: escriu √(x²+y²)");
    throw err;
  }
}

function ceBasic(a) {
  // sec, csc and cot through sin and cos, which are the ones the checker knows.
  if (a.k === "neg") return { ...a, a: ceBasic(a.a) };
  if (a.k === "bin") return { ...a, a: ceBasic(a.a), b: ceBasic(a.b) };
  if (a.k !== "fn") return a;
  const args = a.args.map(ceBasic), quocient = (n, d) => ({ k: "bin", op: "/", a: n, b: { k: "fn", n: d, args } });
  if (a.n === "sec") return quocient({ k: "num", v: 1 }, "cos");
  if (a.n === "csc") return quocient({ k: "num", v: 1 }, "sin");
  if (a.n === "cot") return quocient({ k: "fn", n: "cos", args }, "sin");
  return { ...a, args };
}

function ceSympy(text, vars, what, camp) {
  // One syntax for the student: what the plot reads (2x, x², |x|, √x…) is sent in the checker's own syntax.
  let s;
  try { s = Vis.toSympy(ceAst(text, vars)); } catch (e) { throw new CeError(`${what}: ${e.message.replace(/\.?$/, ".")}`, camp); }
  if (s.length > CE_MAX) throw new CeError(`${what}: la fórmula és massa llarga (com a molt ${CE_MAX} caràcters).`, camp);
  return s;
}

function ceError(err) {
  // The message goes beside the field it is about, which gets the focus; without a field, under the function.
  const root = $("#view-contraexemples");
  root.querySelectorAll("[aria-invalid]").forEach((n) => { n.removeAttribute("aria-invalid"); n.removeAttribute("aria-describedby"); });
  root.querySelectorAll(".ce-error").forEach((n) => { if (n.id === "ce-error") n.textContent = ""; else n.remove(); });
  if (!err) return;
  const camp = err.camp ? root.querySelector(`[data-camp="${err.camp}"]`) : null, cert = camp?.closest(".ce-cert");
  const lloc = cert ? el("p", { class: "ce-error", id: "ce-error-cert", role: "alert" }) : $("#ce-error");
  if (cert) cert.append(lloc);
  lloc.textContent = err.message;
  // In the middle: at the bottom, where focus() leaves the field, the bar of «Comprova» covers the message.
  lloc.scrollIntoView({ block: "center" });
  if (!camp) return;
  camp.setAttribute("aria-invalid", "true");
  camp.setAttribute("aria-describedby", lloc.id);
  camp.focus({ preventScroll: true });
}

function cePayload() {
  const r = CE.repte;
  const certificats = {};
  for (const p of r.propietats) {
    if (p.certificat === "cap") continue;
    const c = ceCert(p.id);
    // A blank path is sent blank, so that the server numbers the others as the form does.
    const camins = c.camins.map((cm, i) => (cm.x.trim() || cm.y.trim())
      ? { x: ceSympy(cm.x, ["t"], `Camí ${i + 1}, x(t)`, `${p.id}.${i}.x`), y: ceSympy(cm.y, ["t"], `Camí ${i + 1}, y(t)`, `${p.id}.${i}.y`) } : { x: "", y: "" });
    const cert = {};
    if (["camins", "camins_opcionals", "parcial_cami"].includes(p.certificat) && camins.some((cm) => cm.x)) cert.camins = camins;
    if (p.certificat === "parcial_cami") cert.parcial = c.parcial;
    if (p.certificat === "fita" && c.fita.trim()) cert.fita = ceSympy(c.fita, ["r"], "La fita G(r)", `${p.id}.fita`);
    if (p.certificat === "direccio" && (c.direccio.u.trim() || c.direccio.w.trim())) {
      cert.direccio = { u: ceSympy(c.direccio.u, [], "La direcció v", `${p.id}.u`), w: ceSympy(c.direccio.w, [], "La direcció v", `${p.id}.w`) };
    }
    certificats[p.id] = cert;
  }
  return { funcio: ceSympy(CE.entrada.funcio, ["x", "y"], "La funció f(x,y)", "funcio"), valor: ceSympy(CE.entrada.valor || "0", [], "El valor f(0,0)", "valor"), certificats };
}

function ceEstat(res) {
  if (res.superat) return "Repte superat";
  if (res.veredictes.some((v) => v.funcio_invalida)) return "La fórmula no serveix";
  const n = res.veredictes.flatMap((v, i) => (["ok", "plausible"].includes(v.estat) ? [] : [`la ${i + 1}`]));
  return `Encara no: ${n.length > 1 ? `falten ${n.slice(0, -1).join(", ")} i ${n.at(-1)}` : `falta ${n[0]}`}`;
}

async function ceComprova() {
  const r = CE.repte;
  if (CE.enviant === r) return;
  let body;
  try {
    body = cePayload();
  } catch (err) {
    ceError(err);
    return;
  }
  ceError(null);
  CE.enviant = r;
  const versio = CE.versio;
  // Not `disabled`, which would lose the focus.
  $("#ce-comprova").setAttribute("aria-disabled", "true");
  $("#ce-status").textContent = "Comprovant… Pot trigar fins a mig minut.";
  try {
    const resultat = await api(`/api/contraexemples/${r.id}/comprova`, { method: "POST", body: JSON.stringify(body) });
    if (resultat.superat) desaAcabat(ceDraftKey(r.id));  // passed, wherever the student is now
    // Verdicts are indexed by property position: they must never be painted onto another challenge.
    if (CE.repte !== r) {
      document.querySelector(`[data-estat="${r.id}"]`)?.replaceChildren(...[ceEstatLlista(r.id)].filter(Boolean));  // the list, if they are there
      return;
    }
    // Nor onto an answer that was edited meanwhile.
    if (CE.versio !== versio) { $("#ce-status").textContent = CE_CANVIAT; return; }
    CE.resultat = resultat;
    cePinta();
    $("#ce-status").textContent = ceEstat(resultat);
  } catch (err) {
    if (CE.repte !== r) return;
    if (CE.versio !== versio) { $("#ce-status").textContent = CE_CANVIAT; return; }
    $("#ce-status").textContent = err.status === 422 ? "" : err.message;
    if (err.status === 422) ceError(err);
  } finally {
    if (CE.enviant === r) {
      CE.enviant = null;
      $("#ce-comprova")?.removeAttribute("aria-disabled");
    }
  }
}

window.addEventListener("hashchange", () => { if (!location.hash.startsWith("#/contraexemples/")) ceTanca(); });
