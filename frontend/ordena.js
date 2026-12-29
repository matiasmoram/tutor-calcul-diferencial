"use strict";

/* Ordena la demostració: the student rebuilds a proof of the notes from its lines, shuffled and with some that do not
   belong. The server marks the order (no model is called) and never says which lines are wrong or what each one uses.
   A line goes to the end with a press, or before the line whose «Insereix» was pressed; with a mouse it can be dragged.
   Shares el(), math(), prose(), api(), crumbs(), show(), workspace(), desaEsborrany(), desaAcabat() and etiquetaCurta() with
   app.js, linkCitations() with cites.js, iAra() with connexions.js, and fila(), icona() and verdicte() with errades.js. */

const OR_FALLES = { salt: "Aquí hi ha un salt", falsa: "Aquesta línia no és vàlida", parts: "Parts barrejades" };
const OR_ICONES = {
  insereix: "M9 3v12M3 9h12",
  puja: "M9 15V4M4 9l5-5 5 5",
  baixa: "M9 3v11M4 9l5 5 5-5",
  treu: "M4 4l10 10M14 4L4 14",
};

// `abans` is the line the next one goes before (null: at the end). `enviant` is the proof whose check is in flight.
const OR = { llista: null, demo: null, ordre: [], abans: null, resultat: null, error: "", enviant: null, arrossega: null };

const orClau = (id) => `ordena/${id}`;  // the draft and the «done» mark go with the ones of the exercises (app.js)
const orEsborrany = (id) => JSON.parse(llegeixEsborrany(orClau(id)) || "[]");
const orLinies = (n) => `${n} ${n === 1 ? "línia" : "línies"}`;

/* ---------- list ---------- */

function orEstat(d) {
  if (acabat(orClau(d.id))) return "Ordenada";
  return orEsborrany(d.id).length ? "Començada" : orLinies(d.linies_bones);
}

async function viewOrdenaInici() {
  show("ordena");
  OR.demo = null;
  crumbs([["Inici", "#/"], ["Ordena la demostració", null]]);
  const root = $("#view-ordena"), req = routeReq;
  root.className = "page";
  root.replaceChildren(carregant());
  OR.llista ??= await api("/api/ordena");
  if (req !== routeReq) return;
  const temes = [...new Set(OR.llista.map((d) => d.apunts.tema))].sort((a, b) => a - b);
  root.replaceChildren(
    el("h1", { class: "title", text: "Ordena la demostració" }),
    el("p", { class: "lede", text: "Tens les línies d'una demostració dels apunts, barrejades, i algunes que hi sobren. Tria les bones i posa-les en un ordre en què cada una se segueixi de les anteriors." }),
    ...temes.map((t) => el("section", { class: "or-tema" },
      el("h2", { text: `Tema ${t}` }),
      el("div", { class: "picks" }, ...OR.llista.filter((d) => d.apunts.tema === t).map((d) =>
        fila({ href: `#/ordena/${d.id}`, etiqueta: etiquetaCurta(d.apunts.etiqueta), nom: d.titol, llest: orEstat(d) }))))));
}

/* ---------- a proof ---------- */

async function viewOrdena(id) {
  show("ordena");
  const root = $("#view-ordena"), req = routeReq;
  root.className = "page";
  root.replaceChildren(carregant());
  const [demo] = await Promise.all([api(`/api/ordena/${id}`), ensureCites()]);
  if (req !== routeReq) return;
  resultatReservat = demo.apunts.id;  // the notes prove it: a link to it would be the solution
  crumbs([["Inici", "#/"], ["Ordena la demostració", "#/ordena"], [demo.titol, null]]);
  // A line that has changed since the draft was kept has another id: it goes back to the ones to choose from.
  const ordre = orEsborrany(id).filter((k) => demo.linies.some((l) => l.id === k));
  Object.assign(OR, { demo, ordre, abans: null, resultat: null, error: "", enviant: null, arrossega: null });
  orMunta();
}

