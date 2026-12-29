"use strict";

/* The connections between the parts of the web. Three pieces, each with the same look on every page:

   repassa()       after a mistake: the result it breaks, and why
   iAra()          after finishing something: at most two ways on, each with its reason
   perPracticar()  under a result of the notes: what there is about it

   The server decides what there is to say (core/connections): it comes with the reply that corrects or closes something, so
   the page has nothing to show before time. What is already done in this tab only the page knows (acabat() in app.js), and
   it leaves it out. Shares el(), math() and theoryButton() with app.js, nomMapa() with mapa.js, ceDraftKey() with
   contraexemples.js, and
   entradaCitada(), linkCitations(), nomExercici() and llegeixUnCop() with cites.js. */

/* ---------- words ---------- */

const PASSOS = {
  errades: { nom: "Troba l'error", que: "busca els errors de la demostració" },
  afirmacions: { nom: "Cert o fals", que: "decideix quines variants en són certes" },
  ordena: { nom: "Ordena", que: "refés-ne la demostració" },
  contraexemples: { nom: "Contraexemple", que: "construeix una funció que n'ensenya els límits" },
  exercicis: { nom: "", que: "" },
};
const MOTIUS = {
  mateix_exercici: "Una resolució amb errors amagats: ara ja la pots jutjar.",
  fes_lo: "Ja n'has vist la resolució: ara fes-lo tu.",
  altra_part: "L'altra part del mateix resultat.",
  seguent: "El següent de la llista.",
  tema: "Per fer-ho servir en problemes.",
  fi_del_tema: "Has arribat al final de la llista: repassa tot el tema.",
};
const CAUSES = { ha_fallat: "Has ensopegat amb", es_recolza: "El pas on no has vist l'error es recolza en", mateix_resultat: "També és sobre" };
const COM_CONTRADIU = {
  reciproc: "L'afirmació en diu el recíproc.",
  hipotesi: "A l'afirmació li falta una hipòtesi.",
  massa: "L'afirmació en conclou massa.",
  quantificadors: "L'afirmació en canvia els quantificadors.",
  fora: "L'afirmació el porta on no val.",
};

function ambArticle(etiqueta) {
  // «Teorema 6 (Tema 5)» -> «el Teorema 6».
  const curta = etiqueta.replace(/ \(Tema \d+\)$/, "");
  return `${/^[OE]/.test(curta) ? "l'" : /^(Definició|Proposició|Nota)/.test(curta) ? "la " : "el "}${curta}`;
}

function motiuDelPas({ activitat, motiu, resultat }, it = null, anterior = null) {
  // `anterior`: the step above. The same cause is not said twice.
  if (!it) return MOTIUS[motiu];
  if (activitat === "ordena" && motiu === "altra_part") return MOTIUS.altra_part;
  if (activitat === "exercicis") return `Per fer servir ${ambArticle(it.etiqueta)} en un problema.`;
  // A definition has no limits to show: that it is the same one is reason enough.
  const que = activitat === "contraexemples" && it.tipus === "definicio" ? "" : PASSOS[activitat].que;
  if (que && anterior?.motiu === motiu && anterior.resultat === resultat) return `${que[0].toUpperCase()}${que.slice(1)}.`;
  return `${CAUSES[motiu]} ${ambArticle(it.etiqueta)}${que && `: ${que}`}.`;
}

function adrecaDe(activitat, id) {
  if (!EXERCICI.test(id)) return activitat === "errades" ? `#/errades/teoria/${id}` : `#/${activitat}/${id}`;
  return `#/${activitat}/tema-${id[1]}/${id}`;
}

function titolDelPas({ activitat, id, motiu, titol }, it) {
  if (motiu === "mateix_exercici") return "Troba l'error en aquest exercici";
  if (motiu === "fes_lo") return "Resol l'exercici amb el tutor";
  const tema = id.replace("tema-", "Tema ");
  if (activitat === "exercicis") return EXERCICI.test(id) ? nomExercici(id).curt : `Exercicis del ${tema}`;
  if (!it) return `${PASSOS[activitat].nom}: ${tema}`;
  return `${PASSOS[activitat].nom}: ${titol || nomMapa(it)}`;
}

/* ---------- what is done ---------- */

const PASSOS_MAX = 2;
function clauFeta(activitat, id) {
  // The mark of a finished work: of an exercise and of a challenge, the one that their pages keep.
  return { exercicis: id, contraexemples: ceDraftKey(id) }[activitat] || `${activitat}/${id}`;
}

