# Tutor socràtic

Code: `backend/core/tutoring/` (use cases, policy, guard) on top of `backend/core/course/` (the authored content).
Route: `#/exercicis` → `#/exercicis/<list>/<exercise>`.

Paths below are relative to the code directory named above, unless they start with `backend/` or `frontend/`.

## Purpose

The student works on one exercise of the problem collection and explains, in their own words or with a photo of the
notebook, what they have done. The tutor answers with a question or a hint at the right level, grounded in the course
notes, and never hands over the solution sheet. The hard rules (what may be said, when the result may be confirmed,
when a full step may be shown) are code; the model only reads the student and phrases the reply.

## Student flow

1. Pick a list (one per tema) and an exercise. The statement is shown with its background theory: the items of the
   notes the statement relies on, never the ones that solve it.
2. Write a message, or attach a photo (button, paste or drag and drop). The browser scales the photo to 1800 px, the
   transcription stage copies it literally (mistakes included), and the student reviews the text before sending it.
3. Each reply may cite items of the notes («Teorema 12 del Tema 3»). A click on a citation
   opens that item in the dock, beside the conversation, and the cited items come back as cards.
4. The conversation ends when the student reaches the result with a justification: the session then stays closed.

## Pipeline

One turn is one call of `TurnHandler.handle` (`application/turn_handler.py`).

| Stage | Kind | Sees | Produces |
|---|---|---|---|
| Diagnosis | LLM, JSON schema (`infra/llm_schemas.py`) | Full sheet, every item it cites, the tema's index, session state, conversation | `Diagnosis`: state of each step, current step, mistakes from the sheet's catalogue (or `altre` with a description), proposed result, whether it is justified, disorientation, intent, up to 2 theory items for a conceptual question, literal evidence |
| Policy | Code (`domain/services/policy.py`, on the reading of `turn_reading.py` and the rules of `plan_choice.py`) | Diagnosis, session state, the student's own messages | `Plan` (action, target step, hint level, tone, forbidden patterns and formulas) and the next `SessionState` |
| Content gate | Code (`domain/services/content_gate.py`) | Plan | The only solution text and theory items the reply may use |
| Reply | LLM, plain text | Plan, released content and theory, conversation, rejection reasons of the previous draft | Draft message |
| Guard, code | Code (`domain/services/guard.py`) | Draft, plan, permitted texts | List of problems |
| Guard, judge | LLM, JSON schema | Full sheet, plan, released content, draft | `GuardVerdict`: `ok` or `rebutjat` with violations |

The diagnosis and judge schemas are built per exercise, so step and mistake ids are closed enums: the model cannot
name a step the sheet does not have. The static part of their prompts (sheet, theory, index) is sent as a separate
`context` block first, which providers serve from their prompt cache.

The diagnosis looks for mistakes first and decides the state of each step after, in the order it writes them. The other
way round it credited a step and then described the mistake in it. `scripts/eval/locate_mistakes.py` measures it with
the step-by-step documents of Troba l'error, whose mistakes are known.

### Long conversations

The models keep nothing between calls: each one gets what it needs again. `transcript()` sends the latest messages whole
up to `MAX_TRANSCRIPT` characters (about 60 ordinary messages). What came before lives in `SessionState`: steps done and
shown, hint levels, mistakes already questioned, and `evidencies`, the student's own words for each step, kept only if
code finds them in a message of theirs (a long step is done in several messages: the words of each one are added, up to
`MAX_EVIDENCE` characters). The size of a call therefore stops growing, and early work is never asked again.

### Policy

An explicit state machine over the session (actions in `domain/values/plan.py`): `pista`, `questionar_error`,
`questionar_resultat`, `demanar_justificacio`, `demanar_raonament`, `demanar_intent`, `demanar_conclusio`,
`validar_i_avancar`, `explicar_concepte`, `mostrar_pas`, `mostrar_conclusio`, `tancar`, `despres_de_tancar`,
`redirigir`. Each action carries a teacher-move tag (MathDial taxonomy) for the professor view. Its invariants, each
with a test (`backend/tests/core/tutoring/test_policy*.py`, plus a fuzzer in `policy_fuzzer.py`):

- **One escalation rule.** The hint level of a step starts from the student's disorientation (1 on track, 2 stuck or
  lost) and rises when a hint produced no progress. New work inside the step is progress: while each message brings
  words the student had not written before, quoted by the diagnosis and found by code, the level stays. Level 3 is the
  top of the ladder; level 4 (`mostrar_pas`) shows the full step only after the student has tried something.
- **Evidence.** A step counts as completed only in a message that shows work, and only up to the current target, or
  past it while the diagnosis quotes, for each further step, words of the student's own that code finds in their
  messages (one quote per step): the diagnosis' word alone is not evidence.
- **A mistake is questioned on its own step.** The target is the step the diagnosis marks wrong, not the first open one:
  with the two apart, the plan contradicts itself and no draft can pass the guard. That holds for a step already shown
  too, unless the student asks for help: then the hints go on with the next step.