function orMunta() {
  const d = OR.demo, root = $("#view-ordena");
  root.className = "work or-work";
  workspace(true);
  const demo = el("div", { id: "or-demo" });
  const taula = el("section", { class: "or-desk", id: "or-desk", "aria-labelledby": "or-t-tria" },
    el("h2", { id: "or-t-tria", text: "Línies per triar" }),
    el("p", { class: "or-ajuda", id: "or-ajuda" }),
    el("ul", { class: "or-tria", id: "or-tria" }));
  const comprova = el("button", { type: "button", class: "btn primary", id: "or-comprova", text: "Comprova" });
  comprova.addEventListener("click", orComprova);
  orDeixaAnar(demo, (y) => orPosa(OR.arrossega, orLloc(y)));
  orDeixaAnar(taula, () => { if (OR.ordre.includes(OR.arrossega)) orTreu(OR.arrossega); });
  root.replaceChildren(
    el("div", { class: "or-panes" },
      el("section", { class: "or-sheet" }, el("div", { class: "work-col or-col" },
        el("h1", { class: "title or-title", text: d.titol }),
        orCites(prose(d.enunciat, "course or-enunciat")),
        d.avis ? orCites(math(el("p", { class: "or-ajuda", text: d.avis }))) : null,
        el("h2", { id: "or-t-demo", text: "La teva demostració" }),
        demo,
        el("div", { id: "or-final" }))),
      taula),
    el("div", { class: "or-bar" }, el("div", { class: "or-bar-in" }, el("div", { id: "or-estat" }), el("div", { class: "or-accions", id: "or-accions" }, comprova))),
    el("div", { class: "sr", id: "or-diu", role: "status" }));
  orPinta();
}

function orDiu(text) {
  // Emptied first: the same words twice («Línia treta») are announced twice.
  const node = $("#or-diu");
  node.textContent = "";
  setTimeout(() => { node.textContent = text; }, 60);
}

const orCites = (node) => linkCitations(node, OR.demo.apunts.tema);
const orFeta = () => OR.resultat?.resultat === "completa";
const orText = (clau) => OR.demo.linies.find((l) => l.id === clau).text;
const orFiles = () => [...document.querySelectorAll("#or-demo .or-linia")];
const orFila = (clau) => $(`#or-demo [data-linia="${clau}"]`);

function orIcona(nom) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 18 18");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", OR_ICONES[nom]);
  svg.append(path);
  return svg;
}

function orEina(accio, titol, i, run, off = false) {
  // aria-disabled, not disabled: the button that has just moved a line to an end keeps the focus.
  const b = el("button", { type: "button", class: "icon-btn", "data-accio": accio, title: titol, "aria-label": `${titol}: línia ${i + 1}`, ...(off ? { "aria-disabled": "true" } : {}) }, orIcona(accio));
  if (!off) b.addEventListener("click", run);
  return b;
}

function orLinia(clau, i) {
  const r = OR.resultat, bones = r ? r.posicio ?? OR.ordre.length : 0;
  const li = el("li", { class: "or-linia", "data-linia": clau, tabindex: "-1" },
    el("div", { class: "or-num" }, i < bones ? icona("ok") : null, i < bones ? el("span", { class: "sr", text: "Bé." }) : null,
      el("span", { "aria-hidden": "true", text: String(i + 1) })),
    orCites(math(el("div", { class: "or-text course", text: orText(clau) }))));
  if (!orFeta()) {
    orArrossegable(li, clau);
    li.append(el("div", { class: "or-eines" },
      OR.ordre.length < OR.demo.linies.length ? orEina("insereix", "Insereix una línia abans", i, () => orObre(clau)) : null,
      orEina("puja", "Puja", i, () => orMou(clau, -1), i === 0),
      orEina("baixa", "Baixa", i, () => orMou(clau, 1), i === OR.ordre.length - 1),
      orEina("treu", "Treu", i, () => orTreu(clau))));
  }
  if (r?.posicio === i) {
    li.classList.add("or-falla");
    li.append(el("div", { class: "or-nota", id: "or-nota", tabindex: "-1" }, verdicte("bad", OR_FALLES[r.resultat]), orCites(math(el("p", { text: r.avis })))));
  }
  return li;
}

