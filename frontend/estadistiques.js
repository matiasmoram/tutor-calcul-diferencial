"use strict";

/* The professors' statistics: how a group is doing in the three modes that keep a record. Counts and averages, no student. */

const PERIODES = [["7", "7 dies"], ["30", "30 dies"], ["", "Tot"]];
const FILES_VISIBLES = 10;
let periodeTriat = "";  // kept while the page is loaded

async function viewEstadistiques() {
  show("professor");
  crumbs([["Inici", "#/"], ["Professorat", "#/professor"], ["Estadístiques", null]]);
  const root = $("#view-professor");
  if (nomesProfessorat(root)) return;
  const req = routeReq;
  const cos = el("div", { class: "stats-body" }, carregant());
  const botons = PERIODES.map(([dies, text]) => {
    const boto = el("button", { type: "button", text, "aria-pressed": String(dies === periodeTriat) });
    boto.addEventListener("click", () => {
      periodeTriat = dies;
      for (const b of botons) b.setAttribute("aria-pressed", String(b === boto));
      carrega();
    });
    return boto;
  });
  let darrera = 0;  // of two periods asked for in a row, only the last one is drawn, also if the other fails later
  async function carrega() {
    const meva = ++darrera;
    const vigent = () => meva === darrera && req === routeReq;
    cos.classList.add("busy");
    const desDe = periodeTriat ? `?des_de=${new Date(Date.now() - Number(periodeTriat) * 864e5).toISOString()}` : "";
    try {
      const dades = await api(`/api/professor/estadistiques${desDe}`);
      if (!vigent()) return;
      cos.replaceChildren(...pintaEstadistiques(dades));
      const grafic = cos.querySelector(".weeks");
      if (grafic) grafic.scrollLeft = grafic.scrollWidth;  // what does not fit is the oldest weeks
    } catch (err) {
      if (!vigent()) return;
      const torna = el("button", { type: "button", class: "btn", text: "Torna-ho a provar" });
      torna.addEventListener("click", () => carrega());
      cos.replaceChildren(el("p", { role: "alert", text: err.message }), el("div", { class: "tools" }, torna));
    } finally {
      if (meva === darrera) cos.classList.remove("busy");
    }
  }
  root.replaceChildren(pestanyesProfessorat("estadistiques"),
    el("div", { class: "stats" },
      el("div", { class: "stats-head" },
        el("h1", { class: "title", text: "Estadístiques" }),
        el("div", { class: "seg", role: "group", "aria-label": "Període" }, ...botons)),
      cos));
  await carrega();
}

function pintaEstadistiques({ us, tutor, errades, afirmacions }) {
  if (!us.sessions) return [el("p", { class: "muted", text: "Encara no hi ha cap sessió en aquest període. Surten aquí quan un alumne escriu al tutor o lliura una activitat." })];
  return [
    xifres(us, tutor, errades, afirmacions),
    el("section", {}, el("h2", { text: "Sessions per setmana" }), setmanes(us.setmanes)),
    seccioTutor(tutor), seccioErrades(errades), seccioAfirmacions(afirmacions),
    el("p", { class: "muted stats-note", text: "Són recomptes de tot el grup, sense cap alumne. Amb poques sessions, els percentatges diuen poc. Contraexemples no desa res i no hi surt." }),
  ].filter(Boolean);
}

/* ---------- Pieces ---------- */

const percentatge = (part, total) => total ? `${Math.round(100 * part / total)}\u00a0%` : "–";
const deTotal = (part, total) => `${part} de ${total} (${percentatge(part, total)})`;
const nota = (n) => n == null ? "–" : `${n}/100`;
const plural = (n, un, molts) => `${n} ${n === 1 ? un : molts}`;

