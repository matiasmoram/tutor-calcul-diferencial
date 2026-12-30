"use strict";

/* "Cert o fals": a quiz of statements about one tema (or centred on one result of the notes).
   The student decides true / false and justifies: a proof, or a counterexample. Statements are generated
   and verified server-side (blind solver + audit + sympy checks); grading is LLM + sympy + code.
   One statement at a time on the sheet: the row of numbers says which ones are answered and leads to any of them, the
   justification opens once a verdict is chosen, and the bar goes on to the next. A corrected quiz opens on its summary.
   Shares el(), math(), api(), crumbs(), show(), theoryButton() and the
   difficulty helpers with app.js, linkCitations() with cites.js, repassa() and iAra() with connexions.js, and segments(), verdicte(), icona(), generant() with
   errades.js. */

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

const RESUM = -1;

const CF = {
  fonts: null, font: null, item: null, dificultat: "normal", disp: {}, sessionId: null, q: null,
  respostes: {}, pistes: {}, resultat: null,
  i: 0,  // the statement on the sheet; RESUM is the summary of a corrected quiz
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
      // A row for the topic and, under it, one for each result with a quiz. Who may generate has all the results, folded.
      const files = t.items.filter((it) => POT_GENERAR || dificultatsPreparades(it.disponibles)).map((it) => cfFont(it,
        el("span", { class: "quiz-source-label", text: etiquetaCurta(it.etiqueta) }), it.nom ? math(el("span", { text: it.nom })) : null));
      return el("section", { class: "quiz-topic" },
        el("h2", {}, cfFont(t, el("span", { class: "hang", "aria-hidden": "true", text: String(t.tema) }), el("span", {}, el("span", { class: "sr", text: `Tema ${t.tema}. ` }), math(el("span", { text: t.titol }))))),
        !files.length ? null : POT_GENERAR ? el("details", { class: "by-result" }, el("summary", { text: "Per resultat" }), ...files)
          : el("div", {}, ...files));
    }));
}

function cfFont(font, ...nom) {
  // A source of quizzes, with the difficulties that are ready. With nothing ready, nor allowed to generate, it is text.
  const llest = dificultatsPreparades(font.disponibles);
  const cos = [el("span", { class: "quiz-source-name" }, ...nom), el("span", { class: "quiz-source-ready", text: llest || "Encara no n'hi ha cap" })];
  return llest || POT_GENERAR ? el("a", { class: "quiz-source", href: `#/afirmacions/${font.id}` }, ...cos)
    : el("span", { class: "quiz-source" }, ...cos);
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
  const [data] = await Promise.all([getCfFonts(), ensureCites()]);
  if (req !== routeReq) return;
  const tema = data.temes.find((t) => t.id === fontId);
  const item = tema ? null : data.temes.flatMap((t) => t.items).find((it) => it.id === fontId);
  if (!tema && !item) throw new Error("Aquest tema o resultat no existeix.");
  const temaN = tema ? tema.tema : item.tema;
  crumbs([["Inici", "#/"], ["Cert o fals", "#/afirmacions"], [tema ? `Tema ${temaN}` : item.etiqueta, null]]);
  Object.assign(CF, { font: fontId, item, tema: temaN, disp: (tema || item).disponibles || {} });
  CF.dificultat = triaDificultat(CF.disp, llegeixFeina(cfFeina()).dificultat || CF.dificultat);
  cfShell(tema);
  await cfCarregar({ repren: true });
}