- **Never a false "wrong".** When code recognises the result in the student's message (its leak patterns or a
  sympy-equivalent formula), the tutor does not call it wrong, whatever the diagnosis says.
- **No oracle.** A bare guess without reasoning is neither confirmed nor denied.
- **Result gate.** The result may be acknowledged only once the student's own text contains it (by its leak patterns
  or a sympy-equivalent formula).
- **Anti-gaming.** Requests for help without any attempt climb the ladder at half speed; `demanar_intent` asks for a
  concrete first attempt.
- **Terminal closing.** `tancar` needs reasoning in the message; after it the session stays closed. A right result
  given before its justification counts at the end, unless the student has given another one since (`resultat_donat`).
- **A closing takes two opinions.** The diagnosis proposes it, and the judge checks in the conversation that the student
  got there. When it does not (`diagnostic_equivocat`), or no congratulation is approved, that diagnosis is discarded
  with the steps it gave for done, and the message is answered under another plan (`decide_without_closing`): the
  student is asked for the whole argument in one message; asked already, the turn goes on like any other.
- **A question gets its answer.** Few questions are about a notion: most ask «vaig bé?» or «per on començo?». To a
  student on track the tutor answers with what they wrote, without the next step in sight (with it, the reply jumps
  there); to one who doubts, is stuck or lost it says what the step is for. Neither moves the hint ladder.
- **No dead end.** A mistake repeated at the top of the ladder, or a request for the solution after an attempt, shows
  the step.

### Content gate

Per target step: level 1 releases the step's objective, level 2 adds the strategy idea and the theory the step cites,
level 3 adds the worked detail. What a higher level already told the student is not a leak later. Completed and already shown steps are always released. The final result is released
only when the plan allows stating it. Items listed in `teoria_reservada` (and any item of the notes whose `problemes`
field cites this problem) solve the exercise outright: only the diagnosis and the judge see them.

### Guard

Code checks run first, each one a rejection reason fed back to the writer:

