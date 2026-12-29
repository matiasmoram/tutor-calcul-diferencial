# The knowledge graph of the course

Code: `backend/core/course/` (`domain/entities/knowledge_graph.py`, `domain/services/graph_builder.py`, `practice.py`,
`course_map.py`). Data: `backend/graf/`. Page: `frontend/mapa.js` and its
drawing `frontend/mapa-dibuix.js`. Route: `#/teoria/mapa`.

## What it is

A directed graph read from the course's own text. An edge goes **from what needs to what is needed**: Weierstrass →
compact set. The nodes are the items of the notes, the exercises, their steps and the misconceptions of the catalogue.
Every edge keeps the words it comes from and gives its reason in one line («la demostració cita «Lema 28»»).

The layers are never mixed, and any question can leave one out:

| Layer | Says | Comes from | Edges |
|---|---|---|---|
| `cita` | the text cites another item, by number or by its proper name | code | 392 |
| `usa` | the text uses a notion that an item introduces | code, with the vocabulary in `backend/graf/nocions.yaml` | 4274 |
| `fitxa` | what the solution sheet declares: theory of each step, background theory, item it proves, misconceptions | the sheets | 2408 |
| `proposada` | a proof uses a result without naming it | a model, confirmed by a second blind call | 57 |

7131 edges join 1498 nodes: 222 of the 232 items, the 333 exercises, 911 of the 999 steps and the 32 misconceptions. Each
edge also says which part of the text it is in: statement, proof, objective of a step, or the rest of the step.

Exercises are leaves: nothing in the notes rests on a sheet.

## Rebuilding it

```bash
uv run python scripts/build_graph.py            # writes backend/graf/graf.json
uv run python scripts/build_graph.py --report   # the same, and the lists below
uv run python scripts/propose_graph_edges.py    # the proposed layer: real model calls, only when the proofs change
```

`graf.json` is generated: do not edit it. After changing `backend/teoria/`, `backend/exercicis/` or a file of
`backend/graf/`, rebuild it; a test fails if it is stale. A notion that is found where it does not belong is corrected in
`nocions.yaml`, which explains its own format. Its `resultats` also tell the pages which names to link (`noms` in
`GET /api/teoria`, read by `frontend/cites.js`). A proposal that is wrong moves from `propostes:` to `descartades:` in
`propostes.yaml`, and is not proposed again.

## Checks

The tests of `backend/tests/core/course/` hold these on the shipped graph:

- **No cycles** among the items, with or without the proposed layer.
- **Direction**: more than 95 % of the edges between items point to an earlier item.
- **Reach**: every theorem and proposition of topics 2 to 6 leads back to the distance or the open sets of topic 1.
- **Forward citations** in proofs are exactly the six explained below. A new one is a wrong citation or a proof that moved.

Ten items have no edge (T1.x2, T2.2, T2.16, T3.x7, T4.x2, T5.x2, T5.x4, T5.x7, T5.x9, T6.x3): links between sections and
two examples.

### Precision

`usa` was reviewed by hand on random samples. On the first, 127 of 130 edges were right (97.7 %, 95 % interval
93.4–99.2); the three errors were corrected in the vocabulary. On a fresh sample of 120 one was wrong and two doubtful:
between 97.5 % (92.9–99.1) and 99.2 % (95.4–99.9).

What it misses has only been measured indirectly. Where a sheet declares, for a step, a definition of the vocabulary
(530 cases), the text of the step names it in 491 (93 %). The rest are mostly formulas and synonyms («les parcials»), or a
notion the step uses without saying so. Of the 673 results the sheets declare, the text names 240: **a result that is
used silently is not in `cita` or `usa`**.

The proposed layer had 60 proposals confirmed by the second call; reading them all removed three. No professor has
reviewed them, and the page says «Proposta sense revisar».

## What it shows about the notes

To be checked by a professor. The first four were compared with the PDF.

- The proof of Teorema 26 (Tema 1) cites «Lema 28» for "a compact set is closed", which is Lema 27.
- The proof of Proposició 4 (Tema 4) cites result 76 for the mean value theorem. 76 is the chain rule; it is 79.
- The proof of Teorema 20 (Tema 4) says «Com en el teorema 20», itself. It should be 18.
- Teorema 24 (Tema 2) cites part (b) of Proposició 21, whose parts are (i) and (ii).
- Proposició 8 (Tema 2) cites part (c) of Proposició 7; the conditions with letters are in Definició 6.
- Proofs that cite a later item: Teorema 26 (Tema 1) uses Lemes 28, 29 and 30, placed after it. Proposició 18 (Tema 2)
  uses Proposició 20, and says it is not proved yet. Proposició 28 (Tema 2) uses the mean value theorem of Tema 3, in one
  variable. Teorema 13 (Tema 4) cites Observació 14, which is part of its proof.
