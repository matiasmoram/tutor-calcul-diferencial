/* The drawing of the course map: each topic is a line, read as the notes are, with a mark per item; what rests on what is an
   arc between marks. The layout depends only on the notes and the width, so it is always the same (docs/graf.md).

   The first part is pure and has its tests in Node (scripts/frontend/mapa-dibuix.test.mjs). muntaDibuix() draws it, and shares
   el(), math() and anella() with app.js. */

const DEMOSTRATS = new Set(["teorema", "proposicio", "lema", "corollari"]);
// What is drawn as a mark one can choose. The rest of the notes (examples, remarks, links between sections) is a tick.
const esMarca = (it) => it.num != null && (DEMOSTRATS.has(it.tipus) || it.tipus === "definicio");

/* ---------- The graph ---------- */

function grafMapa({ cita, usa, proposada }) {
  // From GET /api/mapa: both directions, the citations and which pairs are only a proposal.
  const necessita = {}, serveix = {}, cites = [], proposades = new Set();
  for (const [capa, items] of [["cita", cita], ["usa", usa], ["proposada", proposada]]) {
    for (const [a, l] of Object.entries(items)) {
      for (const b of l) {
        (necessita[a] ??= []).push(b);
        (serveix[b] ??= []).push(a);
        if (capa === "cita") cites.push([a, b]);
        if (capa === "proposada") proposades.add(`${a} ${b}`);
      }
    }
  }
  return { necessita, serveix, cites, proposades };
}

function cadena(veins, id) {
  // Everything reached from `id` following `veins`, without `id`.
  const vist = new Set();
  const cua = [...(veins[id] || [])];
  while (cua.length) {
    const n = cua.pop();
    if (n === id || vist.has(n)) continue;
    vist.add(n);
    cua.push(...(veins[n] || []));
  }
  return vist;
}

/* ---------- The layout ---------- */

const MAPA_ESTRET = 560;  // under this width the topics go by their number and the lines get closer

function disposaMapa(temes, pes, ample) {
  // temes: [{ tema, items }] in the order of the notes. pes(id): how many items rest on it. All in pixels.
  const estret = ample < MAPA_ESTRET;
  const pas = estret ? 52 : 92, dalt = estret ? 34 : 44;
  const inici = estret ? 34 : 196, fi = ample - 14;
  const linies = [], marques = [];
  temes.forEach(({ tema, items }, fila) => {
    const y = dalt + fila * pas;
    // A mark takes one place, a tick less, and a new section leaves a gap.
    let lloc = 0;
    const llocs = items.map((it, i) => {
      const mig = (esMarca(it) ? 1 : 0.4) / 2;
      if (i && it.seccio !== items[i - 1].seccio) lloc += 0.6;
      lloc += 2 * mig;
      return lloc - mig;
    });
    const unitat = (fi - inici) / lloc;
    const escala = Math.min(1, 0.35 + unitat / 45);
    linies.push({ tema, y, x0: inici, x1: fi });
    items.forEach((it, i) => {
      const r = esMarca(it) ? (3 + 1.1 * Math.sqrt(pes(it.id))) * escala : 0;
      marques.push({ id: it.id, tema, fila, x: inici + llocs[i] * unitat, y, r, marca: esMarca(it), definicio: it.tipus === "definicio" });
    });
  });
  return { alt: dalt + (temes.length - 1) * pas + (estret ? 26 : 58), pas, vora: estret ? 0 : inici - 10, estret, linies, marques };
}

function camiMapa(a, b, pas) {
  // Along the same line, an arc over it that does not reach the line above; between two lines, a curve that leaves and arrives upright.
  const n = (v) => Math.round(v * 10) / 10;
  if (a.fila === b.fila) {
    const h = Math.min(pas * 0.55, 13 + Math.abs(a.x - b.x) * 0.14);
    return `M${n(a.x)} ${n(a.y)}C${n(a.x)} ${n(a.y - h)} ${n(b.x)} ${n(b.y - h)} ${n(b.x)} ${n(b.y)}`;
  }
  const mig = n((a.y + b.y) / 2);
  return `M${n(a.x)} ${n(a.y)}C${n(a.x)} ${mig} ${n(b.x)} ${mig} ${n(b.x)} ${n(b.y)}`;
}

function etiquetesMapa(marques, nom, mida, { ample, pas, vora }) {
  // marques, the ones to name with the most important first; the name goes under its mark, one row lower if there is no room,
  // and is left out if there is none there either. mida(text, id) is its width; one wider than the drawing is cut.
  const cap = (text, id) => {
    if (mida(text, id) <= ample - vora) return text;
    let curt = text;
    while (curt && mida(`${curt}…`, id) > ample - vora) curt = curt.slice(0, -1).trimEnd();
    return `${curt}…`;
  };
  const caixes = [], out = [];
  const files = pas > 80 ? [0, 16] : [0];
  for (const m of marques) {
    const text = cap(nom(m.id), m.id), w = mida(text, m.id);
    const x = Math.max(vora, Math.min(ample - w, m.x - w / 2));
    for (const baixa of files) {
      const y = m.y + Math.max(m.r, 4) + 14 + baixa;
      const c = { x0: x - 7, x1: x + w + 7, y0: y - 12, y1: y + 3 };
      if (caixes.some((o) => c.x0 < o.x1 && c.x1 > o.x0 && c.y0 < o.y1 && c.y1 > o.y0)) continue;
      caixes.push(c);
      out.push({ id: m.id, text, x, y });
      break;
    }
  }
  return out;
}

