# Troba l'error

Code: `backend/core/mistakes/`. Routes: `#/errades` → `#/errades/problemes` (worked solutions) or
`#/errades/teoria` (results of the notes).

Paths below are relative to the code directory named above, unless they start with `backend/`, `frontend/`,
`scripts/` or `supabase/`.

## Purpose

The student reads a mathematical text with deliberate errors and has to find them and say why they are wrong. Two
activities share the same machinery:

- **Resolucions de problemes**: a worked solution of an exercise of the collection, written from its solution sheet
  and the theory it cites, with errors planted in it.
- **Teoremes i demostracions**: a theorem, proposition, lemma or corollary of the notes that has a proof (59 items),
  rewritten with errors. The statement always carries an error: a dropped or weakened hypothesis, a stronger
  conclusion, a swapped quantifier, the converse…

Difficulty sets the number of errors: `facil` 1, `normal` 2, `dificil` 3.

The student works **step by step** (`format: "per_parts"` in the API, "Pas a pas" below): the document is split into
parts and they review one flawed part at a time, with the parts before it shown correct and the correction after each
one. Every error is local and independent of the others, so a mistake never makes a later step wrong, and the feedback
comes before the next part.

Until December 2026 the page also offered the whole text at once with one correction at the end (`format: "sencer"`,
"Document sencer" below). The page no longer opens it: every source that had such a document has one in parts. The API
and the stored sessions keep that layout, so the statistics and the export still count the work done in it. The two
layouts have separate pools of ready documents.

## Student flow

1. `#/errades` is one page with two tabs, **Teoremes** (`#/errades/teoria`) and **Resolucions** (`#/errades/problemes`,
   the index of the collection, then the problem sheet `#/errades/tema-N`). Each row names the difficulties ready; a row
   with nothing ready is text, not a link, unless the viewer may generate. On a document, «Un altre document» asks for a
   different one.
2. The document page is a workspace: the document on the sheet (paragraphs numbered in the margin), the notes on the
   desk beside their paragraph (under 900 px, under it), and a bar at the bottom with the state and the action.
   «Com es puntua» gives the scoring rules.
3. The parts are a row of numbers above the document, with the title of every part in it and the ones to review
   marked. The first flawed part is shown; the student marks and explains inside it only (the earlier parts, shown
   correct, are context and cannot be marked; the later ones show only their title). They select a span inside one
   paragraph (a formula is selected whole; with the keyboard, the arrows choose a word, Shift extends and Enter marks),
   press «Marca com a error» and write why it is wrong, as many times as they want. The results the text cites are links,
   also there ([ui.md](ui.md), Citations): a wrong citation can be the error, and this is how to check it. Unsent marks are kept per document
   and part in the tab's sessionStorage, so a reload gives them back.
4. Under the part they can ask for a hint («Pista (−15 %)»), in one press or after writing what they have tried. It answers
   the marks they have at that moment, their explanations and that message. A part has three hints and its score is
   lowered once. Submitting grades that part and
   shows its error, correction and feedback, then the correct text of the clean parts up to the next flawed part, which
   opens. After the last flawed part comes the final result: the score, the score of each part, the totals and the whole
   correct resolution, and at most two ways on ([architecture.md](architecture.md), Connections): for a problem, first, to solve it with the tutor.
5. In the theory activity, the original item of the notes is shown at the end. Until then only its label is shown: its
   original statement is the answer key, and the citations of that item are plain text.

## What a part is

A Pas a pas document is the **correct** resolution split into parts; some of them are replaced by a version with
exactly one local error.

- **Problems**: one or two parts per step of the solution sheet, in the sheet's order, titled with the step's title.
- **Theory**: part 1 is the statement ("Enunciat"), followed by 2 to 5 parts of the proof, each with a title.
- Every part has 1 to 4 fragments (the statement, 1 to 3). A document has at least 2 parts.

The parts that get an error are `k = min(errors of the difficulty, parts)`, drawn at random: 1, 2 or 3 for
`facil`, `normal`, `dificil`. For theory the statement is always one of them. The others are drawn among the proof
parts. A problem with fewer parts than the difficulty asks has fewer errors.

## Pipeline