- Words used before they are defined: *fitada* (Exemple 8 and Proposició 21, defined in 33, Tema 1), *contínua*
  (Proposició 10, defined in 14, Tema 2), *entorn* (Teorema 26 of Tema 1, defined in 6 of Tema 2).
- The class $\mathcal{C}^r$ is defined twice (T3.31 and T5.3), and $\mathcal{C}^1$ too (T3.20 and T3.31).
- 46 of the 146 definitions and results are cited by no sheet; among them the rank theorems (T4.18, T4.20, T4.21),
  equivalent distances (T2.39, T2.40) and the equivalence of the definitions of a manifold (T6.4).

`--report` prints the 38 edges to a later item, the unused items and the coverage of each topic.

## The page

`#/teoria/mapa` is the whole course in one drawing. Each topic is a line, read from left to right as the notes are: a full
mark for a proved result, a hollow one for a definition, a tick for the rest (examples, remarks, links between sections). A
mark is as big as the number of items that rest on it. It is found from the home page, from Teoria and from each of its
results.

- **At rest** it draws only the citations between marks, 52 of the 889 pairs, and names the marks that fit, the most used first.
- **With a result chosen** (`#/teoria/mapa/T2.23`) its arcs appear, blue to what it rests on and black to where it is used,
  dashed if only a proposal says so. The chain further away stays lit without arcs, and everything else is dimmed. The notes
  beside the drawing say the same in words: the text of the result, each neighbour with the reason that puts it there, what
  is further away, folded, and the exercises where one has to know it.
- **With an exercise** (`#/teoria/mapa/t2-15a`) it lights what to know before it. The tutor links to it from its Teoria tab.
- Passing the mouse or moving with the arrows shows the same for a moment; a click, a tap or Enter chooses; Esc goes back.
- The marks are smaller than a finger: a tap takes the nearest one, and the same results are in a list under the drawing, by
  topic, with links of the usual size. The search finds results and exercises.

The layout is computed in the browser from the notes and the width alone (`disposaMapa`), so it never moves between visits.
`GET /api/mapa` gives the pairs of the notes, each in its surest layer, and no exercise. `GET /api/mapa/{id}` gives the
reasons.

When the tutor closes an exercise, its last reply names what the solution rests on, with links to the map.

The theory of a step names its strategy. For an exercise the student sees what the statement names, the background theory of
the sheet and the definitions behind them. The theory of its steps is there only if the statement or that background names
it, and the item it proves never is, nor the exercise on the page of that item (`CourseMap`, with tests).

## Which notion a step practises

`PracticeMap.notions_of(id)` gives the coarse notions of a step, an exercise or an item, for a student model that has to
gather evidence. They are the 31 sections of the notes with the three widest ones split (`grups:` in `nocions.yaml`): 35.
It takes the theory the sheet declares for the step and, only when there is none, what its title and objective name.

| | Sheet only | With the graph |
|---|---|---|
| Steps with a notion, of 999 | 774 | 859 |
| Steps in the largest notion | 142 (31 sections) | 104 |

Of about 103 pairs added by the graph and read by hand, three were wrong and eight weak. 26 notions gather ten steps or
more. The 140 steps left are mostly calculation, with no notion of the course to give.

## Does it help? What was measured

### Circular arguments: no

An argument is circular if it cites a result that depends on the one being proved. The graph was asked for exactly that:

| Where | Citations | Alarms | True |
|---|---|---|---|
| Proofs of the notes | 49 | 0 | – |
| Troba l'error, proofs with planted mistakes | 124 | 0 | – |
| Troba l'error, exercises that prove an item | 8 | 0 | – |
| Cert o fals, solutions | 81 | 5 | 0 |

The baseline, "it cites something later in the notes", gives 54 alarms, none true. The three circular mistakes planted
in Troba l'error (T2.29, T3.18, T6.19) are circular in what they assume, without citing anything, and the graph catches
none. Citing itself is a cheaper check, and it did find one real case: Teorema 20 of Tema 4, above. In 1314 recorded student turns nobody cites a result in an exercise that proves one. This stays with the model that
verifies the proofs.

### Giving the tutor the definition the student is missing: not shown

