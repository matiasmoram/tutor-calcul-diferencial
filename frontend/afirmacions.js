"use strict";

/* "Cert o fals": a quiz of statements about one tema (or centred on one result of the notes).
   The student decides true / false and justifies: a proof, or a counterexample. Statements are generated
   and verified server-side (blind solver + audit + sympy checks); grading is LLM + sympy + code.
   The quiz is one sheet: the statements numbered as a problem sheet, Cert / Fals under each, the justification once a
   verdict is chosen, and a bar at the bottom. Shares el(), math(), api(), crumbs(), show(), theoryButton() and the
   difficulty helpers with app.js, and segments(), verdicte(), icona(), fila(), titolTema(), generant() with errades.js. */

const CF_JUST = {
  correcta: ["ok", "Justificació correcta"],
  parcial: ["warn", "Justificació parcial"],
  incorrecta: ["bad", "Justificació incorrecta"],
  absent: ["neutral", "Sense justificació"],
};
const CF_PLACEHOLDER = {
  fals: "Dona un contraexemple: compleix les hipòtesis però no la conclusió.",
  cert: "Demostra-ho i cita els resultats que facis servir.",
  "": "Tria cert o fals i justifica-ho.",
};
const CF_MAX = 4000;  // characters of a justification the server accepts (grading.py)

const CF = {
  fonts: null, font: null, item: null, dificultat: "normal", disp: {}, sessionId: null, q: null,
  respostes: {}, pistes: {}, resultat: null,
  req: 0, busy: false,  // req numbers each quiz load: only the latest one may touch the page
  espera: "",  // what the bar says while the correction runs
  represa: false,  // read back from the server, not graded then: a correction may have been running at the reload
};

async function getCfFonts(fresh = false) {
  if (fresh || !CF.fonts) CF.fonts = await api("/api/afirmacions/fonts");
  return CF.fonts;
}

/* ---------- choosing a tema ---------- */

async function viewAfirmacionsInici() {
  show("afirmacions");
  crumbs([["Inici", "#/"], ["Cert o fals", null]]);
  const req = routeReq;
  const root = $("#view-afirmacions");
  cfPagina(false);
  root.replaceChildren(carregant());
  const data = await getCfFonts(true);
  if (req !== routeReq) return;
  root.replaceChildren(
    el("header", { class: "page-head" }, el("h1", { class: "title", text: "Cert o fals" })),
    el("p", { class: "lede", text: "Decideix si cada afirmació és certa; demostra-la o dona'n un contraexemple." }),
    ...data.temes.map((t) => {
      // Who may not generate sees only the results that have a quiz.
      const items = POT_GENERAR ? t.items : t.items.filter((it) => dificultatsPreparades(it.disponibles));
      const resultats = items.length ? el("details", { class: "by-result", ...(POT_GENERAR ? {} : { open: "" }) },
        el("summary", { text: "Per resultat" }),
        el("div", { class: "picks" }, ...items.map((it) => fila({ href: `#/afirmacions/${it.id}`, etiqueta: etiquetaCurta(it.etiqueta),
          nom: it.nom, llest: dificultatsPreparades(it.disponibles), buit: "Encara no hi ha cap qüestionari" })))) : null;
      return el("section", { class: "index-topic" }, titolTema(t),
        el("div", { class: "picks" }, fila({ href: `#/afirmacions/${t.id}`, etiqueta: "Tot el tema",
          llest: dificultatsPreparades(t.disponibles), buit: "Encara no hi ha cap qüestionari" })),
        resultats);
    }));
}

/* ---------- a quiz ---------- */

function cfPagina(taula) {
  // The list is a page; a quiz is a workspace: the sheet scrolls and the study dock opens beside it.
  $("#view-afirmacions").classList.toggle("page", !taula);
  $("#view-afirmacions").classList.toggle("work", taula);
  workspace(taula);
}