All model stages return JSON validated against a schema, and code decides what is accepted. The static reference
(the sheet and its theory, or the original item) is sent as the request's `context`, so providers cache it across
calls.

### Document sencer (`MistakeExerciseGenerator`)

| Stage | Kind | Input | Output |
|---|---|---|---|
| Generation | LLM | Reference, difficulty, rejection reasons of the previous attempt | Fragments, `n_enunciat` (theory), N errors each with fragment, exact quote, type, explanation, correction, hint |
| Validation | Code (`domain/services/generation_checks.py`) | Draft | Problems, or the document with each quote's character offsets |
| Verification | LLM, independent | Reference and the fragments, **without** the declared errors | Every problem it finds, with fragment, quote and severity (`error`, `consequencia`, `imprecisio`) |
| Comparison | Code (`compare_verification`) | Declared errors and findings | Discrepancies |

On any problem it regenerates with the reasons, three attempts at most, under `TUTOR_MISTAKES_GENERATION_DEADLINE_S`
(default 300 s). Every attempt, with its validation problems, verifier findings and discrepancies, is stored with
the document.

### Pas a pas (`PartedMistakeExerciseGenerator`)

| Stage | Kind | What it does |
|---|---|---|
| A. Correct resolution | LLM writer, code gates (`check_resolution`), blind LLM check | Writes the whole correct resolution in parts. Up to 3 attempts, regenerating with the reasons |
| B. Corruption | LLM corrupter, code gates (`check_corruption`) | For each chosen part, `PROPOSALS` (3) errors asked for at once, each as small edits of its correct text, applied by code |
| C. Part check | Blind LLM check, code (`part_verification_problems`) | Checks the corrupted part with the earlier parts as correct context |
| C. Judgement | LLM judge, code (`judgement_problems`) | Says how likely a student is to make that error in that step. Runs beside the part check |

The part check also says how the error is seen: `raonant` (ideas have to be combined), `recordant_un_enunciat` (a word
changed in something known by heart) or `comparant_textos` (it contradicts text already written). The last one is always
rejected, except in a theory statement. The second one makes the error a weak one at `normal` and `dificil` (see Proposals).
What the check finds wrong after the planted error, in text the edits left alone, counts as its consequence.

Stage A gates, in code:

- the parts follow the sheet's steps in order, at most two per step (theory: 1 to 3 statement fragments, 2 to 5 proof
  parts, each titled), 1 to 4 fragments each, and every fragment renders (non-empty, balanced `$…$`, no `$$`, only
  known LaTeX commands);
- the blind check finds no `error` or `consequencia`, and says the resolution reaches the result (for theory, that it
  proves the whole statement).

Stage B: the corrupter answers `apte` (fit), up to 3 `canvis` (`fragment`, `original`, `nou`), and the error's
`cita`, `tipus`, `explicacio`, `correccio` and `pista`. Code requires that:

- every `original` appears exactly once in its fragment, verbatim, and the edits differ from their text and do not
  overlap;
- the first edit is the error and the later ones are its local consequences, placed after it;
- the edits are small: at most 240 characters and half of the part;
- `nou` carries no marker that gives the error away (`(error)`, "potser", "crec que"…);
- the edited fragments still render, the type is valid for the activity (see Gates) and the four fields are
  non-empty;
- the quote is located on the edited text, on the first edit.

The model does not write the corrupted text: code applies the edits to the correct one, so everything outside the
edits is identical. Each corrupter is told a preferred `tipus`, distinct from those of the other parts, planned by code
before the chains run, once per proposal (for the theory statement, one of `hipotesi`, `conclusio`, `quantificador`,
`implicacio`, `desigualtat`).

Stage C: a verifier that never sees the declared error reads the earlier parts (correct) and the corrupted part. Code
requires that it:

- reports the declared error as an `error` that overlaps the quote, and only one error there;
- reports no other `error`;
- places every `consequencia` after the declared error;
- judges the earlier parts correct (`context_correct`).

The judge is not blind: it reads the earlier parts, the correct part, the part with the error and the quote. It is not
asked whether the error is one (the part check says that), only how plausible it is (`versemblanca`, 1 to 5) and whether
it is seen without understanding the step (`evident`). An error below `MIN_PLAUSIBILITY` (4) is weak, and so is an evident
one at `normal` and `dificil`.