function orPinta() {
  const d = OR.demo, feta = orFeta(), n = OR.ordre.length;
  $("#view-ordena").classList.toggle("or-feta", feta);
  const files = OR.ordre.map(orLinia);
  if (OR.abans) {
    const cancela = el("button", { type: "button", class: "link-btn", text: "Cancel·la" });
    cancela.addEventListener("click", orTanca);
    files.splice(OR.ordre.indexOf(OR.abans), 0, el("li", { class: "or-aqui" }, el("span", { text: "La línia que triïs anirà aquí." }), cancela));
  }
  $("#or-demo").replaceChildren(n
    ? el("ol", { class: "or-ordre", "aria-labelledby": "or-t-demo" }, ...files)
    : el("p", { class: "or-buida", text: "Encara no hi ha cap línia. Tria per on ha de començar." }));

  const queden = d.linies.filter((l) => !OR.ordre.includes(l.id));
  $("#or-desk").hidden = feta;
  $("#or-ajuda").textContent = !queden.length ? "No en queda cap." : OR.abans
    ? `Tria la que ha d'anar abans de la línia ${OR.ordre.indexOf(OR.abans) + 1}.`
    : `La demostració té ${orLinies(d.linies_bones)}. En sobren ${d.linies.length - d.linies_bones}. Prem-ne una per afegir-la al final${matchMedia("(pointer: fine)").matches ? ", o arrossega-la al seu lloc" : ""}.`;
  $("#or-tria").replaceChildren(...queden.map((l) => {
    const b = el("button", { type: "button", class: "or-peca course", text: l.text });
    b.addEventListener("click", () => orAfegeix(l.id));
    const li = el("li", { "data-linia": l.id }, math(b));
    orArrossegable(li, l.id);
    return li;
  }));
  orPintaBarra();
}

function orPintaBarra() {
  const r = OR.resultat, n = OR.ordre.length, total = OR.demo.linies_bones;
  const estat = OR.enviant ? el("span", { class: "muted", text: "Comprovant…" })
    : OR.error ? el("span", { class: "error-text", text: OR.error })
    : orFeta() ? verdicte("ok", "Demostració ordenada")
    : r?.resultat === "incompleta" ? verdicte("ok", orFalten())
    : r ? verdicte("bad", `Mira la línia ${r.posicio + 1}`)
    : el("span", { class: "muted", text: `${n} de ${total} línies` });
  $("#or-estat").replaceChildren(estat);
  if (!orFeta()) $("#or-comprova").disabled = !n || !!OR.enviant;
}

function orFalten() {
  const n = OR.demo.linies_bones - OR.ordre.length;
  return `Fins aquí, bé. ${n === 1 ? "Falta" : "Falten"} ${orLinies(n)}.`;
}

/* ---------- moving lines ---------- */

function orCanvia(ordre) {
  // Any change makes the last correction old. On one column the lines to choose from stay where they were on the screen.
  const taula = $("#or-desk"), abans = taula.getBoundingClientRect().top;
  Object.assign(OR, { ordre, abans: null, resultat: null, error: "" });
  desaEsborrany(orClau(OR.demo.id), ordre.length ? JSON.stringify(ordre) : "");
  orPinta();
  $(".or-panes").scrollTop += taula.getBoundingClientRect().top - abans;
}

function orPosa(clau, lloc) {
  // `lloc` counts the lines as they are now, the moved one included.
  const abans = OR.ordre.slice(0, lloc).filter((k) => k !== clau), despres = OR.ordre.slice(lloc).filter((k) => k !== clau);
  orCanvia([...abans, clau, ...despres]);
  orDiu(`Ara és la línia ${abans.length + 1}.`);
}