async function viewAfirmacions(fontId) {
  show("afirmacions");
  const req = routeReq;
  // A load of the previous page that is still running must not touch this one. A quiz left half done may be the one
  // this page opens again: only a corrected one is avoided (`excepte`).
  CF.req++;
  CF.busy = false;
  CF.espera = "";
  if (!CF.resultat) CF.q = null;
  cfPagina(false);
  $("#view-afirmacions").replaceChildren(carregant());
  const data = await getCfFonts();
  if (req !== routeReq) return;
  const tema = data.temes.find((t) => t.id === fontId);
  const item = tema ? null : data.temes.flatMap((t) => t.items).find((it) => it.id === fontId);
  if (!tema && !item) throw new Error("Aquest tema o resultat no existeix.");
  const temaN = tema ? tema.tema : item.tema;
  crumbs([["Inici", "#/"], ["Cert o fals", "#/afirmacions"], [tema ? `Tema ${temaN}` : item.etiqueta, null]]);
  Object.assign(CF, { font: fontId, item, tema: temaN, disp: (tema || item).disponibles || {}, mida: data.mida });
  CF.dificultat = triaDificultat(CF.disp, llegeixFeina(cfFeina()).dificultat || CF.dificultat);
  cfShell(tema);
  ensureTeoriaIndex();  // for the citations of the correction
  await cfCarregar({ repren: true });
}

function cfShell(tema) {
  const dificultats = segments({ label: "Dificultat", actual: CF.dificultat, ocupat: () => CF.busy,
    options: opcionsDificultat(CF.disp, (d) => `${CF.mida[d.id]} afirmacions`),
    onPick: (id) => { CF.dificultat = id; cfCarregar({ repren: true }); } });
  const nova = el("button", { type: "button", class: "btn small", id: "cf-nova", text: "Un altre qüestionari" });
  nova.addEventListener("click", cfUnAltre);
  const genera = POT_GENERAR ? el("button", { type: "button", class: "btn small", id: "cf-genera", text: "Genera'n un de nou" }) : null;
  genera?.addEventListener("click", () => { if (!CF.busy) cfCarregar({ nova: true }); });
  const titol = tema
    ? el("h1", { class: "title" }, math(el("span", { text: `Tema ${CF.tema}. ${tema.titol}` })))
    : el("h1", { class: "title" }, el("span", { class: "doc-label", text: etiquetaCurta(CF.item.etiqueta) }),
        CF.item.nom ? math(el("span", { text: ` ${CF.item.nom}` })) : null);
  cfPagina(true);
  const root = $("#view-afirmacions");
  const full = el("div", { class: "page" });
  root.replaceChildren(el("div", { class: "quiz-scroll", id: "cf-scroll" }, full));
  estudi = muntaEstudi({ host: root, tema: CF.tema, teoria: CF.item ? [CF.item] : [] });
  full.append(
    el("header", { class: "page-head" }, titol, el("div", { class: "tools", id: "cf-controls" }, dificultats, genera, nova)),
    // Not through math(): «$…$» is the syntax, not a formula.
    el("p", { class: "lede", text: "Encertar val el 30 %; justificar-ho, el 70 %. Fórmules entre $…$." }),
    el("div", { class: "doc-notice", id: "cf-avis", role: "status" }),
    el("section", { class: "result-block hidden", id: "cf-result", tabindex: "-1", "aria-label": "Resultat" }),
    el("ol", { class: "quiz", id: "cf-list" }),
    el("div", { class: "quiz-bar hidden", id: "cf-bar" },
      el("div", { class: "marks-status", id: "cf-status", role: "status" }),
      el("div", { class: "marks-actions" }, el("span", { class: "dock-tools" }, ...estudi.botons()), el("div", { class: "marks-actions-own", id: "cf-actions" }))));
}

