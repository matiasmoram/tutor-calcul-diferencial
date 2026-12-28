"use strict";

/* The study dock: the plot of the exercise and the notes, beside the work (the tutor, Troba l'error, Cert o fals). It is
   built on createDock() (dock.js) and shares el(), math(), api(), getTeoria(), theoryCard() and resultatTeoria() with app.js.

   One at a time, in `estudi`: openTheory() and the citations of the notes open in it; on the pages without one, in a dialog.
   Nothing here answers the exercise. While the work is not finished the plot is mounted with reveal: "work" (visual.js),
   and `reservat` is a result of the notes that is itself the answer key: it is neither listed nor linked. */

let estudi = null;

function tancaEstudi() {
  estudi?.destroy();
  estudi = null;
}

function muntaEstudi({ host, tema, visual = null, teoria = [], reservat: clauDelTreball = null, mapa = null, tabs = [], accions = null }) {
  // teoria: the results to show first, whole or as entries of the index. mapa: the exercise whose map the tab links to.
  // accions(plot): buttons under the plot.
  tancaEstudi();
  let grafic = null;    // the plot on screen: { api, visual, clau }
  let plot = null;      // what the tab «Gràfic» shows: { visual, clau, label }
  let llista = null;    // the box of the cards, once the tab «Teoria» has been opened
  let index = null;
  let revela = false;
  let reservat = clauDelTreball;
  let posaReservat = null;  // puts the row of the result under review in the index on screen, or takes it away
  const cartes = teoria.map((it) => ({ clau: it.id, node: cartaTeoria(it, teoria.length === 1) }));

  const teoriaTab = { id: "teoria", label: "Teoria", mount: (panel) => {
    llista = el("div", { class: "course" });
    index = el("div", {});
    panel.append(el("div", { class: "estudi-teoria" }, llista,
      mapa ? el("p", {}, el("a", { href: `#/teoria/mapa/${mapa}`, target: "_blank", text: "Què cal saber abans d'aquest exercici" })) : null, index));
    pintaCartes();
    pintaIndex();
    return () => { llista = index = posaReservat = null; };
  } };

  function graficTab(p) {
    return { id: "grafic", label: p.label, mount: (panel) => {
      const v = mountVisual(panel, { ...p.visual, compact: true, reveal: revela ? "ask" : "work", actions: accions?.(() => grafic.api) || [] });
      grafic = { api: v };
      return () => { v.destroy(); grafic = null; };
    } };
  }

  function pintaCartes() {
    llista?.replaceChildren(...cartes.map((c) => c.node));
  }

  async function pintaIndex() {
    // Every result of the topic: which one is of use here is for the student to find out.
    const on = index;
    if (!on) return;
    on.replaceChildren(carregant());
    let items;
    try {
      const t = (await getTeoria()).temes.find((x) => x.tema === tema);
      items = (t?.items || []).filter((it) => it.num != null);
    } catch (err) {
      if (on === index) on.replaceChildren(el("p", { class: "error-text", role: "alert", text: err.message }), boto("Torna-ho a provar", pintaIndex, "btn small"));
      return;
    }
    if (on !== index) return;
    const cerca = el("input", { type: "search", class: "field", placeholder: "Cerca un resultat", "aria-label": `Cerca un resultat del Tema ${tema}`, autocomplete: "off" });
    const cap = el("p", { class: "muted hidden", role: "status", text: "Cap resultat." });
    const files = items.map((it) => ({ id: it.id, row: resultatTeoria(it), clau: plana(`${it.etiqueta} ${it.nom || ""}`) }));
    const filtra = () => {
      const q = plana(cerca.value.trim());
      for (const { row, clau } of files) row.classList.toggle("hidden", !clau.includes(q));
      cap.classList.toggle("hidden", files.some(({ row, clau }) => row.isConnected && clau.includes(q)));
    };
    cerca.addEventListener("input", filtra);
    on.replaceChildren(el("details", { class: "estudi-index", ...(cartes.length ? {} : { open: "" }) },
      el("summary", { text: `Resultats del Tema ${tema}` }), cerca, cap, ...files.map((f) => f.row)));
    // Only its row comes and goes: the search and the open rows stay as the student left them.
    posaReservat = () => {
      const k = files.findIndex((f) => f.id === clauDelTreball);
      if (k < 0) return;
      const { row } = files[k];
      if (reservat) { row.open = false; row.remove(); }
      else if (!row.isConnected) (k ? files[k - 1].row : cap).after(row);
      filtra();
    };
    posaReservat();
  }

  const pestanyes = () => [plot ? graficTab(plot) : null, teoriaTab, ...tabs].filter(Boolean);
  if (visual) plot = { visual, clau: "", label: "Gràfic" };
  const dock = createDock({ host, tabs: pestanyes(), storageKey: "amplada-dock" });

  function pintaBotons() {
    const { tab } = estat;
    for (const b of host.querySelectorAll("[data-estudi]")) {
      b.setAttribute("aria-expanded", String(tab === b.dataset.estudi && (tab !== "grafic" || b.dataset.clau === plot?.clau)));
    }
  }
  const estat = { tab: null };
  const onDock = (e) => { estat.tab = e.detail.tab; pintaBotons(); };
  host.addEventListener("dockchange", onDock);

  function botoEstudi(id, text, { clau = "", abans = null, label = null } = {}) {
    // A button of the work that opens (and closes) a tab. `abans` runs first: it may choose what the tab shows.
    const b = el("button", { type: "button", class: "btn small", "data-estudi": id, "data-clau": clau, "aria-expanded": "false",
      ...(label ? { "aria-label": label } : {}), text });
    b.addEventListener("click", () => {
      if (b.getAttribute("aria-expanded") === "true") return dock.close();
      abans?.();
      dock.open(id);
    });
    return b;
  }

  return {
    dock,
    get reservat() { return reservat; },
    // The buttons of the bar of the work: on screen while the dock is closed (style.css); then its tabs take over.
    botons: () => [visual ? botoEstudi("grafic", "Visualitza") : null,
      botoEstudi("teoria", teoria.length ? `Teoria (${teoria.length})` : "Teoria"),
      ...tabs.map((t) => botoEstudi(t.id, t.label))].filter(Boolean),
    botoGrafic: (text, que) => botoEstudi("grafic", text, { clau: que.clau, label: que.nom, abans: () => {
      if (plot?.clau === que.clau) return;
      plot = que;
      dock.setTabs(pestanyes());
    } }),
    pintaBotons,
    treuGrafic() {
      // The plot was of work that is no longer on screen (another quiz).
      if (!plot) return;
      plot = null;
      dock.setTabs(pestanyes());
    },
    mostra(cites) {
      // Cited results go first and open; the others stay below, closed. The result under review does not open.
      const items = cites.filter((it) => it.id !== reservat);
      if (!items.length) return;
      const nous = items.map((it) => ({ clau: it.id, node: cartaTeoria(it, true) }));
      const claus = new Set(nous.map((c) => c.clau));
      const queden = cartes.filter((c) => !claus.has(c.clau));
      for (const c of queden) c.node.open = false;
      cartes.splice(0, cartes.length, ...nous, ...queden);
      pintaCartes();
      dock.open("teoria", { top: true });
    },
    acaba(si = true) {
      // The work is corrected: the plot may answer, and the result under review is one more of the notes.
      if (revela === si) return;
      revela = si;
      grafic?.api.set({ reveal: si ? "ask" : "work" });
      if (!clauDelTreball) return;
      reservat = si ? null : clauDelTreball;
      if (!si && cartes.some((c) => c.clau === reservat)) {
        cartes.splice(0, cartes.length, ...cartes.filter((c) => c.clau !== reservat));
        pintaCartes();
      }
      posaReservat?.();
      // The cards wait outside the page until the tab is opened.
      for (const node of [index, ...cartes.map((c) => c.node)]) if (node) relinkCitations(node);
    },
    destroy() {
      host.removeEventListener("dockchange", onDock);
      dock.destroy();
    },
  };
}

/* ---------- citations of the notes ---------- */

function cartaTeoria(it, open = false) {
  // A result as a card: whole if the server already sent it, or an entry of the index, read when it opens.
  if (it.enunciat != null) return theoryCard(it, open);
  const body = el("div", { class: "theory-body", "data-cites": it.tema });
  const d = el("details", { class: "theory-card" },
    el("summary", {}, el("span", { class: "theory-label", text: it.etiqueta }),
      it.nom ? math(el("span", { class: "theory-name", text: ` ${it.nom}` })) : null), body);
  llegeixEnObrir(d, body, it);
  d.open = open;
  return d;
}

// A citation opens its result beside the work. With Ctrl, the middle button or no JavaScript it is still a link to the PDF.
document.addEventListener("click", (e) => {
  const a = e.target.closest?.("a.cita");
  if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  const it = Object.values(cache.teoria?.byKey || {}).find((x) => x.id === a.dataset.id);
  if (!it) return;
  e.preventDefault();
  openTheory(it.etiqueta, [it]);
});