function marcaPropera(marques, x, y, abast) {
  let millor = null, min = abast;
  for (const m of marques) {
    if (!m.marca) continue;
    const d = Math.hypot(m.x - x, m.y - y) - m.r / 2;  // a big mark is easier to hit
    if (d < min) { min = d; millor = m; }
  }
  return millor;
}

function marcaVeina(marques, id, tecla) {
  // Where an arrow takes the focus: along the line, or to the mark right above or below.
  const bones = marques.filter((m) => m.marca);
  const i = bones.findIndex((m) => m.id === id), ara = bones[i];
  if (tecla === "ArrowLeft" || tecla === "ArrowRight") return bones[i + (tecla === "ArrowLeft" ? -1 : 1)] || ara;
  if (tecla === "Home" || tecla === "End") return bones.filter((m) => m.fila === ara.fila).at(tecla === "Home" ? 0 : -1);
  const fila = ara.fila + (tecla === "ArrowUp" ? -1 : 1);
  return bones.filter((m) => m.fila === fila).reduce((a, b) => (a && Math.abs(a.x - ara.x) <= Math.abs(b.x - ara.x) ? a : b), null) || ara;
}

/* ---------- The drawing ---------- */

function svgEl(tag, attrs = {}, ...children) {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.append(...children);
  return n;
}