function cfShell(tema) {
  const dificultats = segments({ label: "Dificultat", actual: CF.dificultat, ocupat: () => CF.busy,
    options: opcionsDificultat(CF.disp, () => ""),
    onPick: (id) => { CF.dificultat = id; cfCarregar({ repren: true }); } });
  const nova = el("button", { type: "button", class: "btn small", id: "cf-nova", text: "Un altre qüestionari" });
  nova.addEventListener("click", cfUnAltre);
  const genera = POT_GENERAR ? el("button", { type: "button", class: "btn small", id: "cf-genera", text: "Genera'n un de nou" }) : null;
  genera?.addEventListener("click", () => { if (!CF.busy) cfCarregar({ nova: true }); });
  const titol = tema
    ? el("h1", { class: "title" }, math(el("span", { text: `Tema ${CF.tema}. ${tema.titol}` })))
    : el("h1", { class: "title" }, el("span", { class: "doc-label", text: etiquetaCurta(CF.item.etiqueta) }),
        CF.item.nom ? math(el("span", { text: `. ${CF.item.nom}` })) : null);
  cfPagina(true);
  const root = $("#view-afirmacions");
  const full = el("div", { class: "page" });
  root.replaceChildren(el("div", { class: "quiz-scroll", id: "cf-scroll" }, full));
  estudi = muntaEstudi({ host: root, tema: CF.tema, teoria: CF.item ? [CF.item] : [] });
  full.append(
    el("header", { class: "page-head" }, titol, el("div", { class: "tools", id: "cf-controls" }, dificultats, genera, nova)),
    el("div", { class: "doc-notice", id: "cf-avis", role: "status", tabindex: "-1" }),
    el("div", { class: "parts-nav hidden", id: "cf-nums" }),
    el("section", { class: "quiz", id: "cf-full", tabindex: "-1" }),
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
  document.querySelectorAll("#cf-full .quiz-hint").forEach((b) => { b.disabled = on; });
  document.querySelectorAll("#cf-full textarea").forEach((t) => { t.readOnly = on; });
}

function cfStale(req, hash) {
  // A response that is not for the latest load, or arrives after the student left this page, is dropped.
  return req !== CF.req || location.hash !== hash;
}

function cfAvis(...nodes) {
  // A notice about the whole quiz goes above it: the sheet goes up to show it.
  $("#cf-avis").replaceChildren(...nodes.filter(Boolean));
  $("#cf-scroll").scrollTo({ top: 0, behavior: suau() });
  $("#cf-avis").focus({ preventScroll: true });
}

function cfUnAltre() {
  // With more than one ready quiz, "another" picks a different one (no API cost); otherwise generating a new one needs
  // an explicit click, and the quiz on screen stays until then.
  if (CF.busy) return;
  if ((CF.disp[CF.dificultat] || 0) > 1) return cfCarregar();
  if (!CF.q) return cfOferirGenerar();
  const altres = DIFICULTATS.filter((d) => CF.disp[d.id] && d.id !== CF.dificultat).map((d) => d.label);
  cfAvis(
    el("p", { text: "No n'hi ha cap altre amb aquesta dificultat." }),
    ...(altres.length ? [el("p", { text: `Dificultats disponibles: ${altres.join(", ")}.` })] : []),
    ...(CF.resultat && CF.disp[CF.dificultat] ? [boto("Torna a fer aquest", async () => {
      if (CF.busy) return;
      await cfCarregar();
      $("#cf-full")?.focus({ preventScroll: true });
    }, "btn small")] : []));
}

function cfBotoGenera() {
  const gen = el("button", { type: "button", class: "btn primary", text: "Genera'n un de nou" });
  gen.addEventListener("click", () => { if (!CF.busy) cfCarregar({ nova: true }); });
  return el("div", { class: "empty-action" }, gen, el("span", { class: "muted small", text: "Sol trigar entre un i dos minuts." }));
}

function cfReset() {
  Object.assign(CF, { sessionId: null, q: null, respostes: {}, pistes: {}, resultat: null, i: 0, espera: "" });
  $("#cf-nova").classList.remove("hidden");
  $("#cf-nums").classList.add("hidden");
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

function cfGraficContraexemple(a, i, enunciat) {
  // Only a function given apart at a point, the ones where the drawing shows what fails: the other ones are read worse.
  const visual = graficDe({ enunciat, tema: CF.tema, id: "" });
  return visual?.f && visual.fa != null
    ? estudi.botoGrafic("Visualitza'l", { visual, clau: `${a.id}-contraexemple`, label: "Contraexemple", nom: `Visualitza el contraexemple de l'afirmació ${i + 1}` }) : null;
}

function cfOferirGenerar() {
  // Generating a quiz is a paid call of a minute or two: it only starts on an explicit click.
  CF.req++;  // a load still in flight for another difficulty must not replace this
  cfBusy(false);
  cfReset();
  const ready = DIFICULTATS.filter((d) => CF.disp[d.id]).map((d) => d.label);
  $("#cf-full").replaceChildren(el("div", { class: "empty" },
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
  const full = $("#cf-full");
  const [espera, atura] = nova ? generant("Generant un qüestionari nou… Sol trigar entre un i dos minuts.",
    "S'escriuen les afirmacions i, a part, es resolen sense saber la resposta: només queden les que es confirmen.") : [carregant(), () => {}];
  full.replaceChildren(espera);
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
    // Where the student was: the first one without a verdict.
    CF.i = CF.resultat ? RESUM : Math.max(0, CF.q.afirmacions.findIndex((a) => !cfResposta(a.id).veredicte));
    cfRender();
  } catch (err) {
    if (cfStale(req, hash)) return;
    const torna = el("button", { type: "button", class: "btn", text: "Torna-ho a provar" });
    torna.addEventListener("click", () => { if (!CF.busy) cfCarregar({ nova, repren }); });
    // A quiz that does not open again must not close the page in this tab.
    const deNou = oberta && CF.disp[CF.dificultat] ? boto("Comença'n un altre", () => { if (!CF.busy) cfCarregar(); }) : null;
    const preparats = nova && CF.disp[CF.dificultat] ? boto("Torna als que ja hi ha", () => { if (!CF.busy) cfCarregar({ repren: true }); }) : null;
    full.replaceChildren(el("div", { class: "empty", role: "alert" },
      el("p", { text: err.refusal ? err.message : `No s'ha pogut ${nova ? "generar" : "obrir"} el qüestionari.` }),
      err.refusal ? null : el("p", { class: "muted", text: err.message }),
      err.refusal ? null : torna, deNou, preparats));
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
  // The statement in hand, or the summary: the rest of the page follows.
  const a = CF.q.afirmacions[CF.i];
  $("#cf-nova").classList.toggle("hidden", !!CF.resultat);  // it is in the bar
  estudi?.acaba(!!CF.resultat);
  $("#cf-full").replaceChildren(!a ? cfResum() : CF.resultat ? cfCorregida(a, CF.i) : cfPregunta(a, CF.i));
  estudi?.pintaBotons();
  cfNums();
  cfBar();
}

function cfVes(i) {
  // To another statement: the plot of the one before closes, the notes stay.
  if (i === CF.i) return;
  CF.i = i;
  $("#cf-avis").replaceChildren();
  estudi?.treuGrafic();
  cfRender();
  $("#cf-scroll").scrollTo({ top: 0 });
  $("#cf-full").focus({ preventScroll: true });
}

function cfNums() {
  // The row of numbers. Answered: bold and filled; corrected: with its mark. The text for screen readers says it in words.
  const numero = (i, text, diu, cls, marca) => {
    const b = el("button", { type: "button", class: cls, ...(i === CF.i ? { "aria-current": "true" } : {}), "aria-label": `${text}${diu}` },
      el("span", {}, i === CF.i ? anella() : null, text), marca);
    b.addEventListener("click", () => cfVes(i));
    return b;
  };
  const tenia = $("#cf-nums").contains(document.activeElement) && document.activeElement !== document.body;
  const nums = el("nav", { class: "nums", "aria-label": "Afirmacions" },
    CF.resultat ? numero(RESUM, "Resum", "", "", null) : null,
    ...CF.q.afirmacions.map((a, i) => {
      const res = CF.resultat?.afirmacions.find((x) => x.id === a.id);
      if (res) return numero(i, String(i + 1), `: ${cfComHaAnat(res).toLowerCase()}`, "", icona(cfMarca(res)));
      const r = cfResposta(a.id);
      return numero(i, String(i + 1), !r.veredicte ? ": sense contestar" : r.justificacio.trim() ? ": contestada" : ": sense justificar",
        r.veredicte ? (r.justificacio.trim() ? "answered" : "answered bare") : "", null);
    }));
  $("#cf-nums").replaceChildren(nums);
  $("#cf-nums").classList.remove("hidden");
  const actual = nums.querySelector("[aria-current]");
  nums.scrollLeft = actual.offsetLeft - (nums.clientWidth - actual.offsetWidth) / 2;  // on a phone the row scrolls
  if (tenia) actual.focus({ preventScroll: true });
}

function cfComHaAnat(res) {
  if (!res.resposta) return "Sense resposta";
  return res.encert ? (CF_JUST[res.justificacio] || CF_JUST.absent)[1] : `Incorrecte: és ${res.veredicte === "cert" ? "certa" : "falsa"}`;
}

const cfMarca = (res) => (!res.resposta ? "neutral" : !res.encert ? "bad" : res.justificacio === "correcta" ? "ok" : "warn");

function cfPregunta(a, i) {
  // Built once: choosing a verdict or typing changes this item in place, so the focus stays where it is.
  const r = cfResposta(a.id);
  const ta = el("textarea", { class: "field", id: "cf-justificacio", rows: "4", maxlength: String(CF_MAX) });
  ta.readOnly = CF.busy;
  const preview = el("div", { class: "quiz-preview muted" });
  // Not through math(): «$…$» is the syntax, not a formula.
  const resposta = el("div", { class: "quiz-answer" },
    el("p", { class: "quiz-answer-head" }, el("label", { for: "cf-justificacio", text: "Per què?" }),
      el("span", { text: "Val el 70 % de la nota. Fórmules entre $…$." })), ta, preview);
  const mostra = () => {
    ta.placeholder = CF_PLACEHOLDER[r.veredicte];
    resposta.classList.toggle("hidden", !r.veredicte && !r.justificacio.trim());
  };
  const verdict = segments({ label: `Veredicte de l'afirmació ${i + 1}`, cls: "quiz-verdict", actual: r.veredicte, auto: true, buida: true,
    ocupat: () => CF.busy,
    options: [{ id: "cert", label: "Cert" }, { id: "fals", label: "Fals" }],
    onPick: (v) => { r.veredicte = v; $("#cf-avis").replaceChildren(); cfSaveDraft(); mostra(); cfNums(); cfBar(); } });
  ta.value = r.justificacio;
  let t = null;
  const renderPreview = () => {
    preview.textContent = ta.value.includes("$") ? ta.value : "";
    math(preview);
  };
  ta.addEventListener("input", () => {
    const abans = !!r.justificacio.trim();
    r.justificacio = ta.value;
    $("#cf-avis").replaceChildren();
    cfSaveDraft();
    if (abans !== !!r.justificacio.trim()) cfNums();
    cfBar();
    clearTimeout(t);
    t = setTimeout(renderPreview, 350);
  });
  renderPreview();
  mostra();

  const eines = el("div", { class: "quiz-tools", id: "cf-pista" }), grafic = cfGrafic(a, i);
  const posaPista = (caixa) => {
    const p = cfCites(math(el("p", { class: "hint-text", tabindex: "-1", text: CF.pistes[a.id] })));
    caixa.replaceChildren(p);
    return p;
  };
  if (CF.pistes[a.id]) posaPista(eines);
  else {
    const hint = el("button", { type: "button", class: "btn small quiet quiz-hint", text: "Pista (−15 %)" });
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
        if (CF.q.afirmacions[CF.i]?.id !== a.id) return;  // the student went on to another one
        const tenia = document.activeElement === hint;
        const nou = posaPista($("#cf-pista"));  // not `eines`: they may have gone and come back
        if (tenia) nou.focus({ preventScroll: true });
      } catch (err) {
        if (CF.sessionId !== sid) return;
        hint.disabled = CF.busy;
        error.textContent = err.message;
      }
    });
    eines.append(hint, error);
  }
  return el("div", { class: "quiz-body" }, cfEnunciat(a, i), verdict, resposta, el("div", { class: "quiz-tools" }, grafic, eines));
}

const cfCites = (node) => linkCitations(node, CF.tema);

function cfEnunciat(a, i) {
  return el("div", { class: "quiz-head" },
    el("p", { class: "quiz-concept" }, `Afirmació ${i + 1} de ${CF.q.afirmacions.length}`, el("span", { text: a.concepte }),
      botoAvis({ mode: "afirmacions", sessio: CF.sessionId, on: `afirmació ${a.id}`, mostrat: a.enunciat })),
    cfCites(math(el("div", { class: "course quiz-statement", text: a.enunciat }))));
}

function cfCorregida(a, i) {
  const r = cfResposta(a.id);
  const res = CF.resultat.afirmacions.find((x) => x.id === a.id);
  if (!res) return cfPregunta(a, i);
  const certa = res.veredicte === "cert" ? "certa" : "falsa";
  const [cls, label] = CF_JUST[res.justificacio] || CF_JUST.absent;
  const body = el("div", { class: "quiz-body" }, cfEnunciat(a, i),
    el("p", { class: "quiz-verdicts" },
      res.resposta ? verdicte(res.encert ? "ok" : "bad", `${res.encert ? "Correcte" : "Incorrecte"}: és ${certa}`)
        : verdicte("neutral", `Sense resposta: és ${certa}`),
      res.resposta ? verdicte(cls, label) : null,
      res.pista_usada ? el("span", { class: "muted", text: "Amb pista" }) : null,
      el("span", { class: "quiz-points", text: nota100(Math.round(res.punts * 100)) })));
  if (r.justificacio.trim()) {
    body.append(el("div", { class: "note-block" }, el("span", { class: "note-label", text: "La teva justificació" }),
      math(el("p", { class: "note-student", text: r.justificacio }))));
  }
  if (res.feedback) {
    body.append(el("div", { class: "hint-row" }, math(el("p", { text: res.feedback })),
      botoAvis({ mode: "afirmacions", sessio: CF.sessionId, on: `correcció ${a.id}`,
        mostrat: `${a.enunciat}\n\nJustificació: ${r.justificacio}\n\nValoració: ${res.justificacio}. ${res.feedback}` })));
  }
  if (res.nota_cas) body.append(el("p", { class: "warn-text", text: res.nota_cas }));
  if (res.comprovacions_alumne?.length) body.append(cfChecks("Els teus càlculs", res.comprovacions_alumne));

  const trenca = CF.resultat.contradiu[a.id];
  if (trenca) body.append(repassa(trenca.id, COM_CONTRADIU[trenca.com]) || "");

  const s = res.solucio;
  const sol = el("details", { class: "quiz-solution" }, el("summary", { text: "Resolució" }));
  if (s.contraexemple) {
    sol.append(el("div", { class: "note-block" }, el("span", { class: "note-label", text: "Contraexemple" }), math(el("p", { text: s.contraexemple })),
      cfGraficContraexemple(a, i, s.contraexemple)));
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
  return cfCites(body);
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
  if (tenia) (box.querySelector("button.primary") || box.querySelector("button"))?.focus({ preventScroll: true });
}

function cfPas(text, i, cls = "btn") {
  const b = boto(text, () => cfVes(i), cls);
  b.disabled = i < (CF.resultat ? RESUM : 0) || i >= CF.q.afirmacions.length;
  return b;
}

function cfBotoCurt(curt, resta, fes, cls) {
  // A phone shows only the first words, so that the bar takes one row.
  const b = boto("", fes, cls);
  b.append(el("span", {}, curt, el("span", { class: "wide-only", text: ` ${resta}` })));
  return b;
}

function cfBar() {
  const bar = $("#cf-bar");
  if (!bar) return;
  bar.classList.toggle("hidden", !CF.q);
  if (!CF.q) return cfBarra([], []);
  if (CF.espera) return cfBarra([el("span", { class: "loading-line", text: CF.espera })], []);
  const n = CF.q.afirmacions.length, ultima = CF.i === n - 1;
  if (CF.resultat) {
    const again = cfBotoCurt("Un altre", "qüestionari", cfUnAltre, ultima ? "btn primary" : "btn");
    return cfBarra(CF.i === RESUM ? [] : [el("strong", { text: nota100(CF.resultat.nota) }),
      el("span", { text: `${CF.resultat.encerts} de ${CF.resultat.total} encertades` })],
    CF.i === RESUM ? [again, cfPas("Repassa-les", 0, "btn primary")]
      : [cfPas("Anterior", CF.i - 1), ultima ? null : cfPas("Següent", CF.i + 1, "btn primary"), ultima ? again : null].filter(Boolean));
  }
  const fets = CF.q.afirmacions.filter((a) => cfResposta(a.id).veredicte).length;
  const sense = CF.q.afirmacions.filter((a) => cfResposta(a.id).veredicte && !cfResposta(a.id).justificacio.trim()).length;
  // The next step is the next statement, until all of them are answered or there are no more.
  const envia = fets === n || ultima ? cfBotoCurt("Envia", "les respostes", cfDemanaEnviar, "btn primary") : null;
  if (envia) envia.disabled = fets === 0;
  cfBarra([el("span", { text: `${fets} de ${n} contestades` }),
    sense ? el("span", { class: "warn-text", text: `${sense} sense justificar` }) : null],
  [cfPas("Anterior", CF.i - 1), ultima ? null : cfPas("Següent", CF.i + 1, fets === n ? "btn" : "btn primary"), envia].filter(Boolean));
}

function cfDemanaEnviar() {
  // The statements are not all in sight: sending with something missing is confirmed first, with a way to it.
  if (CF.busy) return;
  const quines = (falta) => CF.q.afirmacions.map((a, i) => (falta(cfResposta(a.id)) ? i : null)).filter((i) => i != null);
  const respostes = quines((r) => !r.veredicte), justificacions = quines((r) => r.veredicte && !r.justificacio.trim());
  const falten = [...respostes, ...justificacions].sort((a, b) => a - b);
  if (!falten.length) return cfEnviar();
  const numeros = (l) => l.map((i) => i + 1).join(", ").replace(/, (\d+)$/, " i $1");
  const primera = falten.find((i) => i !== CF.i);
  cfAvis(
    respostes.length ? el("p", { text: respostes.length === 1 ? `Et falta contestar l'afirmació ${numeros(respostes)}: val 0.`
      : `Et falta contestar les afirmacions ${numeros(respostes)}: valen 0.` }) : null,
    justificacions.length ? el("p", { text: `Et falta justificar ${justificacions.length === 1 ? "la" : "les"} ${numeros(justificacions)}: la justificació val el 70 %.` }) : null,
    el("div", { class: "tools" }, primera == null ? null : boto(`Ves a la ${primera + 1}`, () => cfVes(primera), "btn small"),
      boto("Envia-les igualment", cfEnviar, "btn small")));
}

async function cfEnviar() {
  if (CF.busy || !CF.sessionId) return;
  const req = CF.req;
  const hash = location.hash;
  CF.espera = "Corregint…";
  $("#cf-avis").replaceChildren();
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
    if (CF.represa) await cfCarregar({ repren: true });
    else {
      CF.espera = "";
      CF.resultat = resultat;
      CF.i = RESUM;
      estudi?.treuGrafic();
      cfRender();
    }
    $("#cf-scroll").scrollTo({ top: 0, behavior: suau() });
    $("#cf-full").focus({ preventScroll: true });
  } catch (err) {
    if (cfStale(req, hash)) return;
    CF.espera = "";
    CF.represa = true;  // the server may have graded what it was sent, and the student can change it now
    cfBar();
    $("#cf-status").append(el("span", { class: "error-text", text: err.message }));
    if (document.activeElement === document.body) $("#cf-actions .primary").focus({ preventScroll: true });
  } finally {
    if (req === CF.req) cfBusy(false);
  }
}

function cfResum() {
  // The nota, what was right and a row for each statement: what it was about, how it went and its points.
  const r = CF.resultat;
  return el("div", { class: "quiz-summary" },
    el("div", { class: "result-block" },
      el("p", { class: "score", text: nota100(r.nota) }),
      el("div", { class: "result-body-text" },
        el("p", { class: "result-found", text: `${r.encerts} de ${r.total} encertades` }),
        r.resum ? cfCites(math(el("p", { text: r.resum }))) : null),
      el("p", { class: "muted small", text: CORRECCIO_AUTOMATICA })),
    el("ol", { class: "quiz-rows" }, ...CF.q.afirmacions.map((a, i) => {
      const res = r.afirmacions.find((x) => x.id === a.id);
      if (!res) return null;
      const b = el("button", { type: "button", class: "quiz-summary-row" }, el("span", { class: "quiz-summary-num", text: String(i + 1) }),
        el("span", { class: "quiz-summary-name", text: a.concepte }), verdicte(cfMarca(res), cfComHaAnat(res)),
        el("span", { class: "quiz-points", text: nota100(Math.round(res.punts * 100)) }));
      b.addEventListener("click", () => cfVes(i));
      return el("li", {}, b);
    })),
    iAra(r.seguir, "afirmacions", CF.font));
}
