/* ---------- Avisos: flag what the models produced as wrong, and read the flags (professors) ---------- */

// A small button beside anything a model wrote. `que` says where it is: { mode, sessio, on, mostrat }.
// `mostrat` may be a function, read when the button is pressed (the text may change after it was drawn).
function botoAvis(que) {
  const boto = el("button", { type: "button", class: "avis-boto", title: "Avisa d'un error en aquest contingut",
    "aria-label": "Avisa d'un error en aquest contingut", text: "⚑" });
  boto.addEventListener("click", () => obreAvis(que, boto));
  return boto;
}

function obreAvis(que, boto) {
  const mostrat = String((typeof que.mostrat === "function" ? que.mostrat() : que.mostrat) || "").slice(0, 6000);
  const comentari = el("textarea", { rows: "4", maxlength: "2000", required: "",
    placeholder: "Què hi ha malament i per què? Per exemple: «diu que el límit val 1, però sobre y=x val 0»." });
  const estat = el("p", { class: "muted", role: "status" });
  const envia = el("button", { type: "submit", class: "btn primary", text: "Envia l'avís" });
  const tanca = el("button", { type: "button", class: "btn", text: "Cancel·la" });
  const form = el("form", { method: "dialog", class: "avis-form" },
    el("h2", { text: "Avisa d'un error" }),
    el("p", { class: "muted", text: "Ho revisarà el professorat. S'hi adjunta el que es mostrava i on." }),
    mostrat ? el("details", {}, el("summary", { text: "Què s'enviarà" }), math(el("div", { class: "avis-mostrat", text: mostrat }))) : null,
    el("label", {}, el("span", { text: "Per què creus que està malament?" }), comentari),
    estat,
    el("div", { class: "tools" }, envia, tanca));
  const dialeg = el("dialog", { class: "avis-dialeg" }, form);
  document.body.append(dialeg);
  const surt = () => { dialeg.close(); dialeg.remove(); boto.focus(); };
  tanca.addEventListener("click", surt);
  dialeg.addEventListener("cancel", (e) => { e.preventDefault(); surt(); });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!comentari.value.trim()) { estat.textContent = "Escriu per què creus que està malament."; comentari.focus(); return; }
    envia.disabled = true;
    estat.textContent = "Enviant…";
    try {
      await api("/api/avisos", { method: "POST", body: JSON.stringify({
        mode: que.mode, sessio: que.sessio || null, on: String(que.on || "").slice(0, 120), mostrat,
        comentari: comentari.value, pagina: location.hash.slice(0, 300) }) });
      surt();
      boto.classList.add("enviat");
      boto.title = boto.ariaLabel = "Avís enviat. Gràcies!";
    } catch (err) {
      estat.textContent = err.message;
      envia.disabled = false;
    }
  });
  dialeg.showModal();
  comentari.focus();
}

/* The professors' page: the flags of their activity (every one, for whoever runs the tool). */

const MODES_AVIS = { tutor: "Exercicis (tutor)", errades: "Troba l'error", afirmacions: "Cert o fals",
  contraexemples: "Contraexemples", ordena: "Ordena", altre: "Altres" };

async function viewAvisos() {
  show("professor");
  crumbs([["Inici", "#/"], ["Professorat", "#/professor"], ["Avisos", null]]);
  const root = $("#view-professor");
  if (nomesProfessorat(root)) return;
  const req = routeReq;
  root.replaceChildren(carregant());
  const avisos = await api("/api/professor/avisos");
  if (req !== routeReq) return;
  const oberts = avisos.filter((a) => a.estat === "obert").length;
  root.replaceChildren(
    pestanyesProfessorat("avisos"),
    el("h1", { class: "title", text: "Avisos" }),
    el("p", { class: "muted", text: avisos.length
      ? `${oberts} oberts de ${avisos.length}. Cada avís porta el que es mostrava, on i per què l'alumne o el professor creu que està malament.`
      : "Encara no hi ha cap avís. Al costat de tot el que escriu la IA hi ha un botó ⚑ per enviar-ne un." }),
    el("ol", { class: "avisos" }, ...avisos.map(filaAvis)));
}

