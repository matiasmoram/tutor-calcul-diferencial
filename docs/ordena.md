# Ordena la demostració

Code: `backend/core/proofs/`. Content: `backend/demostracions/tema*.yaml`. Page: `frontend/ordena.js`. Route: `#/ordena`.

## Purpose

The student rebuilds a proof of the notes from its lines, shuffled and with two that do not belong. The point is what
each line uses, not the order in which the notes happen to print it: every order in which each line follows from the
earlier ones is right. **No model is called and nothing is stored**: the order is marked in code.

## Student flow

1. Pick a proof (`#/ordena`, grouped by tema). The page shows the statement, an empty proof and the lines to choose
   from, and says how many of them are extra.
2. A press on a line adds it at the end. «Insereix una línia abans» (+) on a line of the proof opens a place before
   it, and the next line chosen goes there. Each line can also be moved up or down, or taken out. With a mouse the
   lines can be dragged. Moves are announced to screen readers and the focus follows the line.
3. «Comprova» marks what there is, finished or not. Only the first line that fails gets a note.
4. Once in order: two questions («Per què funciona?»), and the invitation to write the proof on paper, with a link to
   its page in the notes.

The draft and the «Ordenada» mark stay in the browser tab, and a new entry from the platform clears them.

## Marking

`domain/services/marking.py` reads the lines from the top and stops at the first that does not hold:

| `resultat` | Meaning | What the student reads |
|---|---|---|
| `completa` | Every line of the proof, each after the ones it uses | the questions |
| `incompleta` | No line fails, but some are missing | how many are missing |
| `falsa` | The line does not belong | the question written for that line |
| `salt` | The line uses one that is not there yet | the name of what it uses, and where that comes from, as a question |
| `parts` | A part starts before the other one is finished | that the parts are mixed |

The note names what is missing («que $f(x_{n_k})\to s$»), never the line that gives it.

The page never receives which lines are wrong, nor the dependencies. A line travels under a digest of its text, and
the lines are sent sorted by digest, so neither the id nor the position tells anything. The order is the same for
everyone and between visits. «Comprova» does tell: whoever sends the lines one at a time finds the wrong ones in a few
requests. Nothing is graded, so nothing prevents it.

## Authoring a proof

An entry of `demostracions:` in the file of its tema:

| Field | Content |
|---|---|
| `id`, `teoria`, `titol` | kebab-case id, item of the notes (`T6.13`), title |
| `enunciat`, `avis` | the statement; optionally a notice, for notation or for how the parts go |
| `linies` | `id`, `text`, `cal` and, if the proof has parts, `part`. In the order of the notes |
| `cal` | the lines it uses: `<id>: <name of what it takes from that line>`, read after «Aquesta línia fa servir això, que encara no tens:» |
| `falses` | `id`, `text`, `pregunta` and optionally `concepcio`, an id of the misconception catalogue |
| `preguntes` | `text`, `opcions`, `bona` (position from 0) and `ajuda`, shown after a wrong answer |

A dependency too many rejects a right order, and one too few accepts a wrong one. So:

- **A line depends on another only if it uses an object the other introduces or a fact the other proves.** That the
  notes print it earlier is not a reason. Dependencies are direct: what a line needs through another is not repeated.
- **What the statement gives is not a line of its own.** It would reject whoever takes it for granted. It goes inside
  the line that uses it.
- **The lines that check the hypotheses of a theorem go before the line that applies it.**
- **A wrong line is false, or does not follow from the reason it gives**, whatever lines come before it. A line that is
  true but useless is not a wrong line.
- **Two parts that fix the same letter carry `part`**, and cannot be mixed. Either can go first.
- Before each proof, a comment says what changes from the notes and argues the dependencies that could be disputed.

The server does not start if an id is repeated, a line uses one that is not above it, or an item of the notes or a
misconception does not exist. `tests/core/proofs/test_authored_orders.py` goes through every order of the proofs of up
to 8 lines, and checks invariants on the longer ones.

## Endpoints

| Endpoint | Body | Returns |
|---|---|---|
| `GET /api/ordena` | — | the proofs, with the number of lines and the item of the notes |
| `GET /api/ordena/{id}` | — | statement, notice and lines, `{id, text}` |
| `POST /api/ordena/{id}/comprova` | `{ordre: [<line>, …]}`, 1 to 50 | `resultat`, `posicio` (from 0), `avis`; `preguntes` and `seguir` (where to go next, [architecture.md](architecture.md), Connections) once complete |
| `POST /api/ordena/{id}/preguntes/{num}` | `{opcio}` | `correcta`, `ajuda` |

The two `POST` count towards the limit of requests per minute of each client, which only bounds the load. An unknown line is a 422 that asks to load
the page again: the text has changed since it was opened.