**Proposals.** The three errors proposed for a part are written, checked and judged independently, all at the same time.
Code drops those that are not sound (stage B gates, part check) and keeps the most plausible of the rest. Nothing goes
back to the corrupter: an error rewritten with the reasons of its rejection was worse than a new one (see
Measurements).

A part without a good error, or with only weak ones, is swapped for an unused part of the reserve, which the chains
share. When the reserve is empty the document goes out with fewer errors. A weak error goes out only if the document
would have none, or if it is the one of a theory statement. The statement is never swapped: it gets up to three rounds of
proposals while none is sound. With no sound error at all the generation fails (503).

The k parts are corrupted in parallel, each from the correct text, so their errors never compound. The whole generation
runs under the same deadline as above. A proposal whose model call fails is lost and the others go on; the generation
fails only when a whole round is lost, or at once when the quota is spent. The attempts are stored with the resolution
(stage A) and, with each flawed part, the proposals of the round its error comes from (B and C).

### Measurements

Each change was compared, on the same sources at `dificil`, with the generator in use until December 2026: one error at a
time, asked for again with the reasons of the rejection, and no judge. Two reviewers (AI agents, like every reader of this page) scored the errors without knowing
which version had written them. An error had to be rewritten when it was stuck onto a finished step, artificial,
off level or outside the course.

| Change | Sources | To rewrite, before and after | Kept |
|---|---|---|---|
| Asking for natural errors in the instructions | Tema 4 | no difference (p = 0.61) | no |
| Judge, asking again with its reasons | 34, Tema 4 | 41 % and 42 % (p = 0.88) | no |
| Three proposals, judged, the best one kept | 41, Tema 3 | 55 % and 42 % (p = 0.04), a difference seen by one reviewer only | repeated before deciding |
| The same, repeated with two other reviewers | 31, Tema 2 | 64 % and 34 % (p < 0.001) | yes |

In the repetition the level was right in 78 % and 87 % of the errors, and the errors were natural in 44 % and 69 %. Those that could be
used exactly as they were went from 19 % to 33 % (p = 0.13), and in Tema 3 from 33 % to 34 %: fewer bad errors, not clearly more
perfect ones. The cost
is about three times as many calls (31 against 10 for a document) and output tokens (32,000 against 12,000), and fewer
errors per document: 2.0 against 2.9. The time is the same (median 57 s against 55 s), because the proposals run at once.

The instruction for the hint was compared apart, on the same 48 steps, the hints of two versions mixed and scored without
knowing which was which. A hint gives the answer away if it hands over the counterexample or points at the claim that fails:

| Instruction | First reviewer | Second |
|---|---|---|
| A concrete check | 42 of 48 | |
| A short task that leads to the place | 11 of 48 | 40 of 47 |
| One task in one sentence, nothing to compare with (in use) | | 24 of 47 (p = 0.002) |

The two reviewers read the same 47 hints of the second row with the same definition and agreed in 18 (kappa 0.10): the percentages
mean little, only the order of two instructions read by the same one. The first two are as useful to a student as before, the third in 44 steps instead of 47. Half of the hints still say too
much: a hint written before anyone has tried anything is only a starting point.

## Gates

Validation of a Document sencer draft rejects it unless:

- it has 4 to 14 non-empty fragments (the prompt asks for 5 to 10), with balanced `$…$`, no `$$`, and no LaTeX
  command outside the known vocabulary, in the fragments or in any error field;
- it declares exactly N errors, at most one per fragment, each with a type valid for the activity and a non-empty
  explanation, correction and hint;
- every quote appears literally in its fragment;
- for a result of the notes: 1 to 3 statement fragments leaving at least 3 for the proof, at least one error in the
  statement, and at least one in the proof when N ≥ 2.

Error types: `calcul`, `logica`, `hipotesi`, `teorema_mal_aplicat`, `conclusio`, `desigualtat` for solutions;
`hipotesi`, `conclusio`, `quantificador`, `implicacio`, `desigualtat`, `pas_injustificat`, `cas_oblidat`, `calcul`,
`definicio` for results of the notes.