function filaAvis(a) {
  const nota = el("textarea", { rows: "2", maxlength: "2000", placeholder: "Què has trobat o fet (opcional)", text: a.nota || "" });
  const canvia = el("button", { type: "button", class: "btn", text: a.estat === "obert" ? "Marca com a resolt" : "Torna'l a obrir" });
  const sortida = el("span", { class: "muted", role: "status" });
  canvia.addEventListener("click", async () => {
    canvia.disabled = true;
    try {
      const nou = await api(`/api/professor/avisos/${a.id}/estat`, { method: "POST",
        body: JSON.stringify({ estat: a.estat === "obert" ? "resolt" : "obert", nota: nota.value }) });
      if (nou) viewAvisos();  // the count of open ones changes too
    } catch (err) { sortida.textContent = err.message; canvia.disabled = false; }
  });
  const sessio = a.sessio && a.mode === "tutor" ? el("a", { href: `#/professor/${a.sessio}`, text: "Obre la conversa" }) : null;
  const item = el("li", { class: `avis ${a.estat}` },
    el("p", {},
      badge(a.estat === "obert" ? "obert" : "resolt", a.estat === "obert" ? "warn" : "ok"),
      badge(MODES_AVIS[a.mode] || a.mode, "blue"),
      badge(a.rol === "alumne" ? `alumne ${a.alumne ? a.alumne.slice(0, 6) : ""}` : a.rol),
      a.on ? badge(a.on) : null,
      el("span", { class: "muted", text: ` ${new Date(a.creat * 1000).toLocaleString("ca")}` })),
    math(el("p", { class: "avis-comentari", text: a.comentari })),
    a.mostrat ? el("details", {}, el("summary", { text: "Què es mostrava" }), math(el("div", { class: "avis-mostrat", text: a.mostrat }))) : null,
    el("p", { class: "muted" }, a.pagina ? el("a", { href: a.pagina, text: "La pàgina" }) : null, " ", sessio,
      a.sessio ? el("code", { text: ` ${a.sessio}` }) : null),
    a.sessio && CONFIG?.operador ? cridesDe(a.sessio) : null,
    el("div", { class: "tools" }, nota, canvia, sortida));
  return item;
}

// For whoever runs the tool: what the models were asked and answered in that session, to see what went wrong.
function cridesDe(sessio) {
  const caixa = el("details", { class: "crides" }, el("summary", { text: "Crides al model d'aquesta sessió" }));
  caixa.addEventListener("toggle", async () => {
    if (!caixa.open || caixa.dataset.carregat) return;
    caixa.dataset.carregat = "1";
    const cos = el("div", {}, carregant());
    caixa.append(cos);
    try {
      const crides = await api(`/api/professor/crides/${encodeURIComponent(sessio)}`);
      cos.replaceChildren(crides.length ? el("ol", { reversed: "" }, ...crides.map((c) => el("li", {},
        el("p", {}, badge(c.etapa, "blue"), c.torn != null ? badge(`torn ${c.torn}`) : null, badge(c.model),
          c.ok ? null : badge("error", "bad"),
          el("span", { class: "muted", text: ` ${c.latencia_ms ?? "?"} ms, ${c.tokens_entrada ?? 0}+${c.tokens_sortida ?? 0} tokens` })),
        c.error ? el("pre", { class: "crida", text: c.error }) : null,
        c.resposta ? el("details", {}, el("summary", { text: "Resposta" }), el("pre", { class: "crida", text: JSON.stringify(c.resposta, null, 2) })) : null,
        c.prompt ? el("details", {}, el("summary", { text: "Prompt" }), el("pre", { class: "crida", text: `${c.sistema || ""}\n\n${c.prompt}` })) : null)))
        : el("p", { class: "muted", text: "Aquesta sessió no té cap crida registrada." }));
    } catch (err) { cos.replaceChildren(el("p", { role: "alert", text: err.message })); }
  });
  return caixa;
}