The 73 recorded turns with the action `explicar_concepte` were replayed with the same diagnosis; only the theory given to
the writer changed. A model that did not know which was which compared the replies, in both orders.

| Theory added | Passes the guard at the first draft, run 1 | run 2 |
|---|---|---|
| none (today) | 70 % | 74 % |
| two definitions found one step back in the graph | 84 % | 75 % |
| two definitions that the student names (no graph) | – | 78 % |
| two definitions at random | – | 77 % |

| Preferred reply, by turn | Better | Worse | Tie | p (sign test) |
|---|---|---|---|---|
| Graph against today, run 1 | 42 | 20 | 11 | 0.007 |
| Graph against today, run 2 | 35 | 25 | 13 | 0.25 |
| Graph against random definitions | 31 | 26 | 16 | 0.60 |
| Graph against the student's words | 31 | 28 | 14 | 0.79 |
| The student's words against today | 38 | 25 | 10 | 0.13 |

The first run looked like a clear gain and the second did not repeat it. Two random definitions do about as well, so
whatever is gained cannot be put down to the graph. A blind reading of 24 pairs of run 1 gave 13 for the graph, 8 against
and 3 ties. The turns are all of Tema 6 and of simulated students. **The tutor has not been changed.**

### Other uses

- **Gaps in the practice material: yes.** Of the notions that the 126 statements of Cert o fals touched, half of the
  mentions were of Tema 6, and four sections had none (2.1, 2.7, 2.7.1 and 4.3). It costs nothing and says what to write
  next: the quizzes about T2.4, T2.33, T2.36 and T4.18 were written for those sections, and 15 more for Temes 1 to 5.
- **Choosing the next exercise: promising, not proved.** The first five exercises of a topic, in the order of the
  collection, touch 27 % of its notions; the first part of five problems 43 %, five at random 56 % and five chosen by what
  they add 94 %. The last figure is what the rule optimises, so it only shows that there is room. Whether a student
  learns more needs students.
- **The notion behind a repeated misconception: not needed.** The graph gives the expected section («Regla de la cadena i
  jacobianes» → 3.2), but the catalogue has 32 entries and a professor can write that column by hand. The general ones
  («Afirmar sense justificar») have no notion.
- **Distractors for Ordena: not tried.** Its proofs already have a graph of lines, finer than this one.

### How to draw it

Four layouts were drawn with the real data before choosing:

| Layout | What it shows | Why not |
|---|---|---|
| **A line per topic**, in the order of the notes | where a result is, what is around it, how topics lean on earlier ones | chosen |
| Topics as columns, height by depth in the graph | «rests on» read literally, from the definitions up | up to seven marks share a cell, names collide with marks; the depth (0 to 14) depends on single words of the vocabulary |
| Topics as rows, depth from left to right | the same, sideways | the same, and half the sheet is empty |
| A circle with chords | every name fits | the names are read tilted, the place of a mark says nothing, and it does not fit a phone |

A force layout, what [03cathycho/knowledge-graph](https://github.com/03cathycho/knowledge-graph) (MIT) suggests for its 882
concepts through an external viewer, shows clusters and little else: where a mark falls means nothing. From that project comes
the idea that each edge keeps its reason; no code or data was used. People asked to find paths in a drawn network fail often
from 50 nodes on if it is dense, and 100 if it is not ([Yoghourdjian et al., 2020](https://arxiv.org/abs/2008.07944)). That is
why the arcs appear by choosing. The users of Obsidian say the same of its global graph: they use the local one, and they
complain that the marks move at each visit.

### Where else a student could meet it

- **On closing an exercise**: built. What the solution rests on, taken from its sheet, with links to the map, folded under
  the ways on.
- **What there is to practise a result**: built, in the notes of the map, in Teoria and in the dock (`perPracticar`).
- **The next exercise by the notions it adds**: not built. The order is still not proved (above), and on the page it would
  reveal what the exercise needs.
- **What a student already knows, painted on the map**: not built. It needs the student model, and a mark painted on weak
  evidence would mislead.
- **The map inside the tutor's dock**: no. The dock is narrow and the drawing would show the way to the solution; the link to
  what to know before is enough.
- **A path to study a theorem from the definitions**: no. The chain behind the inverse function theorem has 50 items;
  read in order, it is the notes again.

## In short

It earns its place in the map of the theory, in `notions_of` for a student model, and as a check of the notes and of the
coverage of the material. It does not in the tutor's replies nor in the detection of circular arguments.

Not done: a review by a professor of the vocabulary, the proposals and the finds; a direct measure of what `usa` misses;
and any measure with real students.
