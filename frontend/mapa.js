/* «Mapa» of Teoria: the whole course in one drawing, what a result rests on and what rests on it, and what to know before an
   exercise.

   #/teoria/mapa            the course
   #/teoria/mapa/T2.23      with a result chosen
   #/teoria/mapa/t2-15a     with what an exercise needs

   One page for the three: the drawing (mapa-dibuix.js) stays, the address says what is lit, and the notes beside it say it in
   words. The data is the knowledge graph (docs/graf.md): GET /api/mapa and GET /api/mapa/{id}. Shares el(), math(), api(),
   crumbs(), show(), getTeoria(), getLlistes(), getLlista(), plana(), statement(), llegeixEnObrir() and etiquetaCurta() with
   app.js. */

const EXERCICI = /^t(\d)-(\d+)([a-z]?)$/;

function nomExercici(id) {
  const [, tema, num, part] = EXERCICI.exec(id);
  return { curt: `Exercici ${num}${part ? `(${part})` : ""}`, tema: Number(tema), href: `#/exercicis/tema-${tema}/${id}` };
}

function nomResultat(it) {
  // A paragraph of the notes without number goes by its title.
  return it.num != null ? etiquetaCurta(it.etiqueta) : it.nom;
}

// The names of the notes write C^r and R^n without dollars, and the drawing has no KaTeX.
const EXPONENTS = { r: "ʳ", n: "ⁿ", m: "ᵐ", p: "ᵖ", 1: "¹", 2: "²", 3: "³" };
const nomMapa = (it) => (it.nom || nomResultat(it)).replace(/\^([rnmp123])(?!\w)/g, (_, e) => EXPONENTS[e]);

document.addEventListener("keydown", (e) => {
  // On the document: after opening an address the focus is nowhere yet.
  if (e.key === "Escape" && !e.defaultPrevented && !e.target.closest(".mapa-cerca") && location.hash.startsWith("#/teoria/mapa/")) location.hash = "#/teoria/mapa";
});

let mapa = null;  // the page once built: { byId, graf, dibuix, cerca, notes }
let muntant = null;  // its building, shared by the addresses visited meanwhile

async function viewMapa(id) {
  show("mapa");
  crumbs([["Inici", "#/"], ["Teoria", "#/teoria"], ["Mapa", null]]);
  const req = routeReq;
  if (!mapa) $("#view-mapa").replaceChildren(el("div", { class: "mapa-full" }, carregant()));
  else if (id) {
    // What the drawing already knows, at once; the words come after.
    if (mapa.byId[id]) mapa.dibuix.mostra(mapa.dibuix.veins(id));
    mapa.notes.replaceChildren(carregant());
  }
  muntant ??= muntaMapa().catch((err) => { muntant = null; throw err; });
  const [veins] = await Promise.all([id ? api(`/api/mapa/${encodeURIComponent(id)}`) : null, muntant]);
  const exercici = id && EXERCICI.test(id) ? nomExercici(id) : null;
  const enunciat = exercici ? await enunciatMapa(id, exercici) : [];
  if (req !== routeReq) return;

  const { byId, dibuix, cerca, notes } = mapa;
  const directes = veins ? veins.necessita.filter((n) => n.motius.length) : [];
  dibuix.mostra(!id ? null : exercici
    ? { centre: null, amunt: directes.map((n) => n.id), avall: [], lluny: veins.necessita.map((n) => n.id) }
    : dibuix.veins(id));
  cerca.buida();
  notes.replaceChildren(...(exercici ? notesMapaExercici(exercici, enunciat, veins) : id ? notesMapaResultat(byId[id], veins) : notesMapaInici()));
  notes.scrollTop = 0;
  if (id) document.title = `${exercici ? `${exercici.curt} del Tema ${exercici.tema}` : nomResultat(byId[id])} – Tutor socràtic`;
}

async function muntaMapa() {
  const [teoria, llistes, enllacos] = await Promise.all([getTeoria(), getLlistes(), api("/api/mapa")]);
  if (!teoria.byKey) indexTeoria(teoria);
  const items = teoria.temes.flatMap((t) => t.items);
  const byId = Object.fromEntries(items.map((it) => [it.id, it]));
  const graf = grafMapa(enllacos);
  const dibuix = muntaDibuix({
    temes: teoria.temes, graf,
    nom: (id) => nomMapa(byId[id]),
    etiqueta: (id) => `${nomResultat(byId[id])}${byId[id].nom ? `. ${nomMapa(byId[id])}` : ""}`,
    href: (id) => `#/teoria/mapa/${id}`,
  });
  const cerca = cercaMapa(items, llistes);
  const notes = el("aside", { class: "mapa-notes", "aria-label": "Notes del mapa" });
  mapa = { byId, graf, dibuix, cerca, notes };
  $("#view-mapa").replaceChildren(
    el("div", { class: "mapa-full" },
      el("header", { class: "page-head" }, el("h1", { class: "title", text: "Mapa del curs" }), cerca.node),
      el("figure", {}, dibuix.node, llegenda())),
    notes,
    el("section", { class: "mapa-full mapa-llista" },
      el("h2", { text: "Els mateixos resultats, en llista" }),
      ...bandes(items.filter(esMarca).map((it) => ({ id: it.id, motius: [] })), byId, true,
        (tema) => `Tema ${tema}. ${teoria.temes.find((t) => t.tema === tema).titol}`)));
}