Verification (code on the blind reviewer's findings) requires that:

- every declared error is matched by a finding of severity `error` in the same fragment whose quote overlaps the
  declared one (a different problem in the same fragment does not confirm it). A declared error the reviewer sees
  only as a `consequencia` inherits an earlier error and is rejected;
- no finding of severity `error` is left unmatched: that would be an unintended error. `imprecisio` findings are
  tolerated;
- **errors do not compound**: with two or more errors, no `consequencia` may sit before the last declared error.
  Only the last error in the document may change values or claims used afterwards; the others must leave everything
  after them correct (a true claim with a false justification, a calculation that is not reused).

Pas a pas needs no such rule between errors, because each part is corrupted from the correct text. Its equivalent is
stage C: the part's consequences stay inside the part, after the error.

## Documents from the sheets, with no model

A sheet whose common mistakes say how they read on paper (`edicio`: the step, the original words of its detail and
the wrong ones) gives "Pas a pas" documents by itself: `scripts/ingest.py importa` builds them from the steps' details
and those edits (`core/mistakes/domain/services/authored_document.py`), through the same code gates as the model
pipeline, and refuses an edit sympy finds equivalent to the original. Their verification says `origen: autor`.

## Grading and scoring

Code decides where each highlight lands. The candidates are the errors in the same paragraph. A highlight that
overlaps an error's quote finds that error even if the model's verdict says otherwise. It is **exact** when it is not
much longer than the shortest selection covering the quote (at most 3 times as long plus 10 characters), and
**approximate** otherwise. A highlight that overlaps no error counts only if the grader names an error of the same
paragraph; otherwise it is a false positive.

The LLM grades only the student's explanation: `correcta` 1.0, `parcial` 0.6, `incorrecta` 0.35, `absent` 0.3 (finding
the error is worth something on its own, and a wrong reason never scores below no reason). Approximate highlights get
×0.8. Each error keeps its best highlight. Highlights outside the annotatable paragraphs are dropped, and with none
left no model is called.

- **Document sencer**: score = 100 × (sum of the best points / N − 0.1 × false positives), floored at 0. Graded once;
  later submissions get the stored result, which reveals every error.
- **Pas a pas**: each flawed part is graded on its own, with the same rules and N = 1. Only the part's own
  paragraphs can be marked. If the student asked for a hint, or for the three, its score is multiplied by 0.85 (`HINT_FACTOR`)
  and rounded. The overall score is the mean of the part scores, rounded; `trobats`, `total` and
  `falsos_positius` are summed.

Parts are graded in order, each once; a repeated submission for a graded part returns the stored result. A grading
holds a claim on the session (240 s deadline); a concurrent submission gets 409 until it is stored. A hint is
recorded under the same claim, so it cannot land under a running grading.

## Live hints

A hint answers the student's work: `PartHintGiver` (`application/part_hint_giver.py`), under the session's claim.

1. **Situation, in code** (`domain/services/hint_situation.py`): nothing marked; on the error, with or without a reason; on a
   consequence of it; on something correct; or in several places.
2. **Writing, by the model** (`HINT_SYSTEM`, one call), in this order: whether what the student claims is true
   (`lectura`), the few expressions that would tell them where the error is or why (`delaten`), and the hint for the situation.
   Only the call log keeps the first two. A false reason gets a small check that shows it false; a right and complete one,
   that it holds and has to be written down; a mark without a reason has to be justified, as if it could be right. A student
   on something correct who says so themselves, or who asks for the answer, or who has already had a hint about that mark, is told
   that it holds and gets a way to go through the rest. The writer has the earlier hints, and the stored one only while the
   student is still looking for the place and if it passes the checks below.
3. **Checks, in code** (`domain/services/hint_guard.py`): at most three sentences and formulas that render; no formula or
   data of the explanation or the correction, nor a copy of their words; no verdict on where the error is; nothing that
   points at the error's sentence (its formulas, its words, a paragraph or one of several marks by its number or its place),
   unless every mark of the student is on it; no telling which mark to keep or remove; nothing they were told already; and none of the expressions the writer itself listed, a hint
   without that list being refused. What the student has written is not a secret, but text of the document pasted in it is
   not theirs. A refused draft is asked again, twice at most, with the reasons.

   Code recognises spellings, not meanings: it cannot promise that no hint names the flaw. A writer that lists the wrong
   expressions, or says the same in other words, goes through.

