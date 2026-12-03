# The tool with Atenea and LAMB

The tutor stays an application of its own. Atenea opens it (LTI), LAMB gives it access to the models (its LLM access, a
LiteLLM proxy), and the record of what students do stays here.

```
Atenea  ──LTI 1.1 launch──▶  the tutor  ──OpenAI-compatible calls──▶  LiteLLM proxy  ──▶  models
                             │  pedagogy, checks, sessions, record       keys, models, limits (LAMB)
professor's program ◀──export┘
```

LAMB's assistants are not used: they would replace the stages of the tutor, and take neither images nor JSON schemas.

## Who puts what

| Piece | Here | LAMB | University |
|---|---|---|---|
| Entrance, identity, roles | [access.md](access.md) | | Registers the tool in Atenea |
| Pedagogy, prompts, checks, content | Yes | | Professors review the content |
| Models | The names to use per stage | Proxy, key, list of models, limits | The models themselves |
| Record and its export | [export.md](export.md) | Short-lived logs of the proxy | |
| Hosting of the tutor | To decide | | |
| Data protection | [data-protection.md](data-protection.md) | Reviews it with the university | Decides |

## Setting it up

1. Deploy the tutor over https ([deploy.md](deploy.md)) and set `PUBLIC_BASE_URL`, `LTI_CONSUMER_KEY`, `LTI_SECRET`.
2. Add it to Atenea as an external tool ([access.md](access.md#configuration)), in a test course first.
3. Set `LLM_PROVIDER=litellm`, `LITELLM_BASE_URL`, `LITELLM_API_KEY`, and `TUTOR_MODEL` (or one model per stage).
4. Run `uv run python scripts/check_provider.py`, then `scripts/eval/simulate.py` to see how good those models are.
5. Set `TUTOR_ACCES=lti` once the launch works, so nobody practises anonymously.

## Joint test

| What | How | Expected |
|---|---|---|
| A student's launch from Atenea | Open the activity | The tool opens with the activity's name |
| A professor's, and a non-editing teacher's (Moodle 4.5 sends `Instructor` to both) | The same | *Professorat* appears |
| Every kind of call on each model | `scripts/check_provider.py` | All `OK` |
| A spent time slot, a spent allowance, a spent pool | A key with a tiny limit, then a turn of the tutor | "S'ha esgotat la quota…", at once, and the turn can be resent later |
| A blocked key | Block it in LAMB | "El servei del model no està disponible…" |
| A class at once | Thirty students in one activity | No 429 of the tutor's own; time per turn |
| The record | `scripts/tutor_cli.py exporta` | The sessions of that activity only |

## Open questions

For LAMB:

1. **Keys.** LAMB issues keys per student and activity only, from its own LTI page, shown once. A tool on a server has no
   way to get one. One key for the whole tool would put every student under one time slot and one pool. Proposed: one key
   per activity, issued to the tool by the server, plus an end-user code in each call (the tutor sends none today).
2. The proxy's callback that words refusals in tokens loses LiteLLM's `type: budget_exceeded` (it arrives as
   `auth_error`). Could it be kept?
3. Which models are there, which read images, which take a strict JSON schema, and how many calls at once?
4. LTI 1.1 as here, or 1.3?

For the university:

5. Where does the tutor run?
6. The points under *Not decided* in [data-protection.md](data-protection.md#not-decided).

For the authors:

7. The licence. LAMB and its tool template are GPL-3.0, and ask derived tools to be so too if they are ever to be merged
   into LAMB. No code of theirs is used here, so nothing forces it.