function llegenda() {
  const mostra = (cls, ...fills) => svgEl("svg", { class: "mapa-mostra", viewBox: "0 0 26 14", "aria-hidden": "true" }, svgEl("g", { class: cls }, ...fills));
  const punt = () => svgEl("circle", { cx: 13, cy: 7, r: 5, class: "marca" });
  const ratlla = (cls) => svgEl("path", { d: "M1 12C1 1 25 1 25 12", class: `arc ${cls}` });
  return el("figcaption", { class: "mapa-llegenda" },
    ...[[mostra("demostrat", punt()), "resultat demostrat"], [mostra("definicio", punt()), "definició"],
      [mostra("arcs", ratlla("fons")), "una cita"],
      [mostra("arcs", ratlla("amunt")), "en què es recolza"], [mostra("arcs", ratlla("avall")), "on es fa servir"],
      [mostra("arcs", ratlla("amunt proposta")), "proposta sense revisar"]]
      .map(([dibuix, text]) => el("span", {}, dibuix, text)),
    el("span", { text: "Com més gran és la marca, més cops es fa servir." }));
}

/* ---------- The notes beside the drawing ---------- */

function notesMapaInici() {
  const { byId, graf } = mapa;
  const cops = (id) => graf.serveix[id].length;
  const primers = Object.keys(graf.serveix).filter((id) => esMarca(byId[id])).sort((a, b) => cops(b) - cops(a)).slice(0, 8);
  return [
    el("h2", { text: "Què es recolza en què" }),
    el("p", { text: "Tria un resultat i veuràs en què es recolza i on es fa servir. Si cerques un exercici, veuràs què cal saber abans de començar-lo." }),
    el("h3", { text: "El que més es fa servir" }),
    el("ol", { class: "mapa-primers" }, ...primers.map((id) => el("li", {},
      el("a", { href: `#/teoria/mapa/${id}`, text: nomMapa(byId[id]) }), el("span", { text: `${cops(id)} cops` })))),
  ];
}

function notesMapaCap(etiqueta, nom) {
  return el("header", { class: "mapa-notes-cap" },
    el("h2", {}, el("span", { class: "doc-label", text: etiqueta }), nom ? math(el("span", { text: `. ${nom}` })) : null),
    el("a", { class: "icon-btn", href: "#/teoria/mapa", "aria-label": "Torna al mapa sencer", text: "×" }));
}

function notesMapaResultat(it, { necessita, serveix, exercicis }) {
  return [
    it.num != null ? notesMapaCap(nomResultat(it), it.nom && nomMapa(it)) : notesMapaCap(nomMapa(it)),
    textMapa(it),
    veinsMapa("En què es recolza", "No es recolza en cap altre resultat dels apunts.", necessita, (n) => `I, darrere d'aquests, ${n} més`),
    veinsMapa("On es fa servir", "Cap altre resultat dels apunts no el fa servir.", serveix, (n) => `I, a través d'aquests, ${n} més`),
    exercicis.length ? exercicisMapa(exercicis) : null].filter(Boolean);
}

function notesMapaExercici({ curt, tema }, enunciat, { necessita }) {
  return [
    notesMapaCap(`${curt} del Tema ${tema}`), ...enunciat,
    veinsMapa("Què cal saber abans", "L'enunciat no fa servir cap noció dels apunts.", necessita, (n) => `I, darrere d'això, ${n} més`)];
}

function veinsMapa(titol, buit, veins, resum) {
  // Those beside it, with the words that put them there; those further away, folded.
  const directes = veins.filter((n) => n.motius.length), lluny = veins.filter((n) => !n.motius.length);
  return el("section", {},
    el("h3", { text: titol }),
    ...(directes.length ? bandes(directes, mapa.byId, directes.length >= MOLTS) : [el("p", { class: "muted", text: buit })]),
    lluny.length ? el("details", { class: "mapa-lluny" }, el("summary", { text: resum(lluny.length) }), ...bandes(lluny, mapa.byId, lluny.length >= MOLTS)) : null);
}

function textMapa(it) {
  const body = el("div", { class: "result-body", "data-cites": it.tema });
  const d = el("details", {}, el("summary", { text: `Llegeix-ne el text (Tema ${it.tema}, pàg. ${it.pagina})` }), body);
  llegeixEnObrir(d, body, it);
  return d;
}

async function enunciatMapa(id, { tema, href }) {
  const ex = (await getLlista(`tema-${tema}`)).exercicis.find((e) => e.id === id);
  return [
    math(el("div", { class: "course mapa-enunciat" }, statement(ex, true, true))),
    el("a", { class: "btn", href, text: "Obre l'exercici" }),
  ];
}