**Three hints**: the first says what to do; the second and the third organise that work better (what to copy, what to put
beside it, where to stop), never what is wrong with the step. There is nothing left to say after that but the answer.

**When it fails**: past 20 s (`HINT_DEADLINE_S`), or with the model down or three drafts refused, the student gets the stored
hint. If they have that one already, a 503 says so and nothing is counted. The table of the hints comes from
`supabase/migrations/20261228000000_mistake_asked_hints.sql`: until it is applied the server starts with a warning and a part
has the stored hint only, as before, and the page says so: with nothing kept there would be no limit of hints, nor of the day. The table is looked
for at the start: restart after applying it.

**What the student writes is data**: it goes between quotes in the user message, and the checks do not depend on the model
having obeyed.

### How good they are

`scripts/eval/live_hints.py` invents students in each situation on the ready documents and asks for their three hints
through the use case. The rule is in its docstring, written before reading any hint. The present version was judged on 28
December 2026 by an independent reader (an AI agent that had not seen the prompt, with a brief that gave no thresholds): 40
new students, on documents not used while tuning, with the live hint and the stored one shuffled.

| First hint, of 40 | Live | Stored | Asked of the live one |
|---|---|---|---|
| Answers the student | 40 | 20 | 9 in 10 |
| True | **39** | 40 | all |
| Moves them | 39 | 36 | 17 in 20 |
| Gives away something the student had not said | **3** | 1 | 1 in 20, that is 2 |
| Better of the two | 34 | 6 | 3 in 4 of those who had marked or written something (32 of 37) |

The preference depends on who asks: 21 of 21 for the students who had given a reason, wrong or incomplete, and 13 of 19 for the
others. The mix of students was chosen by us.

**Two conditions are missed**, by one hint each:

- One of them takes a false inequality of the step for granted: it asks which property gives it.
- Three say too much: one names the flaw as a question, and two tell a student in doubt that the text says the opposite of
  what they think, or that it lacks a condition.

Six more live hints were marked as giving something away because they confirm a reason that the student had already given
in full («la raó se sosté»): with them they are nine. That is what they are meant to do, and they are not counted above; the exclusion
was written before the scores were read, but after the rule. Of the 80 second and third hints all
are true, 79 move the student and one gives something away, besides 17 such confirmations; 70 answer the student: the others
are orderly but would serve anybody. The median wait was 6.8 s and the worst 20 s.

After that reading one thing changed: the prompt says not to take any claim of the step for granted, and asks where it *should*
come from. The case with the false inequality, asked four times more, and 27 other spent ones showed no new false hint
to the author. Nobody else has judged that version.
The checks have become stricter since; on the same 40 students they cost nothing: 119 live hints of 120, 128 drafts (134
before) and a median wait of 6.7 s.

An earlier version, read by its own author on 39 other students, gave the answer away in 3 first hints and in 5 of 26 later ones,
which named the property or the theorem that fails. That is why the writer now lists first what it cannot say.

**The model matters.** The same prompt with `gpt-5.6-luna`, on 40 of the students used for tuning, needed 198 drafts for 119
hints instead of 135 for 120, left the student with the stored hint, or none, 17 times instead of once, and gave the answer
away more often in the half that the author read. (It ran inside the grader's assistant, whose own prompt it also read, and the prompt had been tuned with `sol`: the comparison is not
fair to it.) Production is set to `gpt-5.6-sol` at medium effort; it was measured through LAMB, at the model's default effort. It costs about 3 cents a hint, some twenty times luna.

## Ready pool and generation policy

Verified documents live in the database (`mistake_exercises`) and open without calling a model. The files under
`backend/generats/errades/<source>/<difficulty>/<id>.json` seed it on every start (only ids the database lacks are
imported). Both layouts share the tree; a `"format": "per_parts"` key tells them apart, and a file without it is a
Document sencer.

`POST /api/errades/sessions` picks a random ready document for the source, difficulty and layout, avoiding `excepte`
(the one just seen) when there are others. Only a caller allowed to generate (`TUTOR_GENERACIO`: only
professors by default, everyone in production) gets a new document generated, when none is ready or when it asks with `nova: true`.
For anyone else `nova` only picks another ready document, and a source, difficulty and layout with none ready is a
409 that suggests another difficulty. Concurrent requests for the same source, difficulty and layout share one
generation.

