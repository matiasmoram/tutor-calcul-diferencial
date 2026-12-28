/* «Mapa» of Teoria: what a result of the notes rests on and what rests on it, or what to know before an exercise.

   #/teoria/mapa            search
   #/teoria/mapa/T2.23      a result
   #/teoria/mapa/t2-15a     an exercise

   The data is the knowledge graph (docs/graf.md): GET /api/mapa/{id}. The strip draws the notes as a line, one mark per result
   in their order; the lists below say the same in words and are what one can press. Shares el(), math(), api(), crumbs(), show(),
   getTeoria(), getLlista(), plana(), statement(), llegeixEnObrir() and etiquetaCurta() with app.js. */

const EXERCICI = /^t(\d)-(\d+)([a-z]?)$/;

function nomExercici(id) {
  const [, tema, num, part] = EXERCICI.exec(id);
  return { curt: `Exercici ${num}${part ? `(${part})` : ""}`, tema: Number(tema), href: `#/exercicis/tema-${tema}/${id}` };
}

function nomResultat(it) {
  // A paragraph of the notes without number goes by its title.
  return it.num != null ? etiquetaCurta(it.etiqueta) : it.nom;
}

async function viewMapa(id) {
  show("teoria");
  const path = [["Inici", "#/"], ["Teoria", "#/teoria"]];
  crumbs([...path, ["Mapa", id ? "#/teoria/mapa" : null], ...(id ? [[id, null]] : [])]);
  const root = $("#view-teoria");
  const req = routeReq;
  root.replaceChildren(carregant());
  const [teoria, llistes, veins] = await Promise.all([getTeoria(), getLlistes(), id ? api(`/api/mapa/${encodeURIComponent(id)}`) : null]);
  if (!teoria.byKey) indexTeoria(teoria);
  if (req !== routeReq) return;

  const items = teoria.temes.flatMap((t) => t.items);
  const byId = Object.fromEntries(items.map((it) => [it.id, it]));
  const exercici = id && EXERCICI.test(id) ? nomExercici(id) : null;
  const titol = exercici ? `${exercici.curt} del Tema ${exercici.tema}` : id ? nomResultat(byId[id]) : "Mapa de la teoria";
  crumbs([...path, ["Mapa", id ? "#/teoria/mapa" : null], ...(id ? [[titol, null]] : [])]);

  const cap = id && !exercici && byId[id].num != null
    ? el("h1", { class: "title" }, el("span", { class: "doc-label", text: titol }), math(el("span", { text: byId[id].nom ? `. ${byId[id].nom}` : "" })))
    : el("h1", { class: "title", text: titol });
  const parts = [el("header", { class: "page-head" }, cap, cercaMapa(items, llistes))];
  if (!id) {
    parts.push(el("p", { class: "mapa-intro", text: "Tria un resultat i veuràs en què es recolza i on es fa servir. Tria un exercici i veuràs què cal saber abans de començar-lo." }));
    const teoremes = items.filter((it) => it.num != null && (it.tipus === "teorema" || (it.nom || "").startsWith("Teorema")));
    parts.push(el("section", { class: "mapa-inici" },
      el("h2", { text: "Els teoremes del curs" }),
      ...bandes(teoremes.map((it) => ({ id: it.id, motius: [] })), byId)));
    root.replaceChildren(...parts);
    return;
  }

  const directes = (l) => l.filter((n) => n.motius.length);
  const lluny = (l) => l.filter((n) => !n.motius.length);
  parts.push(...(exercici ? await enunciatMapa(id, exercici) : [textMapa(byId[id])]));
  if (req !== routeReq) return;
  parts.push(tiraMapa(teoria.temes, exercici ? null : id, veins));

  const columna = (titolCol, buit, veinsCol, resum) => {
    const mes = lluny(veinsCol);
    return el("section", { class: "mapa-col" },
      el("h2", { text: titolCol }),
      directes(veinsCol).length ? perTemes(directes(veinsCol), byId) : el("p", { class: "muted", text: buit }),
      mes.length ? el("details", { class: "mapa-lluny" }, el("summary", { text: resum(mes.length) }), perTemes(mes, byId)) : null);
  };
  const cols = [exercici
    ? columna("Què cal saber abans", "L'enunciat no fa servir cap noció dels apunts.", veins.necessita, (n) => `I, darrere d'això, ${n} més`)
    : columna("En què es recolza", "No es recolza en cap altre resultat dels apunts.", veins.necessita, (n) => `I, darrere d'aquests, ${n} més`)];
  if (!exercici) {
    cols.push(columna("On es fa servir", "Cap altre resultat dels apunts no el fa servir.", veins.serveix, (n) => `I, a través d'aquests, ${n} més`));
  }
  parts.push(el("div", { class: "mapa-cols" }, ...cols));
  if (veins.exercicis.length) parts.push(exercicisMapa(veins.exercicis));
  root.replaceChildren(...parts);
}