function xifres(us, tutor, errades, afirmacions) {
  const xifra = (nom, valor, detall) => el("div", {},
    el("dt", { text: nom }), el("dd", {}, valor, el("div", { class: "figure-note", text: detall })));
  return el("dl", { class: "figures" },
    xifra("Alumnes", String(us.alumnes), us.anonimes ? `i ${plural(us.anonimes, "sessió anònima", "sessions anònimes")}` : us.alumnes === 1 ? "ha entrat des d'Atenea" : "han entrat des d'Atenea"),
    xifra("Sessions", String(us.sessions), "amb feina feta"),
    xifra("Exercicis resolts", percentatge(tutor.resoltes, tutor.sessions), `${tutor.resoltes} de ${plural(tutor.sessions, "sessió", "sessions")}, amb passos mostrats o sense`),
    xifra("Troba l'error", nota(errades.nota), `nota mitjana de ${plural(errades.lliurades, "sessió", "sessions")}`),
    xifra("Cert o fals", nota(afirmacions.nota), `nota mitjana de ${plural(afirmacions.lliurades, "sessió", "sessions")}`));
}

const ALT_SETMANES = 120;  // px of the tallest bar

function setmanes(files) {
  const max = Math.max(...files.map((s) => s.sessions));
  const dia = (iso) => new Date(iso).toLocaleDateString("ca", { day: "numeric", month: "numeric", timeZone: "UTC" });
  const setmanaDe = (iso) => `setmana ${[1, 11].includes(new Date(iso).getUTCDate()) ? "de l'" : "del "}${dia(iso)}`;
  return el("ol", { class: "weeks", tabindex: "0", "aria-label": "Sessions per setmana" }, ...files.map((s) =>
    el("li", { title: `${plural(s.sessions, "sessió", "sessions")}, ${setmanaDe(s.inici)}` },
      el("span", { "aria-hidden": "true", text: String(s.sessions) }),
      el("span", { class: "bar", style: `height: ${Math.round(ALT_SETMANES * s.sessions / max)}px` }),
      el("span", { "aria-hidden": "true", text: dia(s.inici) }),
      el("span", { class: "sr", text: `${plural(s.sessions, "sessió", "sessions")}, ${setmanaDe(s.inici)}` }))));
}

// Bars of one measure, each with its number: `files` are { nom, detall?, valor, part (0..1) }.
function barres(files) {
  return el("ul", { class: "bars" }, ...files.map((f) =>
    el("li", {},
      el("span", { text: f.nom }), el("span", { class: "value", text: f.valor }),
      el("span", { class: "track", "aria-hidden": "true" }, el("span", { class: "bar", style: `width: ${100 * f.part}%` })),
      f.detall ? el("span", { class: "detail", text: f.detall }) : null)));
}

// `columnes` are [title, isNumber]; a long table shows its first rows and a button for the rest.
function taula(nom, columnes, files) {
  const cos = el("tbody", {}, ...files.slice(0, FILES_VISIBLES));
  const mes = files.length > FILES_VISIBLES
    ? el("button", { type: "button", class: "btn", text: `Mostra'ls tots (${files.length})` }) : null;
  mes?.addEventListener("click", () => {
    const noves = files.slice(FILES_VISIBLES);
    cos.append(...noves);
    noves[0].tabIndex = -1;  // the button goes away: the focus follows to what it showed
    noves[0].focus();
    mes.remove();
  });
  return el("div", { class: "table-block" },
    el("div", { class: "table-wrap", role: "region", "aria-label": nom, tabindex: "0" },
      el("table", { class: "table wrapped" },
        el("thead", {}, el("tr", {}, ...columnes.map(([text, num]) => el("th", { scope: "col", text, ...(num ? { class: "num" } : {}) })))),
        cos)),
    mes);
}

const cella = (text) => el("td", { class: "num", text: String(text) });

function nomFont(font, enllac) {
  return el("td", {}, font.llista && enllac ? el("a", { href: `#/exercicis/${font.llista}/${font.id}`, text: font.etiqueta }) : font.etiqueta);
}

/* ---------- One section per mode ---------- */