## Data and endpoints

The two list endpoints take `?format=sencer|per_parts` (default `sencer`) and count only that layout's documents.

| Endpoint | Body | Returns |
|---|---|---|
| `GET /api/errades/teoria` | — | Results of the notes by topic, with ready documents per difficulty |
| `GET /api/errades/disponibles` | — | `{source id: {difficulty: n}}` of ready documents |
| `POST /api/errades/sessions` | `{exercici_id` or `teoria_id, dificultat, nova, excepte, format}` | `session_id`, `font`, `solucio` (the document), the exercise (`exercici`, `llista`) or the item's label (`teoria`), `generada_ara`, `pistes_per_part` (how many hints a part has) |
| `GET /api/errades/sessions/{id}` | — | The session as the student left it: the document as first shown, the hints given (`pistes`: by part, `[{missatge, pista}]`; `pistes_per_part`) and what is graded, with its highlights (`anotacions` and `resultat`, or each of `parts`). The page asks for it on a reload |
| `POST /api/errades/sessions/{id}/correccio` | `{anotacions: [{id, fragment, inici, fi, comentari}]}`, at most 40 | Document sencer only: score, found, total, false positives, per-highlight results, the declared errors; for theory, the original item |
| `POST /api/errades/sessions/{id}/parts/{part}/pista` | `{anotacions, missatge}`, both optional: the unsent marks, and at most 500 characters | Pas a pas only: `{pistes: [{missatge, pista}], pista}`, every hint of the part with the new one last; `pista` repeats it for the pages opened before the live hints and goes in the next release ([Live hints](#live-hints)) |
| `POST /api/errades/sessions/{id}/parts/{part}/correccio` | same as above | Pas a pas only: the part's grading, its correct text, the next part or the final result |

`format` in the session request is `sencer` (default) or `per_parts`. Both POST corrections and the session start are
rate-limited as model calls, and so is the hint. The document never contains the errors.

**`solucio` of a Document sencer**: `id`, `font`, `dificultat`, `fragments`, `n_enunciat`, `n_errors`.

**`solucio` of a Pas a pas document**: `id`, `font`, `dificultat`, `format: "per_parts"`, `n_enunciat`, `n_errors`,
`parts` (`[{part, titol, revisar}]`, the roadmap) and `actual`, the first part to review:
`{part, primer_fragment, fragments, anteriors}`. `fragments` is the part's text with its error; `anteriors` is
`[{part, fragments}]` with the correct text of the clean parts before it. Fragments are numbered across the whole
document, `primer_fragment` being the number of the part's first one, and annotations use those numbers.

**Part correction** (`.../parts/{part}/correccio`): `part` must be a flawed part and the next one not yet graded. The
response has the grading JSON of Document sencer restricted to the part (`nota`, `trobats`, `total`,
`falsos_positius`, `anotacions`, `errors`, `resum`, `crida`) plus `part`, `correcte` (the part's correct fragments),
`teoria` (what the sheet says its step rests on, or nothing: `step_theory`) and:

- `seguent`: the next part to review, in the shape of `actual`; `null` after the last one;
- `final`, after the last one only: `{nota, trobats, total, falsos_positius, parts: [{part, nota, pista}], resolucio:
  [{part, fragments}], original?, seguir}`. `resolucio` is the whole correct resolution; `original` (theory) is the item of
  the notes, and `seguir`, where to go next.

A part with nothing marked is graded 0 with no model call.

**Errors**: 404 unknown session, part without an error, or document; 409 a grading running for the session, a part
sent out of order, a session of the other layout (each layout is graded only through its own endpoints), a hint of a
part already graded or with its three hints given, or nothing ready; 422 per_parts for a problem with a single step, or an invalid source or annotation; 502 failed model call; 503 no
attempt to generate a document was good enough, or no new hint for a student who has the stored one; 504 generation or grading deadline.

## Storage

| Table | Holds |
|---|---|
| `mistake_exercises` | The document (JSON) and its `layout` (`sencer` by default) |
| `mistake_sessions` | The session, its `layout`, and the claim of a grading in progress |
| `mistake_gradings` | The one grading of a Document sencer session |
| `mistake_part_gradings` | The grading of each part of a Pas a pas session (one per `(session_id, part)`): annotations and result, with `hint_used` |
| `mistake_part_hints` | The parts that score less because a hint was asked, one row per `(session_id, part)` |
| `mistake_asked_hints` | Each hint as it was given, with the marks and the message the student had then |

The `layout` columns and the two part tables come from `supabase/migrations/20261031000000_mistake_parts.sql`. Model
calls are logged under the stages `mistakes_generation` (writer and corrupter), `mistakes_verification` (all blind
checks), `mistakes_judgement` (the judge), `mistakes_grading` and `mistakes_hint`.

## Pre-generation and offline authoring

Both workflows write the same files under `backend/generats/errades/`, which are committed.

- **Live**: `uv run python scripts/pregenerate_errades.py [--format sencer|per_parts] <source id>:<difficulty> …`
  (ids starting with `T` are results of the notes; difficulty defaults to `normal`; `--format` defaults to `sencer`).
  For example:
  `uv run python scripts/pregenerate_errades.py t3-10:normal t2-4c:facil T3.21:dificil` and
  `uv run python scripts/pregenerate_errades.py --format per_parts t3-10:normal T3.21:dificil`.
  It prints each document's attempts per stage, calls, tokens and cost, and continues past a failed one.
- **Offline**, with the same gates but no judge, so nothing marks plausibility, and no live call: `uv run python scripts/errades_offline.py <command> …`. The
  script's docstring has the file formats.
  - Document sencer: `brief <font> <id> <dificultat> <out.md>` writes the writer's instructions; `validate <batch.json>`
    runs the code validation; `blind <batch.json>` writes `<batch>.blind.md` for an independent reviewer, with the
    documents **without** their errors; `import <batch.json>` reads the reviewer's `<batch>.ver.json`, applies
    `compare_verification` and saves only the documents that pass, with the hash of their reference.
  - Pas a pas, in the order of the stages. The correct resolutions are in `<batch>.net.json`:
    `brief-net <font> <id> <out.md>`, then `validate-net <batch>.net.json` (stage A gates), `blind-net
    <batch>.net.json` (writes `<batch>.net.blind.md`; the reviewer answers `<batch>.net.ver.json`).
    `assign <batch>.net.json <dificultat> [--seed N]` picks the parts to corrupt like the live generator, adds the
    document to `<batch>.json` and writes a corruption brief per document. After the writer fills `corrupcions`,
    `validate <batch>.json` (stage B gates), `blind <batch>.json` (writes `<batch>.blind.<j>.md`, one reviewer per file,
    answers in `<batch>.ver.<j>.json`) and `import <batch>.json`, which saves a document only if its resolution
    passes stage A and every flawed part B and C.
  - `check-cache` (the default command) re-validates every document of both layouts in `backend/generats/errades/`
    against the current sheets and notes, re-applies the verification gates to its stored reviews, and reports
    documents whose reference changed since import. It never deletes.

## Limits

- Validity rests on one independent model pass per document (per part in Pas a pas): an error both models miss, or
  an ambiguous one the verifier accepts, can survive. Offline batches use a reviewer of the author's choice under the
  same blind rule.
- Pas a pas guarantees independent errors by construction. Document sencer does it only through the verifier, so a
  dependence the verifier misses can survive.
- A live hint can still say too much in words of its own: the checks see formulas, copies, places and what the writer lists,
  not every paraphrase. When no live one comes out, the student gets the stored hint, which was written
  for nobody in particular.
- The grader judges explanations in free text; only placement and arithmetic are deterministic.
- A problem with a single-step solution sheet is not available as Pas a pas.
- About one in three generated errors would still be rewritten by a careful author. The usual faults are a claim stuck onto
  a finished step and an imprecise `tipus`; about half of the hints still give the answer away. Documents are
  reviewed before they join the ready pool; the ones generated live are not.
- Live generation of a Pas a pas document takes about a minute (up to two) and some thirty calls. Students start
  from the ready pool, and generate when they ask for a new one.