// In sessionStorage: the quiz is shared, and what one student wrote must not be there for the next one.
function cfDraftKey() { return `cf:${CF.q?.id}`; }
function cfSaveDraft() {
  try { sessionStorage.setItem(cfDraftKey(), JSON.stringify(CF.respostes)); } catch { /* storage unavailable */ }
}
function cfLoadDraft() {
  try { return JSON.parse(sessionStorage.getItem(cfDraftKey()) || "{}") || {}; } catch { return {}; }
}

function cfOblidaDraft() {
  try { sessionStorage.removeItem(cfDraftKey()); } catch { /* storage unavailable */ }
}

function cfBusy(on) {
  // While a quiz loads or a correction runs: no other paid call (difficulty, another quiz, hints) can be fired, and the
  // answers being corrected stay as they were sent. Every handler checks CF.busy.
  CF.busy = on;
  $("#cf-controls")?.classList.toggle("busy", on);
  document.querySelectorAll("#cf-list .quiz-hint").forEach((b) => { b.disabled = on; });
  document.querySelectorAll("#cf-list textarea").forEach((t) => { t.readOnly = on; });
}

function cfStale(req, hash) {
  // A response that is not for the latest load, or arrives after the student left this page, is dropped.
  return req !== CF.req || location.hash !== hash;
}

function cfUnAltre() {
  // With more than one ready quiz, "another" picks a different one (no API cost); otherwise generating a new one needs
  // an explicit click, and the quiz on screen stays until then.
  if (CF.busy) return;
  if ((CF.disp[CF.dificultat] || 0) > 1) return cfCarregar();
  if (!CF.q) return cfOferirGenerar();
  const altres = DIFICULTATS.filter((d) => CF.disp[d.id] && d.id !== CF.dificultat).map((d) => d.label);
  $("#cf-avis").replaceChildren(
    el("p", { text: "No n'hi ha cap altre amb aquesta dificultat." }),
    ...(altres.length ? [el("p", { text: `Dificultats disponibles: ${altres.join(", ")}.` })] : []),
    ...(CF.resultat && CF.disp[CF.dificultat] ? [boto("Torna a fer aquest", () => { if (!CF.busy) cfCarregar(); })] : []),
    ...(POT_GENERAR ? [cfBotoGenera()] : []));
}

function cfBotoGenera() {
  const gen = el("button", { type: "button", class: "btn primary", text: "Genera'n un de nou" });
  gen.addEventListener("click", () => { if (!CF.busy) cfCarregar({ nova: true }); });
  return el("div", { class: "empty-action" }, gen, el("span", { class: "muted small", text: "Sol trigar entre un i dos minuts." }));
}

function cfReset() {
  Object.assign(CF, { sessionId: null, q: null, respostes: {}, pistes: {}, resultat: null, espera: "" });
  $("#cf-nova").classList.remove("hidden");
  $("#cf-result").classList.add("hidden");
  $("#cf-avis").replaceChildren();
  estudi?.acaba(false);
  estudi?.treuGrafic();
  cfBar();
}

function cfGrafic(a, i) {
  // The function of this statement, if it defines one that can be drawn: most are about an abstract f and have no button.
  const visual = graficDe({ enunciat: a.enunciat, tema: CF.tema, id: "" });
  return visual && estudi.botoGrafic("Visualitza", { visual, clau: a.id, label: `Gràfic, afirmació ${i + 1}`, nom: `Visualitza l'afirmació ${i + 1}` });
}

function cfOferirGenerar() {
  // Generating a quiz is a paid call of a minute or two: it only starts on an explicit click.
  CF.req++;  // a load still in flight for another difficulty must not replace this
  cfBusy(false);
  cfReset();
  const ready = DIFICULTATS.filter((d) => CF.disp[d.id]).map((d) => d.label);
  $("#cf-list").replaceChildren(el("li", { class: "empty" },
    el("p", { text: "Encara no hi ha cap qüestionari amb aquesta dificultat." }),
    ready.length ? el("p", { text: `Dificultats disponibles: ${ready.join(", ")}.` }) : null,
    POT_GENERAR ? cfBotoGenera() : null,
    ready.length || POT_GENERAR ? null : el("a", { class: "btn", href: "#/afirmacions", text: "Tria un altre tema o resultat" })));
}