function seccioTutor(t) {
  if (!t.sessions) return null;
  const files = t.exercicis.map((e) => el("tr", {},
    nomFont(e.exercici, true), cella(e.alumnes), cella(e.sessions), cella(percentatge(e.resoltes, e.sessions)),
    cella(e.amb_pas_mostrat), cella(e.missatges.toLocaleString("ca")),
    e.pas_dificil
      ? el("td", { class: "step-name" }, math(el("span", { text: e.pas_dificil.titol })), ` (${plural(e.pas_dificil.sessions, "sessió", "sessions")})`)
      : el("td", { class: "step-name", text: "–" })));
  const max = Math.max(...t.concepcions.map((c) => c.sessions));
  return el("section", {},
    el("h2", { text: "Exercicis amb el tutor" }),
    el("p", { class: "muted", text: `En ${t.amb_pas_mostrat} de ${plural(t.sessions, "sessió", "sessions")} (${percentatge(t.amb_pas_mostrat, t.sessions)}) el tutor ha hagut de mostrar un pas sencer. El pas més difícil és el que ha necessitat una pista detallada, o que el mostressin, en més sessions.` }),
    taula("Exercicis amb el tutor", [["Exercici"], ["Alumnes", true], ["Sessions", true], ["Resolts", true], ["Amb un pas mostrat", true], ["Missatges per sessió", true], ["Pas més difícil"]], files),
    ...(t.concepcions.length ? [
      el("h3", { text: "Errors conceptuals més freqüents" }),
      barres(t.concepcions.map((c) => ({ nom: c.nom, detall: c.descripcio, part: c.sessions / max,
        valor: `${plural(c.sessions, "sessió", "sessions")}, ${plural(c.exercicis, "exercici", "exercicis")}` })))] : []));
}

function seccioErrades(e) {
  if (!e.obertes) return null;
  const maxTipus = Math.max(...e.tipus.map((t) => t.total - t.trobats));
  return el("section", {},
    el("h2", { text: "Troba l'error" }),
    el("p", { class: "muted", text: `Lliurades ${e.lliurades} de ${plural(e.obertes, "sessió oberta", "sessions obertes")}. Errors trobats: ${deTotal(e.trobats, e.total)}. Marques on no hi havia cap error: ${e.falsos_positius}.` }),
    ...(e.lliurades ? [
      el("h3", { text: "Errors que no veuen, per tipus" }),
      barres(e.tipus.map((t) => ({ nom: TIPUS_ERROR[t.tipus] || t.tipus, part: maxTipus && (t.total - t.trobats) / maxTipus, valor: `${t.total - t.trobats} sense trobar, de ${t.total} (${percentatge(t.total - t.trobats, t.total)})` }))),
      taula("Troba l'error, per document", [["Document"], ["Alumnes", true], ["Sessions", true], ["Nota mitjana", true], ["Errors trobats", true]],
        e.fonts.map((f) => el("tr", {}, nomFont(f.font), cella(f.alumnes), cella(f.sessions), cella(nota(f.nota)), cella(percentatge(f.trobats, f.total)))))] : []));
}

function seccioAfirmacions(a) {
  if (!a.obertes) return null;
  return el("section", {},
    el("h2", { text: "Cert o fals" }),
    el("p", { class: "muted", text: `Lliurades ${a.lliurades} de ${plural(a.obertes, "sessió oberta", "sessions obertes")}. Respostes encertades: ${deTotal(a.encerts, a.total)}. Encertades i ben justificades: ${deTotal(a.justificades, a.total)}.` }),
    ...(a.afirmacions.length ? [
      el("h3", { text: "Afirmacions més fallades" }),
      el("ol", { class: "missed" }, ...a.afirmacions.map((x) => el("li", {},
        math(el("p", { class: "statement", text: x.enunciat })),
        el("p", { class: "where", text: `${x.veredicte === "cert" ? "És certa" : "És falsa"}. Fallada en ${deTotal(x.fallades, x.respostes)}. ${x.font.etiqueta}` }))))] : []),
    a.lliurades ? taula("Cert o fals, per tema o resultat", [["Tema o resultat"], ["Alumnes", true], ["Sessions", true], ["Nota mitjana", true], ["Encerts", true], ["Ben justificades", true]],
      a.fonts.map((f) => el("tr", {}, nomFont(f.font), cella(f.alumnes), cella(f.sessions), cella(nota(f.nota)), cella(percentatge(f.encerts, f.total)), cella(percentatge(f.justificades, f.total))))) : null);
}