function textMapa(it) {
  const body = el("div", { class: "result-body mapa-text", "data-cites": it.tema });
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
    ...items.filter((it) => it.num != null).map((it) => ({ id: it.id, nom: it.nom, etiqueta: it.etiqueta, clau: plana(`${it.etiqueta} ${it.nom || ""} ${it.id}`) })),
    ...llistes.flatMap((l) => l.exercicis).filter((id) => EXERCICI.test(id)).map((id) => {
      const { curt, tema } = nomExercici(id);
      return { id, etiqueta: `${curt} (Tema ${tema})`, clau: plana(`${curt} (tema ${tema}) ${id} ${id.slice(1).replace("-", ".")}`) };
    }),
  ];
  camp.addEventListener("input", () => {
    const paraules = plana(camp.value).split(/\s+/).filter(Boolean);
    const bons = paraules.length ? tot.filter((x) => paraules.every((p) => x.clau.includes(p))).slice(0, 8) : [];
    trobats.replaceChildren(...bons.map((x) => el("li", {},
      el("a", { href: `#/teoria/mapa/${x.id}` }, el("span", { class: "mapa-etiqueta", text: x.etiqueta }), x.nom ? math(el("span", { text: x.nom })) : null))));
    trobats.classList.toggle("hidden", !bons.length);
    cap.textContent = !paraules.length ? "" : bons.length ? `${bons.length} ${bons.length === 1 ? "coincidència" : "coincidències"}` : "Cap resultat ni exercici amb aquest nom.";
    cap.classList.toggle("sr-only", bons.length > 0);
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
  return cerca;
}

const MOLTS = 15;  // from here on a list shows its topics closed, with how many each one has

function perTemes(veins, byId) {
  return el("div", { class: "mapa-bandes" }, ...bandes(veins, byId, veins.length >= MOLTS));
}

function bandes(veins, byId, plegades = false) {
  // One band per topic, in the order of the notes.
  const temes = Map.groupBy(veins, (n) => byId[n.id].tema);
  const fila = (n) => {
    const it = byId[n.id];
    return el("li", {},
      el("a", { href: `#/teoria/mapa/${n.id}` },
        el("span", { class: "mapa-etiqueta", text: etiquetaCurta(it.etiqueta).replace(/^Apunts del Tema \d+, §?$|^Apunts del Tema \d+, /, "") }),
        it.nom ? math(el("span", { text: it.nom })) : null),
      n.motius.length ? math(el("p", { class: "mapa-motiu", text: motiu(n) })) : null);
  };
  return [...temes].map(([tema, l]) => {
    const files = el("ul", {}, ...l.map(fila));
    if (!plegades || temes.size === 1) return el("section", { class: "mapa-banda" }, el("h3", { text: `Tema ${tema}` }), files);
    return el("details", { class: "mapa-banda plegada" }, el("summary", { text: `Tema ${tema}: ${l.length}` }), files);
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
    el("h2", { text: "Exercicis on cal saber-ho" }),
    ...[...temes].map(([tema, l]) => el("p", {}, el("span", { class: "mapa-tema", text: `Tema ${tema}` }),
      ...l.map((n) => el("a", { href: nomExercici(n.id).href, title: n.motius[0], text: nomExercici(n.id).curt.replace("Exercici ", "") })))));
}

/* The notes as a line: a mark per result, a gap between topics. Arcs above go to what the chosen one rests on, arcs below to
   what rests on it; the marks further away are only darker. Hidden from screen readers: the lists say it in words. */
function tiraMapa(temes, triat, { necessita, serveix }) {
  const PAS = 4, BUIT = 14, ALT = 84;
  const NS = "http://www.w3.org/2000/svg";
  const svg = (tag, attrs) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    return n;
  };
  const lloc = {};
  const fills = [];
  let x = 6;
  const temaX = temes.map((t) => {
    const inici = x;
    for (const it of t.items) { lloc[it.id] = x; x += PAS; }
    const fi = x - PAS;
    x += BUIT;
    return [t.tema, inici, fi];
  });
  const ample = x - BUIT + 2;
  const amunt = Object.fromEntries(necessita.map((n) => [n.id, n]));
  const avall = Object.fromEntries(serveix.map((n) => [n.id, n]));
  const baix = triat ? ALT : 0;  // an exercise is not in the notes: nothing rests on it
  const y = ALT;
  for (const [id, cx] of Object.entries(lloc)) {
    const n = amunt[id] || avall[id];
    const classe = id === triat ? "triat" : n ? (n.motius.length ? "prop" : "lluny") : "";
    fills.push(svg("line", { x1: cx, x2: cx, y1: y - (classe ? 7 : 4), y2: y + (classe ? 7 : 4), class: `marca ${classe}` }));
  }
  const des = triat ? lloc[triat] : null;
  if (des != null) {
    for (const [l, sentit] of [[necessita, -1], [serveix, 1]]) {
      for (const n of l) {
        if (!n.motius.length) continue;
        const a = lloc[n.id];
        const h = Math.min(ALT - 12, 14 + Math.abs(a - des) * 0.16) * sentit;
        fills.push(svg("path", { d: `M ${des} ${y + 8 * sentit} C ${des} ${y + 8 * sentit + h * 1.2}, ${a} ${y + 8 * sentit + h * 1.2}, ${a} ${y + 8 * sentit}`, class: `arc${n.proposta ? " proposta" : ""}` }));
      }
    }
  }
  const dibuix = svg("svg", { viewBox: `0 ${triat ? 0 : ALT - 12} ${ample} ${(triat ? ALT : 12) + (baix || 12)}`, preserveAspectRatio: "none", "aria-hidden": "true", class: "mapa-tira-svg" });
  dibuix.append(...fills);
  const noms = el("div", { class: "mapa-tira-temes", "aria-hidden": "true" }, ...temaX.map(([tema, a, b]) => {
    const s = el("span", { text: `Tema ${tema}` });
    s.style.left = `${(100 * (a + b)) / 2 / ample}%`;
    return s;
  }));
  return el("figure", { class: `mapa-tira${triat ? "" : " curta"}` }, dibuix, noms,
    triat ? el("figcaption", { text: "Els apunts en línia, del Tema 1 al 6. Amunt, en què es recolza; avall, on es fa servir." })
      : el("figcaption", { text: "Els apunts en línia, del Tema 1 al 6, amb el que cal saber marcat." }));
}