const cfFeina = () => `afirmacions:${CF.font}`;

async function cfCarregar({ nova = false, repren = false } = {}) {
  // `repren`: the quiz this tab has open for the source, or else a ready one. `nova`: a newly generated one. With none
  // ready, the student chooses whether to generate one.
  const oberta = repren && !!llegeixFeina(cfFeina()).sessions[CF.dificultat];
  if (!nova && !oberta && !CF.disp[CF.dificultat]) return cfOferirGenerar();
  const req = ++CF.req;
  const hash = location.hash;
  const anterior = CF.q?.id || null;
  cfReset();
  const list = $("#cf-list");
  const [espera, atura] = nova ? generant("Generant un qüestionari nou… Sol trigar entre un i dos minuts.",
    "S'escriuen les afirmacions i, a part, es resolen sense saber la resposta: només queden les que es confirmen.") : [carregant(), () => {}];
  list.replaceChildren(el("li", {}, espera));
  cfBusy(true);
  try {
    const deixat = oberta ? await obreFeina(cfFeina(), CF.dificultat, "/api/afirmacions/sessions") : null;
    if (cfStale(req, hash)) return;
    const data = deixat || await api("/api/afirmacions/sessions", {
      method: "POST",
      body: JSON.stringify({ font: CF.font, dificultat: CF.dificultat, nova, excepte: anterior }),
    });
    if (cfStale(req, hash)) return;
    desaFeina(cfFeina(), CF.dificultat, data.session_id);
    CF.sessionId = data.session_id;
    CF.q = data.questionari;
    if (data.generat_ara) CF.disp[CF.dificultat] = (CF.disp[CF.dificultat] || 0) + 1;
    CF.pistes = deixat?.pistes || {};
    CF.resultat = deixat?.resultat || null;
    CF.represa = !!deixat && !CF.resultat;
    CF.respostes = cfLoadDraft();
    if (CF.resultat) {
      // The draft of what is graded is no longer needed; a different one is of the same quiz begun again in another tab.
      const igual = (r) => ["veredicte", "justificacio"].every((k) => (CF.respostes[r.id]?.[k] || "") === r[k]);
      if (deixat.respostes.every(igual)) cfOblidaDraft();
      CF.respostes = Object.fromEntries(deixat.respostes.map((r) => [r.id, r]));
    }
    cfRender();
    if (CF.resultat) cfResultat();
  } catch (err) {
    if (cfStale(req, hash)) return;
    // 403/409: the server refuses to generate (not allowed, or one already being generated): its message, as is.
    const refusal = err.status === 403 || err.status === 409;
    const torna = el("button", { type: "button", class: "btn", text: "Torna-ho a provar" });
    torna.addEventListener("click", () => { if (!CF.busy) cfCarregar({ nova, repren }); });
    // A quiz that does not open again must not close the page in this tab.
    const deNou = oberta && CF.disp[CF.dificultat] ? boto("Comença'n un altre", () => { if (!CF.busy) cfCarregar(); }) : null;
    list.replaceChildren(el("li", { class: "empty", role: "alert" },
      el("p", { text: refusal ? err.message : `No s'ha pogut ${nova ? "generar" : "obrir"} el qüestionari.` }),
      refusal ? null : el("p", { class: "muted", text: err.message }),
      refusal ? null : torna, deNou));
  } finally {
    atura();
    if (req === CF.req) cfBusy(false);
  }
}

function cfResposta(id) {
  CF.respostes[id] ??= { veredicte: "", justificacio: "" };
  return CF.respostes[id];
}