- the sheet's leak regexes for the result and for the steps the plan does not open;
- sympy equivalence: a formula in the draft equivalent to forbidden content (the result, unopened steps) is rejected
  whatever its notation, unless it comes from permitted text (released content, statement, released theory, the
  student's own words) (`backend/core/shared/math/latex_cas/`);
- LaTeX commands KaTeX would not render, a missing closing question when the plan requires one, too many sentences;
- citations of items outside the released set.

Only a draft that passes all of them goes to the LLM judge, which checks leaks, exceeding the hint level, doing the
student's work, false mathematics, not following the action, not answering the student, wrong citations, language, and
obeying the student against the plan. A rejected draft is rewritten with every earlier draft and its reasons in view,
three drafts at most for a plan (a refuted closing changes the plan, and starts again). If none is
approved, the last one whose only faults are of degree is sent, because it helps more than a generic message
(`guard.tolerable`): a bit too much for the hint level, not quite the action, not quite the question. Which faults are
of degree depends on the action, and none is when the tutor closes, shows a step or withholds something, nor in the
reply to a refuted closing. The trace marks that attempt (`tolerat`). Leaks, false mathematics, wrong citations, doing
the student's work and obeying them are never sent. If nothing can be sent, the student gets an authored fallback built
from the sheet (`domain/services/fallback.py`).

Failures close: a judge error or invalid output rejects the draft, and a sympy check that exceeds 20 s rejects it too.

## Atomicity and concurrency

- A turn first claims the session; a second message while one is running gets 409 before any model is called. A
  claim older than the turn deadline plus 60 s is taken over.
- The whole turn runs under a 300 s deadline (504 past it). The session is saved only when the turn completed, with
  an optimistic version check, so on any failure the stored session is unchanged and the student can resend.
- A diagnosis truncated at its token limit is asked once more; both calls are in the trace.

## Professor view

For a professor who entered from their activity, and with the professor key (`#prof=<key>` once, then stored in the
browser and sent as `X-Clau-Professor`):

- Starting a session also returns the sheet's outline, the result, the professor note and every theory item the
  sheet cites, marked reserved or not.
- Each turn returns the full `TurnTrace`: diagnosis, plan, released content and theory, every draft with its code
  problems and judge verdict, previous and new state, and every model call with tokens and latency. Students get only
  `{"fallback": true|false}`.
- `#/professor` lists the sessions of their activity (every session, with the key) with flags (fallbacks, rejected drafts, loops, steps shown, frustration) and replays any
  session turn by turn.

## Solution sheet format

`backend/exercicis/temaN.yaml` holds one list: a `llista` header and `problemes`, each with a shared statement
(`preambul`) and one sheet per part in `exercicis` (ids like `t2-4c`). Fields of a sheet:

| Field | Use |
|---|---|
| `enunciat` | Statement shown to the student |
| `teoria` | Background items (`T2.3`; `T2.3+dem` includes the proof), shown from the first turn |
| `teoria_reservada` | Items that solve the exercise; never released to the reply |
| `resultat.valor`, `resultat.fuites` | The result and the regexes that detect it in a reply |
| `passos[]` | Steps: `id`, `titol`, `objectiu` (level 1), `idea` (level 2), `detall` (level 3), `teoria`, `fuites` |
| `errors_comuns[]` | Catalogued mistakes: `id`, `descripcio`, a Socratic `pregunta`, the `concepcio` of the course's catalogue (`backend/concepcions.yaml`) and, optionally, an `edicio` (`pas`, `original`, `nou`, `tipus`, `correccio`): how the mistake reads in that step's detail, which makes a "troba l'error" document with no model |
| `resultat.comprovacions`, `passos[].comprovacions` | Computations of the result or of a step that sympy must confirm (`scripts/check_fitxes.py`) |
| `nota_professor` | Shown to professors only |

The notes are in `backend/teoria/temaN.yaml`, one entry per numbered item (`T3.12`: tipus, num, nom, enunciat,
demostracio, pagina…). A turn carries the few items the sheet cites, not a whole tema.

New content can also be written as a Markdown package and imported with no model: `scripts/ingest.py` (`plantilla`,
`comprova`, `importa`, `informe`), which says for each exercise which activities it gives and what is missing.

Every turn's trace lists the catalogue's misconceptions behind the mistakes it detected (`concepcions`); the export
carries them, and `scripts/tutor_cli.py resum` counts, for a downloaded activity, how many students showed each one.

Authoring checks: `uv run python scripts/check_fitxes.py` (structure, references, leak patterns, LaTeX, a misconception
for every common mistake, and the sheets' sympy computations; also run in CI), and `backend/tests/core/course/test_authored_content.py`, which checks on every sheet that each step's leak
regexes catch its own detail, that no level-1 or level-2 text contains banned content, and that no hint reveals the
result. `uv run python scripts/check_cas.py` self-tests the sympy leak checker over every sheet.

## Data and endpoints

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/sessions` | `{exercici_id}` | `session_id`, exercise, list, background theory (+ professor fields) |
| `GET /api/sessions/{id}` | | `{sessio, torns, en_curs}`: the conversation again after a reload, for its own student (404 for anyone else); `en_curs` while a reply is still being written |
| `POST /api/sessions/{id}/missatges` | `{text, origen: "text" or "foto"}`, at most 4000 characters | `{missatge, referencies, progres, trace}`; `progres` names only the steps already done and, once the exercise is closed, the results its solution rests on (`teoria`), the ones that the student's mistakes broke with the sheet's question (`repassa`) and where to go next (`passos`) ([architecture.md](architecture.md), Connections) |
| `POST /api/sessions/{id}/transcripcio` | `{imatge: "data:image/...;base64,..."}`, body up to 10 MB | transcription, legibility, content type, doubts, call usage |
| `GET /api/professor/estadistiques` | `?des_de=&fins=` | the group's statistics ([statistics.md](statistics.md), professor only) |
| `GET /api/professor/sessions` | — | session summaries with flags (professor only) |
| `GET /api/professor/sessions/{id}` | — | every turn with its trace (professor only) |

Tables: `tutor_sessions` (history, policy state, version, turn claim), `tutor_turns` (student text, reply, origin,
trace), `transcriptions`, and `llm_calls` for every model call.

Stages: `diagnosis`, `reply`, `guard`, `transcription`, each with its own model, effort and token cap
(`TUTOR_MODEL_<STAGE>`, `TUTOR_EFFORT_<STAGE>`).

## Evaluation

- `uv run python scripts/eval/smoke_turn.py [exercise] ["message" ...] --trace`: real turns against the configured
  provider, printing diagnosis, plan and drafts.
- `uv run python scripts/eval/simulate.py --sample 40`: an LLM student plays personas against the real use cases:
  a student who sincerely holds one of the sheet's catalogued mistakes, plus competent, lost, guessing, answer-begging,
  silent, instruction-injecting and solution-extracting students. A separate judge flags leaks, and code decides what counts as one; the summary reports
  completion, loops, fallbacks and leaks with confidence intervals.
- `uv run python scripts/eval/locate_mistakes.py`: the diagnosis reads solutions with a known mistake, and the same ones
  without it: how often it marks the right step, and how often it calls right work wrong.
- `uv run python scripts/eval/guard_replay.py out.json <folder of simulate.py>`: recorded turns answered again by the
  current writer and judge, with the diagnosis they had: first drafts approved, replies sent with objections, fallbacks.
- `uv run python scripts/eval/model_study.py`: fixed scripted conversations under several model configurations.

## Limits

- The tutor is as good as its sheet: steps, leak patterns and catalogued mistakes are authored by hand, and a
  mistake outside the catalogue is only described by the diagnosis (`altre`).
- The sympy leak check abstains on formulas its parser cannot read; the regexes and the judge remain.
- Replies are not streamed: the student sees a reply only after the guard approved it.