function orAfegeix(clau) {
  const botons = () => [...document.querySelectorAll("#or-tria button")];
  const i = botons().findIndex((b) => b.parentElement.dataset.linia === clau), inserida = OR.abans;
  orPosa(clau, inserida ? OR.ordre.indexOf(inserida) : OR.ordre.length);
  if (inserida) {
    orFila(clau).focus({ preventScroll: true });
    orFila(clau).scrollIntoView({ block: "center" });
  } else (botons()[Math.min(i, botons().length - 1)] || $("#or-comprova")).focus({ preventScroll: true });
}

function orMou(clau, pas) {
  const i = OR.ordre.indexOf(clau);
  orPosa(clau, pas < 0 ? i - 1 : i + 2);
  const boto = orFila(clau).querySelector(`[data-accio="${pas < 0 ? "puja" : "baixa"}"]`);
  boto.focus({ preventScroll: true });
  orFila(clau).scrollIntoView({ block: "nearest" });
}

function orTreu(clau) {
  const i = OR.ordre.indexOf(clau);
  orCanvia(OR.ordre.filter((k) => k !== clau));
  orDiu("Línia treta.");
  (orFiles()[Math.min(i, OR.ordre.length - 1)]?.querySelector('[data-accio="treu"]') || $("#or-tria button")).focus({ preventScroll: true });
}

function orObre(clau) {
  OR.abans = clau;
  orPinta();
  $("#or-tria button").focus({ preventScroll: true });
  $("#or-t-tria").scrollIntoView({ block: "start" });
  orDiu($("#or-ajuda").textContent);
}

function orTanca() {
  const clau = OR.abans;
  OR.abans = null;
  orPinta();
  orFila(clau).querySelector('[data-accio="insereix"]').focus();
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && OR.demo && OR.abans && $("#view-ordena").contains(e.target)) orTanca();
});

/* ---------- dragging (with a mouse; a press does the same) ---------- */

function orArrossegable(li, clau) {
  li.draggable = true;
  li.addEventListener("dragstart", (e) => {
    OR.arrossega = clau;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", "");
    li.classList.add("or-arrossegada");
  });
  li.addEventListener("dragend", () => {
    OR.arrossega = null;
    li.classList.remove("or-arrossegada");
    orMarcaLloc(null);
  });
}

function orDeixaAnar(caixa, run) {
  caixa.addEventListener("dragover", (e) => {
    if (!OR.arrossega) return;
    e.preventDefault();
    orMarcaLloc(caixa.id === "or-demo" ? orLloc(e.clientY) : null);
  });
  caixa.addEventListener("drop", (e) => {
    if (!OR.arrossega) return;
    e.preventDefault();
    run(e.clientY);
    OR.arrossega = null;
  });
}

function orLloc(y) {
  const files = orFiles();
  const i = files.findIndex((n) => { const b = n.getBoundingClientRect(); return y < b.top + b.height / 2; });
  return i < 0 ? files.length : i;
}

function orMarcaLloc(lloc) {
  const files = orFiles();
  files.forEach((n, i) => {
    n.classList.toggle("or-abans", i === lloc);
    n.classList.toggle("or-despres", i === files.length - 1 && lloc === files.length);
  });
}

/* ---------- check ---------- */

async function orComprova() {
  const demo = OR.demo, ordre = OR.ordre;
  if (OR.enviant) return;
  Object.assign(OR, { enviant: demo, error: "", abans: null });
  orPinta();  // the whole page, not only the bar: the place open for a line is closed too
  let resultat = null, error = "";
  try {
    resultat = await api(`/api/ordena/${demo.id}/comprova`, { method: "POST", body: JSON.stringify({ ordre }) });
  } catch (err) {
    error = err.message;
  }
  if (OR.demo !== demo) return;
  OR.enviant = null;
  // The student went on moving lines meanwhile: the correction is of another order.
  if (OR.ordre !== ordre) return orPintaBarra();
  // A place opened during the wait is closed: a finished proof has none, and otherwise the focus goes to the result.
  Object.assign(OR, { resultat, error, abans: null });
  orPinta();
  if (error) return orAcabaComprova(error);
  if (resultat.posicio !== null) {
    $("#or-nota").focus({ preventScroll: true });
    orFiles()[resultat.posicio].scrollIntoView({ block: "nearest" });
  } else if (orFeta()) orTancament();
  else orAcabaComprova(orFalten());
}