function cfRender() {
  estudi?.acaba(!!CF.resultat);
  $("#cf-list").replaceChildren(...CF.q.afirmacions.map((a, i) => (CF.resultat ? cfCorregida(a, i) : cfPregunta(a, i))));
  estudi?.pintaBotons();
  cfBar();
}

function cfPregunta(a, i) {
  // Built once: choosing a verdict or typing changes this item in place, so the focus stays where it is.
  const r = cfResposta(a.id);
  const ta = el("textarea", { class: "field", rows: "3", maxlength: String(CF_MAX), "aria-label": `Justificació de l'afirmació ${i + 1}` });
  const preview = el("div", { class: "quiz-preview muted" });
  const resposta = el("div", { class: "quiz-answer" }, ta, preview);
  const mostra = () => {
    ta.placeholder = CF_PLACEHOLDER[r.veredicte];
    resposta.classList.toggle("hidden", !r.veredicte && !r.justificacio.trim());
  };
  const verdict = segments({ label: `Veredicte de l'afirmació ${i + 1}`, cls: "quiz-verdict", actual: r.veredicte, auto: true, buida: true,
    ocupat: () => CF.busy,
    options: [{ id: "cert", label: "Cert" }, { id: "fals", label: "Fals" }],
    onPick: (v) => { r.veredicte = v; cfSaveDraft(); mostra(); cfBar(); } });
  ta.value = r.justificacio;
  let t = null;
  const renderPreview = () => {
    preview.textContent = ta.value.includes("$") ? ta.value : "";
    math(preview);
  };
  ta.addEventListener("input", () => {
    r.justificacio = ta.value;
    cfSaveDraft();
    cfBar();
    clearTimeout(t);
    t = setTimeout(renderPreview, 350);
  });
  renderPreview();
  mostra();

  const eines = el("div", { class: "quiz-tools" }), grafic = cfGrafic(a, i);
  const posaPista = (text) => {
    const p = math(el("p", { class: "hint-text", tabindex: "-1", text }));
    eines.replaceChildren(p);
    return p;
  };
  if (CF.pistes[a.id]) posaPista(CF.pistes[a.id]);
  else {
    const hint = el("button", { type: "button", class: "btn small quiz-hint", text: "Pista (−15 %)" });
    const error = el("span", { class: "error-text", role: "alert" });
    hint.disabled = CF.busy;
    hint.addEventListener("click", async () => {
      if (CF.busy) return;
      const sid = CF.sessionId;
      hint.disabled = true;
      error.textContent = "";
      try {
        const p = await api(`/api/afirmacions/sessions/${sid}/pista/${a.id}`, { method: "POST" });
        if (CF.sessionId !== sid || CF.resultat) return;  // another quiz, or already corrected: the hint is late
        CF.pistes[a.id] = p.pista;
        const tenia = document.activeElement === hint;
        const nou = posaPista(p.pista);
        if (tenia) nou.focus({ preventScroll: true });
      } catch (err) {
        if (CF.sessionId !== sid) return;
        hint.disabled = CF.busy;
        error.textContent = err.message;
      }
    });
    eines.append(hint, error);
  }
  return el("li", { class: "quiz-item", id: `cf-${a.id}` },
    el("span", { class: "quiz-num", "aria-hidden": "true", text: String(i + 1) }),
    el("div", { class: "quiz-body" },
      math(el("div", { class: "course quiz-statement" }, el("span", { class: "sr", text: `Afirmació ${i + 1}. ` }), a.enunciat)),
      el("div", { class: "quiz-row" }, verdict, el("span", { class: "quiz-concept", text: a.concepte })),
      resposta, el("div", { class: "quiz-tools" }, eines, grafic)));
}