function cercaMapa(items, llistes) {
  // Results by label or name; exercises by «2.15a», «t2-15a» or «exercici 15».
  const camp = el("input", { type: "search", class: "field", placeholder: "Resultat o exercici", "aria-label": "Cerca un resultat o un exercici", autocomplete: "off", "aria-controls": "mapa-trobats" });
  const trobats = el("ul", { class: "mapa-trobats hidden", id: "mapa-trobats" });
  const cap = el("p", { class: "muted", role: "status" });
  const tot = [
    ...items.filter((it) => it.num != null).map((it) => ({ id: it.id, nom: it.nom && nomMapa(it), etiqueta: it.etiqueta, clau: plana(`${it.etiqueta} ${it.nom || ""} ${it.id}`) })),
    ...llistes.flatMap((l) => l.exercicis).filter((id) => EXERCICI.test(id)).map((id) => {
      const { curt, tema } = nomExercici(id);
      return { id, etiqueta: `${curt} (Tema ${tema})`, clau: plana(`${curt} (tema ${tema}) ${id} ${id.slice(1).replace("-", ".")}`) };
    }),
  ];
  camp.addEventListener("input", () => {
    const paraules = plana(camp.value).split(/\s+/).filter(Boolean);
    const tots = paraules.length ? tot.filter((x) => paraules.every((p) => x.clau.includes(p))) : [];
    const bons = tots.slice(0, 8);
    trobats.replaceChildren(...bons.map((x) => el("li", {},
      el("a", { href: `#/teoria/mapa/${x.id}` }, el("span", { class: "mapa-etiqueta", text: x.etiqueta }), x.nom ? math(el("span", { text: x.nom })) : null))));
    trobats.classList.toggle("hidden", !bons.length);
    cap.textContent = !paraules.length ? "" : bons.length ? `${tots.length > bons.length ? `${bons.length} de ` : ""}${tots.length} ${tots.length === 1 ? "coincidència" : "coincidències"}` : "Cap resultat ni exercici amb aquest nom.";
    cap.classList.toggle("sr-only", bons.length > 0 && bons.length === tots.length);
  });
  camp.addEventListener("keydown", (e) => {
    if (e.key === "Enter") trobats.querySelector("a")?.click();
  });
  const cerca = el("search", { class: "mapa-cerca" }, camp, trobats, cap);
  cerca.addEventListener("focusout", (e) => {
    if (!cerca.contains(e.relatedTarget)) trobats.classList.add("hidden");
  });
  camp.addEventListener("focus", () => trobats.classList.toggle("hidden", !trobats.children.length));
  trobats.addEventListener("mousedown", (e) => e.preventDefault());  // Safari does not focus a pressed link: the list would close first
  return { node: cerca, buida() { camp.value = ""; camp.dispatchEvent(new Event("input")); } };
}

const MOLTS = 15;  // from here on a list shows its topics closed, with how many each one has

function bandes(veins, byId, plegades = false, titol = (tema, n) => `Tema ${tema}: ${n}`) {
  // One band per topic, in the order of the notes.
  const temes = Map.groupBy(veins, (n) => byId[n.id].tema);
  const fila = (n) => {
    const it = byId[n.id];
    return el("li", {}, el("a", { href: `#/teoria/mapa/${n.id}` },
      el("span", { class: "mapa-etiqueta", text: etiquetaCurta(it.etiqueta).replace(/^Apunts del Tema \d+, §?$|^Apunts del Tema \d+, /, "") }), " ",
      it.nom ? math(el("span", { text: nomMapa(it) })) : null,
      n.motius.length ? math(el("span", { class: "mapa-motiu", text: motiu(n) })) : null));
  };
  return [...temes].map(([tema, l]) => {
    const files = el("ul", {}, ...l.map(fila));
    if (!plegades || temes.size === 1) return el("section", { class: "mapa-banda" }, el("h4", { text: `Tema ${tema}` }), files);
    return el("details", { class: "mapa-banda plegada" }, el("summary", {}, math(el("span", { text: titol(tema, l.length) }))), files);
  });
}

function motiu(n) {
  // One reason is enough to understand it: the first one that is not a guess.
  const m = n.motius[0];
  return m[0].toUpperCase() + m.slice(1) + (/[.!?]$/.test(m) ? "" : ".");
}

function exercicisMapa(exercicis) {
  const temes = Map.groupBy(exercicis, (n) => nomExercici(n.id).tema);
  return el("section", { class: "mapa-exercicis" },
    el("h3", { text: "Exercicis on cal saber-ho" }),
    ...[...temes].map(([tema, l]) => el("p", {}, el("span", { class: "mapa-tema", text: `Tema ${tema}` }),
      ...l.map((n) => el("a", { href: nomExercici(n.id).href, title: n.motius[0], text: nomExercici(n.id).curt.replace("Exercici ", "") })))));
}
