# The tool with Atenea and LAMB

The tutor stays an application of its own. Atenea opens it (LTI), LAMB's assistants answer its calls to the models, and
the record of what students do stays here.

```
Atenea  ──LTI 1.1 launch──▶  the tutor  ──/v1/chat/completions──▶  LAMB assistants  ──▶  models
                             │  pedagogy, checks, sessions, record   prompts, models, usage
professor's program ◀──export┘
```

## The assistants

One assistant per system prompt, 23 in all, plus a general one. An assistant per kind of exercise would not do: between
the diagnosis and the reply of a turn, code decides what the tutor may say, and the guard must not see itself as the
author of the reply it checks. One per prompt also shows the usage of each step in LAMB, and lets each have its model.

| Assistants | What for | Model |
|---|---|---|
| `calcul_tutor_*` (4) | Diagnosis, reply, guard and photo of the Socratic tutor | `gpt-5.6-luna` |
| `calcul_errades_grading`, `calcul_afirmacions_grading`, `calcul_afirmacions_extraction` | Grading | `gpt-5.6-luna` |
| `calcul_errades_hint` | The hints of Troba l'error. A student waits for them, but it is the model they were measured with ([troba-l-error.md](troba-l-error.md#live-hints)) | `gpt-5.6-sol` |
| `calcul_errades_*` (12) | Writing, checking and judging Troba l'error, whole and step by step, exercises and theory | `gpt-5.6-sol` |
| `calcul_afirmacions_generation`, `_solver`, `_audit` | Writing and checking Cert o fals | `gpt-5.6-sol` |
| `calcul_general` | Any prompt no assistant holds: the tutor sends it as a system message | `gpt-5.6-sol` |

Each holds its system prompt, the template `{user_input}` and no retrieval (`no_rag`): the tutor already picks the
theory each exercise needs. What changes goes in the call: first the sheet, the theory and the JSON schema as a system
message, then the history and what the student wrote. The place matters: the provider's prompt cache is reused only up
to the last system message, and the same text in a user message is paid whole on every call. Nothing the student writes
goes in it.

The prompts live in this repository (`backend/core/*/infra/prompts.py`), not in LAMB. After changing one:

1. Sign in to LAMB in a browser and put `localStorage.userToken` in `LAMB_SESSION_TOKEN` (an API key cannot manage
   assistants; the token expires).
2. `uv run python scripts/lamb_assistants.py sync` creates or updates the assistants and prints `LAMB_ASSISTANTS`.
3. Put that line where the tutor runs.

`LAMB_ASSISTANTS` carries a fingerprint of each prompt. A prompt that has changed here and not there goes to the general
assistant, with a warning in the log: the student never meets an outdated prompt. Editing a prompt on LAMB's page is not
noticed by the tutor, only by `scripts/lamb_assistants.py check`.

## What LAMB does not pass on

LAMB forwards the messages and drops the rest of the request.

| Dropped | What the tutor does instead | What is lost |
|---|---|---|
| `response_format` (strict JSON schema) | The schema goes in the message; the answer is repaired where it has one reading only (undoubled backslashes, stray characters outside any string), checked against it, and otherwise asked for once more | The model now and then writes stray characters, such as a word in another alphabet before the last brace |
| `reasoning_effort` | Nothing: the model reasons at its default level | Slower answers: a turn takes about 15 s |
| `max_completion_tokens` | A time limit per call, 60 s for a student and 180 s for generation. A call that runs out of time is not made again | A runaway answer costs its tokens |

## Who puts what

| Piece | Here | LAMB | University |
|---|---|---|---|
| Entrance, identity, roles | [access.md](access.md) | | Registers the tool in Atenea |
| Pedagogy, prompts, checks, content | Yes | | Professors review the content |
| Models | The prompts, and which model each needs | Assistants, key, list of models, usage | The models themselves |
| Record and its export | [export.md](export.md) | Not checked | |
| Hosting of the tutor | To decide | | |
| Data protection | [data-protection.md](data-protection.md) | Reviews it with the university | Decides |

## Setting it up

1. Deploy the tutor over https ([deploy.md](deploy.md)) and set `PUBLIC_BASE_URL`, `LTI_CONSUMER_KEY`, `LTI_SECRET`.
2. Add it to Atenea as an external tool ([access.md](access.md#configuration)), in a test course first.
3. Create the assistants as above and set `LLM_PROVIDER=lamb`, `LAMB_BASE_URL`, `LAMB_API_KEY` and `LAMB_ASSISTANTS`.
4. Run `uv run python scripts/lamb_assistants.py check`, then `scripts/eval/smoke_turn.py` for a real turn and
   `scripts/eval/simulate.py --config lamb --alumne lamb --jutge lamb` for simulated students.
5. Set `TUTOR_ACCES=lti` once the launch works, so nobody practises anonymously.

## Joint test

| What | How | Expected |
|---|---|---|
| A student's launch from Atenea | Open the activity | The tool opens with the activity's name |
| A professor's, and a non-editing teacher's (Moodle 4.5 sends `Instructor` to both) | The same | *Professorat* appears |
| The assistants hold these prompts | `scripts/lamb_assistants.py check` | It prints `LAMB_ASSISTANTS` |
| A spent quota of an assistant | A tiny quota in LAMB, then a turn of the tutor | "S'ha esgotat la quota…", at once, and the turn can be resent later |
| A revoked key | Revoke it in LAMB | "El servei del model no està disponible…" |
| A class at once | Thirty students in one activity | No 429 of the tutor's own; time per turn |
| The record | `scripts/tutor_cli.py exporta` | The sessions of that activity only |

## Open questions

For LAMB:

1. Could `/v1/chat/completions` pass on `response_format`, `reasoning_effort` and `max_completion_tokens`? It would remove
   the three workarounds above.
2. An account of the service, instead of a person's, to own the assistants and the key. Keys last 365 days at most when
   they have an end date.
3. Limits per student: LAMB sees one key for everyone. The tutor limits requests per minute, not tokens per student.
4. LTI 1.1 as here, or 1.3?
5. An API that manages assistants with the API key, and versions of an assistant: today `sync` needs a browser session,
   and an update is live at once for whoever is in the middle of a conversation.
6. A cache point the caller can choose (or `prompt_cache_key`), to reuse the conversation too and not only the sheet.

For the university:

7. Where does the tutor run?
8. The points under *Not decided* in [data-protection.md](data-protection.md#not-decided).

For the authors:

9. The licence. LAMB and its tool template are GPL-3.0, and ask derived tools to be so too if they are ever to be merged
   into LAMB. No code of theirs is used here, so nothing forces it.