function cfCorregida(a, i) {
  const r = cfResposta(a.id);
  const res = CF.resultat.afirmacions.find((x) => x.id === a.id);
  if (!res) return cfPregunta(a, i);
  const certa = res.veredicte === "cert" ? "certa" : "falsa";
  const [cls, label] = CF_JUST[res.justificacio] || CF_JUST.absent;
  const body = el("div", { class: "quiz-body" },
    math(el("div", { class: "course quiz-statement" }, el("span", { class: "sr", text: `Afirmació ${i + 1}. ` }), a.enunciat)),
    el("p", { class: "quiz-verdicts" },
      res.resposta ? verdicte(res.encert ? "ok" : "bad", `${res.encert ? "Correcte" : "Incorrecte"}: és ${certa}`)
        : verdicte("neutral", `Sense resposta: és ${certa}`),
      res.resposta ? verdicte(cls, label) : null,
      res.pista_usada ? el("span", { class: "muted", text: "Amb pista" }) : null,
      el("span", { class: "quiz-points", text: nota100(Math.round(res.punts * 100)) }),
      el("span", { class: "quiz-concept", text: a.concepte })));
  if (r.justificacio.trim()) {
    body.append(el("div", { class: "note-block" }, el("span", { class: "note-label", text: "La teva justificació" }),
      math(el("p", { class: "note-student", text: r.justificacio }))));
  }
  if (res.feedback) body.append(math(el("p", { text: res.feedback })));
  if (res.nota_cas) body.append(el("p", { class: "warn-text", text: res.nota_cas }));
  if (res.comprovacions_alumne?.length) body.append(cfChecks("Els teus càlculs", res.comprovacions_alumne));

  const s = res.solucio;
  const sol = el("details", { class: "quiz-solution" }, el("summary", { text: "Resolució" }));
  if (s.contraexemple) {
    sol.append(el("div", { class: "note-block" }, el("span", { class: "note-label", text: "Contraexemple" }), math(el("p", { text: s.contraexemple }))));
  }
  sol.append(math(el("p", { class: "course", text: s.resolucio })));
  sol.append(el("div", { class: "note-block" }, el("span", { class: "note-label", text: "Idees clau" }),
    el("ul", { class: "prose-list" }, ...s.idees_clau.map((t) => math(el("li", { text: t }))))));
  if (s.comprovacions?.length) sol.append(cfChecks("Càlculs del contraexemple", s.comprovacions));
  const items = (s.teoria || []).map((id) => CF.resultat.teoria?.[id]).filter(Boolean);
  if (items.length) sol.append(theoryButton(`Teoria (${items.length})`, "Teoria", items));
  if (!res.encert) sol.open = true;
  const grafic = cfGrafic(a, i);
  if (grafic) body.append(el("div", { class: "quiz-tools" }, grafic));
  body.append(sol);
  linkCitations(body, CF.tema);
  return el("li", { class: "quiz-item", id: `cf-${a.id}` },
    el("span", { class: "quiz-num", "aria-hidden": "true" }, String(i + 1), icona(res.encert ? "ok" : res.resposta ? "bad" : "neutral")),
    body);
}

function cfChecks(title, checks) {
  const estat = { ok: ["ok", "Correcte"], falla: ["bad", "Incorrecte"], indeterminat: ["neutral", "No comprovat"] };
  return el("div", { class: "note-block quiz-checks" }, el("span", { class: "note-label", text: title }),
    el("ul", {}, ...checks.map((c) => {
      const [cls, diu] = estat[c.estat] || estat.indeterminat;
      return el("li", { class: "check" }, icona(cls), el("span", { class: "sr", text: `${diu}: ` }),
        el("span", {}, math(el("span", { text: c.descripcio || c.tipus })), " ",
          c.descripcio && c.estat === "ok" ? null : el("code", { text: c.tipus === "igualtat" ? `${c.expressio} = ${c.valor}`
            : c.tipus === "no_limit" ? `lim ${c.variable}→${c.punt} ${c.expressio} no existeix`
            : `lim ${c.variable}→${c.punt} ${c.expressio} = ${c.valor}` }),
          c.estat === "falla" && c.calculat ? el("span", { class: "muted", text: ` (calculat: ${c.calculat})` }) : null));
    })));
}