function muntaDibuix({ temes, graf, etiqueta, nom, href }) {
  // etiqueta(id) and nom(id) are how an item is called in full and in short. Returns the figure and mostra(vista), where vista
  // is null at rest or { centre, amunt, avall, lluny }: the item chosen (if any), the ids it rests on, those that rest on it
  // and those further away.
  const pes = (id) => (graf.serveix[id] || []).length;
  const importancia = (m) => Math.sqrt(pes(m.id)) + (m.definicio ? 0 : 1.5) + (/^Teorema/.test(nom(m.id)) ? 1.5 : 0);
  const svg = svgEl("svg", { role: "group", "aria-label": "Mapa del curs. Fletxes: recorre els resultats; Retorn: en tria un.", class: "mapa-svg" });
  const noms = el("div", { class: "mapa-temes" }, ...temes.map((t) => el("p", {},
    el("span", { class: "mapa-tema-num", text: String(t.tema) }), math(el("span", { class: "mapa-tema-nom", text: t.titol })))));
  const node = el("div", { class: "mapa-dibuix" }, noms, svg);
  const llenc = document.createElement("canvas").getContext("2d");
  const capes = Object.fromEntries(["linies", "arcs", "marques", "etiquetes", "tria"].map((c) => [c, svgEl("g", { class: c })]));
  for (const c of ["linies", "arcs", "etiquetes", "tria"]) capes[c].setAttribute("aria-hidden", "true");
  svg.append(...Object.values(capes));

  let pla = null, lloc = {}, enllac = {}, vista = null, mirada = null;

  const veins = (id) => {
    const amunt = graf.necessita[id] || [], avall = graf.serveix[id] || [];
    return { centre: id, amunt, avall, lluny: [...cadena(graf.necessita, id), ...cadena(graf.serveix, id)] };
  };

  function disposa() {
    const ample = svg.clientWidth;
    if (!ample) return;
    pla = disposaMapa(temes, pes, ample);
    pla.ample = ample;
    lloc = Object.fromEntries(pla.marques.map((m) => [m.id, m]));
    svg.setAttribute("viewBox", `0 0 ${ample} ${pla.alt}`);
    svg.style.height = `${pla.alt}px`;
    node.classList.toggle("estret", pla.estret);
    pla.linies.forEach((l, i) => { noms.children[i].style.top = `${l.y}px`; });
    capes.linies.replaceChildren(...pla.linies.map((l) => svgEl("line", { x1: l.x0, x2: l.x1, y1: l.y, y2: l.y })));
    const actiu = document.activeElement?.closest?.(".mapa-svg a")?.dataset.id;
    enllac = {};
    capes.marques.replaceChildren(...temes.map((t) => svgEl("g", { role: "group", "aria-label": `Tema ${t.tema}` },
      ...pla.marques.filter((m) => m.tema === t.tema).map((m) => {
        if (!m.marca) return svgEl("line", { x1: m.x, x2: m.x, y1: m.y - 3, y2: m.y + 3, class: "tic", "data-id": m.id });
        const cercle = { cx: m.x, cy: m.y };
        return enllac[m.id] = svgEl("a", { href: href(m.id), tabindex: "-1", "aria-label": etiqueta(m.id), "data-id": m.id, class: m.definicio ? "definicio" : "demostrat" },
          svgEl("circle", { ...cercle, r: m.r + 5, class: "focus" }), svgEl("circle", { ...cercle, r: m.r, class: "marca" }));
      }))));
    pinta();
    enllac[actiu]?.focus({ preventScroll: true });
  }

  function pinta() {
    if (!pla) return;
    const v = mirada ? veins(mirada) : vista;
    const amunt = new Set(v?.amunt), avall = new Set(v?.avall), lluny = new Set(v?.lluny);
    const dins = (id) => id === v?.centre || amunt.has(id) || avall.has(id) || lluny.has(id);
    node.classList.toggle("triat", !!v);
    node.classList.toggle("sense-centre", !!v && !v.centre);
    node.classList.toggle("molts", avall.size > 20);
    for (const n of capes.marques.querySelectorAll("[data-id]")) {
      const id = n.dataset.id;
      n.classList.toggle("ences", !!v && dins(id));
      n.classList.toggle("prop", amunt.has(id) || avall.has(id));
      n.classList.toggle("centre", id === v?.centre);
      if (n.localName === "a") n.setAttribute("tabindex", id === (enllac[vista?.centre] ? vista.centre : pla.marques.find((m) => m.marca).id) ? "0" : "-1");
      if (id === vista?.centre) n.setAttribute("aria-current", "true");
      else n.removeAttribute("aria-current");
    }
    const arc = (a, b, cls) => svgEl("path", { d: camiMapa(lloc[a], lloc[b], pla.pas), class: `arc ${cls}${graf.proposades.has(`${a} ${b}`) ? " proposta" : ""}` });
    // At rest, what a text cites by name. With one chosen, all its arcs, over the citations of the chain it belongs to.
    const fons = graf.cites.filter(([a, b]) => lloc[a].marca && lloc[b].marca && (!v || (v.centre && dins(a) && dins(b))));
    capes.arcs.replaceChildren(...fons.map(([a, b]) => arc(a, b, "fons")),
      ...(v?.centre ? [...v.avall.map((a) => arc(a, v.centre, "avall")), ...v.amunt.map((b) => arc(v.centre, b, "amunt"))] : []));

    const font = getComputedStyle(capes.etiquetes);
    const mida = (text, id) => {
      llenc.font = `${id === v?.centre ? "600 " : ""}${font.fontSize} ${font.fontFamily}`;  // as style.css draws them
      return llenc.measureText(text).width;
    };
    const ordre = pla.marques.filter((m) => (v ? m.id === v.centre || amunt.has(m.id) || avall.has(m.id) : m.marca))
      .sort((a, b) => (b.id === v?.centre) - (a.id === v?.centre) || b.marca - a.marca || importancia(b) - importancia(a));
    capes.etiquetes.replaceChildren(...etiquetesMapa(ordre, nom, mida, pla)
      .map((t) => svgEl("text", { x: t.x, y: t.y, class: t.id === v?.centre ? "centre" : "" }, t.text)));

    // The red pen goes round the one in hand.
    const c = lloc[vista?.centre];
    const mig = c && Math.max(c.r, 4) + 6;
    capes.tria.replaceChildren(...(c ? [svgEl("g", { class: "ring", transform: `translate(${c.x - mig} ${c.y - mig}) scale(${mig / 18})` }, anella().firstElementChild)] : []));
  }

  const mira = (id) => {
    if (id === mirada) return;
    mirada = id;
    pinta();
  };
  const sota = (e, abast) => {
    const caixa = svg.getBoundingClientRect();
    return marcaPropera(pla.marques, e.clientX - caixa.left, e.clientY - caixa.top, abast);
  };
  svg.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse") return;
    const m = sota(e, 16);
    svg.classList.toggle("a-sobre", !!m);
    mira(m && m.id !== vista?.centre ? m.id : null);
  });
  svg.addEventListener("pointerleave", () => mira(null));
  svg.addEventListener("click", (e) => {
    // The marks are small: a click beside one, or a finger, takes the nearest.
    if (e.target.closest("a") && (e.detail === 0 || e.ctrlKey || e.metaKey || e.shiftKey)) return;  // Enter, or another tab
    e.preventDefault();
    const m = sota(e, 24);
    if (m) location.hash = href(m.id);
  });
  svg.addEventListener("keydown", (e) => {
    const id = e.target.closest("a")?.dataset.id;
    if (!id || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    enllac[marcaVeina(pla.marques, id, e.key).id].focus();
  });
  // On the box, not on the drawing: with these listeners Chrome makes an <svg> one more stop of the Tab key.
  node.addEventListener("focusin", (e) => {
    const a = e.target.closest("a");
    if (a?.matches(":focus-visible")) mira(a.dataset.id);
  });
  node.addEventListener("focusout", () => mira(null));

  new ResizeObserver(() => { if (svg.clientWidth !== pla?.ample) disposa(); }).observe(svg);
  document.fonts.addEventListener("loadingdone", pinta);  // the names are measured
  return { node, mostra(nova) { vista = nova; mirada = null; pinta(); }, veins };
}
