// The text of the course for the Node tests: read from the YAML as it is written, with no parser (there is no dependency).
import fs from "node:fs";

const arrel = new URL("../../backend/", import.meta.url);
const llegeix = (cami) => fs.readFileSync(new URL(cami, arrel), "utf8");
const TEMES = [1, 2, 3, 4, 5, 6];

// What looks like a citation and leads nowhere, and why.
export const AVISOS = [
  [/^resultat 76 del resum/, "the notes cite here the wrong line of the summary (docs/graf.md)"],
  [/^Exemple 1:/, "an example numbered inside its own item (T1.x5)"],
  [/^Proposició 10 amb els papers/, "T2.10, in a step of t3-5 no student reads: correcting the sheet would void the review of its document"],
];

/** What GET /api/teoria and GET /api/llistes give, only with what an index of citations needs. */
export function indexDelCurs() {
  const temes = TEMES.map((tema) => ({
    tema,
    items: [...llegeix(`teoria/tema${tema}.yaml`).matchAll(/^ {2}- id: "?(T[\w.]+)"?\s+tipus: (\w+)\s+(?:num: (\d+))?/gm)]
      .map(([, id, tipus, num]) => ({ id, tema, tipus, num: num ? Number(num) : null })),
  }));
  const resultats = llegeix("graf/nocions.yaml").split(/^resultats:/m)[1].split(/^grups:/m)[0];
  const conegudes = llegeix("graf/nocions.yaml").split("# ---- Coneixement previ")[1].split("# Resultats")[0];
  const patrons = (l) => [...l.matchAll(/'((?:[^']|'')*)'/g)].map((m) => m[1].replaceAll("''", "'"));
  const noms = [
    ...[...resultats.matchAll(/\{item: (T[\w.]+), text: \[(.*)\](?:, des_de: ([\w.]+))?(, fins: [\w.]+)?\}/g)]
      .filter((m) => !m[4]).map(([, id, text, desDe]) => ({ id, text: patrons(text), des_de: desDe ?? null })),
    ...[...conegudes.matchAll(/^ {2}text: \[(.*)\]/gm)].map(([, text]) => ({ id: null, text: patrons(text), des_de: null })),
  ];
  const llistes = TEMES.map((tema) => ({
    tema, id: `tema-${tema}`, exercicis: [...llegeix(`exercicis/tema${tema}.yaml`).matchAll(/^ {2}- id: (t\d-\w+)/gm)].map((m) => m[1]),
  }));
  return [{ temes, noms }, llistes];
}

const REFERENCIES = /^[\s"[]*T[\d.x]+(\+dem)?["\],\s]*(T[\d.x]+[,\]\s]*)*$/;

function* blocs(text) {
  // A YAML file, one field at a time: a formula left open in one does not swallow the next. No references nor comments.
  yield* text.replace(/^# .*$/gm, "").split(/^\s*(?:- )?[\w-]+:(?= |$)|^\s*- (?=T\d)/m).filter((b) => !REFERENCIES.test(b));
}

function* cadenes(valor) {
  // Not the record of the verification: nobody reads it on a page.
  if (typeof valor === "string") yield valor;
  else if (valor && typeof valor === "object") for (const [k, v] of Object.entries(valor)) if (k !== "verificacio") yield* cadenes(v);
}

/** Every text of the course, with the topic its citations are of: { fitxer, tema, text }. */
export function* contingut() {
  for (const tema of TEMES) {
    for (const carpeta of ["teoria", "exercicis"]) {
      for (const text of blocs(llegeix(`${carpeta}/tema${tema}.yaml`))) yield { fitxer: `${carpeta}/tema${tema}`, tema, text };
    }
  }
  for (const nom of fs.readdirSync(new URL("demostracions/", arrel))) {
    for (const text of blocs(llegeix(`demostracions/${nom}`))) yield { fitxer: nom, tema: Number(/\d/.exec(nom)[0]), text };
  }
  for (const repte of llegeix("contraexemples/reptes.yaml").split(/^- id: /m).slice(1)) {
    const tema = Number(/^ {2}tema: (\d)/m.exec(repte)[1]);
    for (const text of blocs(repte)) yield { fitxer: `reptes/${repte.split("\n")[0]}`, tema, text };
  }
  for (const nom of fs.readdirSync(new URL("generats/", arrel), { recursive: true }).filter((n) => n.endsWith(".json"))) {
    const fitxer = nom.replaceAll("\\", "/");
    const tema = Number(/\/(?:[Tt]|tema-)(\d)/.exec(fitxer)[1]);
    for (const text of cadenes(JSON.parse(llegeix(`generats/${fitxer}`)))) if (!REFERENCIES.test(text)) yield { fitxer, tema, text };
  }
}