function orAcabaComprova(text) {
  // The button was disabled while the answer came, and that took the focus away.
  $("#or-comprova").focus({ preventScroll: true });
  orDiu(text);
}

/* ---------- once it is in order ---------- */

function orTancament() {
  const { demo, resultat } = OR;
  desaAcabat(orClau(demo.id));
  resultatReservat = null;
  const torna = el("button", { type: "button", class: "btn", text: "Torna a començar" });
  torna.addEventListener("click", () => {
    Object.assign(OR, { ordre: [], resultat: null });
    resultatReservat = demo.apunts.id;
    desaEsborrany(orClau(demo.id), "");
    orMunta();
    $("#or-tria button").focus({ preventScroll: true });
  });
  $("#or-accions").replaceChildren(torna, el("a", { class: "btn primary", href: "#/ordena", text: "Una altra demostració" }));
  const titol = el("h2", { tabindex: "-1", text: "Per què funciona?" });
  $("#or-final").replaceChildren(titol, ...resultat.preguntes.map((p, i) => orPregunta(demo, p, i)),
    el("div", { class: "or-paper" },
      el("p", { text: "Ara tanca aquesta pàgina i escriu-la sencera en paper, sense mirar." }),
      el("p", { class: "muted" }, "Després, compara-la amb la dels ", el("a", { href: demo.apunts.pdf, target: "_blank", rel: "noopener", text: `apunts del Tema ${demo.apunts.tema}, pàg. ${demo.apunts.pagina}` }),
        ". La redacció d'aquí n'és una adaptació.")),
    ...[iAra(resultat.seguir, "ordena", demo.id)].filter(Boolean));
  titol.focus({ preventScroll: true });
  titol.scrollIntoView({ block: "start" });
  orDiu("Demostració ordenada.");
}

function orPregunta(demo, pregunta, i) {
  const sortida = el("div", { class: "or-resposta", role: "status" });
  const comprova = el("button", { type: "button", class: "btn small", text: "Comprova la resposta" });
  comprova.disabled = true;
  const opcions = pregunta.opcions.map((text, k) => {
    const radio = el("input", { type: "radio", name: `or-pregunta-${i}`, value: String(k) });
    radio.addEventListener("change", () => { comprova.disabled = false; sortida.replaceChildren(); });
    return el("label", { class: "or-opcio" }, radio, math(el("span", { class: "course", text })));
  });
  const bloc = orCites(el("fieldset", { class: "or-pregunta" }, math(el("legend", { class: "course", text: pregunta.text })), ...opcions, comprova, sortida));
  comprova.addEventListener("click", async () => {
    const triada = () => Number(bloc.querySelector("input:checked").value), opcio = triada();
    sortida.replaceChildren(el("span", { class: "muted", text: "Comprovant…" }));
    try {
      const r = await api(`/api/ordena/${demo.id}/preguntes/${i}`, { method: "POST", body: JSON.stringify({ opcio }) });
      if (triada() !== opcio) return;  // another option since: this answer is not about it
      sortida.replaceChildren(r.correcta ? verdicte("ok", "Correcte") : verdicte("bad", "No"), ...(r.ajuda ? [orCites(math(el("p", { text: r.ajuda })))] : []));
    } catch (err) {
      sortida.replaceChildren(el("p", { class: "error-text", text: err.message }));
    }
  });
  return bloc;
}