function triaPassos(passos, fet) {
  // The first ones that are not done, each to a different activity: [{ activitat, id… }].
  const tria = new Map();
  for (const p of passos) if (!fet(p) && !tria.has(p.activitat)) tria.set(p.activitat, p);
  return [...tria.values()].slice(0, PASSOS_MAX);
}

function pasFet({ activitat, id }) {
  // Finished in this tab; and a challenge, also if its solution has been on screen.
  return acabat(clauFeta(activitat, id)) || (activitat === "contraexemples" && acabat(`resolt/${id}`));
}

/* ---------- the pieces ---------- */

function xipsTeoria(text, items, final = "") {
  // Results named in one line: with the look of a citation, and opened like one.
  if (!items?.length) return null;
  return el("div", { class: "xips" }, text ? el("span", { class: "xips-text", text }) : null,
    ...items.map((it) => theoryButton(it.etiqueta, it.nom || it.etiqueta, [it])),
    final ? math(el("span", { text: final })) : null);
}

const resultats = (ids) => ids.map(entradaCitada).filter(Boolean);

function repassa(id, per) {
  return xipsTeoria("Repassa:", resultats([id]), per);
}

function iAra(seguir, activitat, id) {
  // `activitat` and `id`: what has just been finished, that from now on is done.
  if (!seguir) return null;
  desaAcabat(clauFeta(activitat, id));
  for (const repte of seguir.resolts) desaAcabat(`resolt/${repte}`);
  const files = triaPassos(seguir.passos, pasFet).map((p) => ({ p, it: p.resultat && entradaCitada(p.resultat) })).filter(({ p, it }) => it || !p.resultat);
  if (!files.length) return null;
  return el("section", { class: "i-ara" }, el("h2", { text: "I ara?" }),
    el("ul", {}, ...files.map(({ p, it }, i) => el("li", {},
      math(el("a", { href: adrecaDe(p.activitat, p.id), text: titolDelPas(p, it) })),
      linkCitations(el("p", { text: motiuDelPas(p, it, files[i - 1]?.p) }), it?.tema)))));
}

function perPracticar(id, { exercicis = true } = {}) {
  // It fills up when the server answers, and takes no room if there is nothing. `exercicis`: not where they are listed below.
  const node = el("div", { class: "practica hidden" });
  llegeixUnCop(`/api/connexions/${id}`).then((r) => {
    const coses = [
      r.document && enllacPractica(adrecaDe("errades", id), "Troba l'error en la demostració"),
      r.questionari && enllacPractica(adrecaDe("afirmacions", id), "Cert o fals"),
      ...practicaPeces(r.demostracions, "ordena", "Ordena la demostració", (n) => `Ordena la demostració (${n})`),
      ...practicaPeces(r.reptes, "contraexemples", "1 contraexemple", (n) => `${n} contraexemples`),
      exercicis && r.exercicis.length && enllacPractica(`#/teoria/mapa/${id}`, r.exercicis.length === 1 ? "1 exercici" : `${r.exercicis.length} exercicis`),
    ].filter((x) => x && x.getAttribute("href") !== location.hash);  // not the page it is on
    if (!coses.length) return;
    node.append(el("div", { class: "xips" }, el("span", { class: "xips-text", text: "Per practicar-ho:" }), ...coses));
    node.classList.remove("hidden");
  }).catch(() => {});  // the result can be read without it
  return node;
}

function enllacPractica(href, text) {
  // From a work half done, in another tab.
  return math(el("a", { href, text, ...(document.body.classList.contains("workspace") ? { target: "_blank" } : {}) }));
}

function practicaPeces(totes, activitat, una, moltes) {
  // One, with its link. More, a button that shows their names in the line below. Not the one of the page it is on.
  const peces = totes.filter((p) => adrecaDe(activitat, p.id) !== location.hash);
  if (peces.length < 2) return peces.map((p) => enllacPractica(adrecaDe(activitat, p.id), una));
  const noms = el("ul", { class: "practica-noms hidden" }, ...peces.map((p) => el("li", {}, enllacPractica(adrecaDe(activitat, p.id), p.titol))));
  const boto = el("button", { type: "button", class: "link-btn", "aria-expanded": "false", text: moltes(peces.length) });
  boto.addEventListener("click", () => boto.setAttribute("aria-expanded", String(!noms.classList.toggle("hidden"))));
  return [boto, noms];
}