/* ---------- the bar ---------- */

function cfBarra(estat, accions) {
  const status = $("#cf-status");
  const nou = el("div", {}, ...estat.filter(Boolean));
  if (status.innerHTML !== nou.innerHTML) status.replaceChildren(...nou.childNodes);  // a live region: only real changes
  const box = $("#cf-actions");
  const tenia = box.contains(document.activeElement);
  box.replaceChildren(...accions);
  if (tenia) box.querySelector("button")?.focus({ preventScroll: true });
}

function cfBar() {
  const bar = $("#cf-bar");
  if (!bar) return;
  bar.classList.toggle("hidden", !CF.q);
  if (!CF.q) return cfBarra([], []);
  if (CF.espera) return cfBarra([el("span", { class: "loading-line", text: CF.espera })], []);
  if (CF.resultat) {
    const again = el("button", { type: "button", class: "btn primary", text: "Un altre qüestionari" });
    again.addEventListener("click", cfUnAltre);
    return cfBarra([el("strong", { text: nota100(CF.resultat.nota) }),
      el("span", { text: `${CF.resultat.encerts} de ${CF.resultat.total} encertades` })], [again]);
  }
  const n = CF.q.afirmacions.length;
  const fets = CF.q.afirmacions.filter((a) => cfResposta(a.id).veredicte).length;
  const sense = CF.q.afirmacions.filter((a) => cfResposta(a.id).veredicte && !cfResposta(a.id).justificacio.trim()).length;
  const submit = el("button", { type: "button", class: "btn primary", text: "Envia les respostes" });
  submit.disabled = fets === 0;
  submit.addEventListener("click", cfEnviar);
  cfBarra([el("span", { text: `${fets} de ${n} contestades` }),
    sense ? el("span", { class: "warn-text", text: `${sense} sense justificar` }) : null], [submit]);
}

async function cfEnviar() {
  if (CF.busy || !CF.sessionId) return;
  const req = CF.req;
  const hash = location.hash;
  CF.espera = "Corregint…";
  cfBusy(true);
  cfBar();
  try {
    const resultat = await api(`/api/afirmacions/sessions/${CF.sessionId}/correccio`, {
      method: "POST",
      body: JSON.stringify({ respostes: CF.q.afirmacions.map((a) => ({ id: a.id, ...cfResposta(a.id) })) }),
    });
    if (cfStale(req, hash)) return;
    cfOblidaDraft();
    // Sending again after a reload during a correction gets the grading of what was sent before it, which may not be what
    // is on screen: the page shows what the server graded.
    if (CF.represa) return await cfCarregar({ repren: true });
    CF.espera = "";
    CF.resultat = resultat;
    cfRender();
    cfResultat();
  } catch (err) {
    if (cfStale(req, hash)) return;
    CF.espera = "";
    cfBar();
    $("#cf-status").append(el("span", { class: "error-text", text: err.message }));
  } finally {
    if (req === CF.req) cfBusy(false);
  }
}

function cfResultat() {
  // At the top of the sheet: the nota, what was right and the notice. «Un altre qüestionari» is now in the bar.
  const r = CF.resultat;
  const box = $("#cf-result");
  $("#cf-nova").classList.add("hidden");
  box.replaceChildren(
    el("p", { class: "score", text: nota100(r.nota) }),
    el("div", { class: "result-body-text" },
      el("p", { class: "result-found", text: `${r.encerts} de ${r.total} encertades` }),
      r.resum ? math(el("p", { text: r.resum })) : null),
    el("p", { class: "muted small", text: CORRECCIO_AUTOMATICA }));
  box.classList.remove("hidden");
  $("#cf-scroll").scrollTo({ top: 0, behavior: suau() });
  box.focus({ preventScroll: true });
}
