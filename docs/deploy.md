# Deploy and operations

One Docker container (FastAPI and the static frontend) and its database: a SQLite file on a disk of the server. The
service that runs today is on Render (`render.yaml`) with Postgres on Supabase, until there is a server to move it to.
Everything the app produces (sessions, tutor turns, gradings, generated documents and quizzes, photo transcriptions, the
log of every model call) lives in the database. The course content (sheets, notes, challenges) and the PDFs ship in the
image.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) for local development (it installs Python 3.13).
- Docker with Compose 2.24 or later for the production-like stack (it reads `.env` only if the file exists).
- An API key for the model provider.

## Local development

```
uv sync
cp .env.example .env      # set OPENAI_API_KEY
uv run poe run            # http://127.0.0.1:8000
```

- The database is SQLite at `data/tutor.db`, created on first start and migrated on the next ones. Delete the file to
  start over.
- `.env.example` sets `TUTOR_DEMO=1`: solutions, traces, the model setup and `/docs` are visible to everyone. Local use
  only.
- Tasks: `uv run poe check` (all of the below but `format` and `schema`), `lint`, `format`, `types`, `test`, `schema`.
- CI (`.github/workflows/ci.yml`) needs no secrets. It runs lint and types, `scripts/check_fitxes.py` and
  `scripts/db.py schema --check`, the test suite on SQLite, every migration applied in order to an empty Postgres 17
  and compared with the code (`scripts/db.py check-migrations`), the storage tests again on Postgres 17, and a smoke
  test with 512 MB: the image starts on Postgres, its data is copied to SQLite, and it starts again on that.

## Production-like stack

```
docker compose up --build   # http://localhost:8000
```

- The app runs from the production image, with its SQLite database on the volume `data` and demo mode off.
- The professor key is `prof-local` unless `TUTOR_CLAU_PROFESSOR` is set: open `http://localhost:8000/#prof=prof-local`
  once and the browser keeps the key.
- API keys come from `.env` when it exists. `DATABASE_URL` and `TUTOR_DEMO` from `docker-compose.yml` win over
  `.env`.
- `docker compose down` keeps the data; `docker compose down -v` deletes it.

## A server of one's own, with SQLite

What the university's server needs: Docker, a public https address, and a local disk.

`deploy/upc/` has these steps ready as a compose file with Caddy for https; [migration-upc.md](migration-upc.md) moves the
record from Supabase and the models to LAMB, in order, with the way back.

1. Build the image, or copy it there: `docker build -t tutor-calcul .`
2. Write the settings in a file only its owner reads (`chmod 600 tutor.env`): `DATABASE_URL=sqlite:////data/tutor.db`,
   `TUTOR_CLAU_PROFESSOR`, `LLM_PROVIDER` with that provider's settings ([below](#configuration-reference)), and for
   Atenea `PUBLIC_BASE_URL`, `LTI_CONSUMER_KEY`, `LTI_SECRET` and `TUTOR_ACCES=lti` ([access.md](access.md)).
3. To bring the record from Supabase, do it [now](#moving-the-record-from-supabase), before the first start.
4. Start it: `docker run -d --name tutor --restart unless-stopped --env-file tutor.env -p 127.0.0.1:8000:8000 -v
   tutor-data:/data tutor-calcul`. Then put https in front ([below](#behind-a-reverse-proxy)).

- **The disk.** `/data` must be a volume: without one the database dies with the container. It must be a local disk, not
  a network folder, where SQLite's locks are not reliable. A host folder instead of a named volume must belong to user 1000.
- **One container.** Two on the same file would each have their own rate limits and import. A new version means stopping
  the old one first: some seconds without service.
- **Migrations** run on start, all or none, after a copy of the database (`tutor.db.v<version>.bak` beside it). To go back
  to an earlier version of the code, put that copy back as below.
- **Copies.** `scripts/db.py backup` copies the database with the server running, checks the copy, and keeps the latest 14
  (`--keep N`). Take the copies to another machine too: on the same disk they do not survive the disk. In the server's
  crontab, for instance:

  ```
  0 4 * * * docker exec tutor python scripts/db.py backup /data/copies && docker cp tutor:/data/copies/. /srv/tutor-copies
  ```

  Never copy `tutor.db` by hand while the server runs: the latest changes are in `tutor.db-wal`.
- **Putting a copy back.** In a container, so that the file belongs to the server's user:

  ```
  docker stop tutor
  docker run --rm -v tutor-data:/data tutor-calcul sh -c \
    'rm -f /data/tutor.db-wal /data/tutor.db-shm && cp /data/copies/<copy>.db /data/tutor.db'
  docker start tutor
  ```

### Moving the record from Supabase

1. Stop the service on Render, so nothing is written meanwhile.
2. With a volume no server has used yet (a start already loads the prepared exercises into it), `SOURCE_DATABASE_URL`
   (Supabase's URI) and `DATABASE_URL` in `tutor.env`: `docker run --rm --env-file tutor.env -v tutor-data:/data
   tutor-calcul python scripts/db.py copy-from`. It copies every row or none, refuses a database that already has some,
   and prints the rows of each table. It only reads from Supabase.
3. Remove `SOURCE_DATABASE_URL` from the file and start the container. Keep Supabase until the new service has been
   checked.

## Render

`render.yaml` is a Blueprint for one Docker web service.

1. Render → New → Blueprint, and pick the repository. Render reads `render.yaml` and builds the `Dockerfile`.
2. It asks once for the secrets (`sync: false`):
   - `OPENAI_API_KEY`;
   - `DATABASE_URL` (see Supabase below);
   - `TUTOR_CLAU_PROFESSOR`. Generate it with `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`.
     It is not `generateValue`, because Render's base64 values may contain `+`, which arrives as a space in
     `#prof=<key>` (a fragment: it never reaches the server's log).
3. Fixed in `render.yaml`: `LLM_PROVIDER=openai`, the per-stage models and efforts, `TUTOR_GENERACIO=tothom` and
   `TUTOR_DEMO=0`. Production uses a small model for the tutor stages, the photo transcription and the two gradings;
   generation and verification keep the larger provider defaults (`backend/core/shared/llm/infra/stage_configs.py`).
   Never set `TUTOR_DEMO=1` or a global `TUTOR_MODEL` in production: the first publishes solutions and the model
   setup, the second also overrides the generation and verification stages. A Blueprint sync adds and updates the
   variables it declares but does not delete others, so remove a stale one in the dashboard.

Behaviour of the service:

- **Region** Frankfurt, the same as the database. It is fixed at creation: changing it means a new service.
- **Deploys** happen only after the CI checks on `main` pass (`autoDeployTrigger: checksPass`). The `buildFilter`
  skips pushes that touch only documentation or tests.
- **Health check** `/health`. It answers once start-up (course, database, seeding) has finished.
- **One worker.** The rate limiter, the uses in progress of the daily limits, the generation single-flights and the start-up import of pre-generated content
  live in process memory and assume one process. Scale with a bigger instance, or move them out before adding
  workers.
- **Start-up guard.** In production (`TUTOR_PRODUCCIO=1`, which the image sets, or `RENDER`, which Render sets), the
  server refuses to start if the provider key,
  `DATABASE_URL` or `TUTOR_CLAU_PROFESSOR` is missing, or if `TUTOR_DEMO=1`. It logs one line with the effective
  configuration (provider, model per stage, database host, demo, professor key set or not, generation policy, daily limits),
  never a secret.
- `LLM_PROVIDER` defaults to `openai`. `GET /api/config` returns the provider and models only with the professor key
  (and in demo mode); everyone else gets only their permissions.
- **Client addresses.** The rate limits key on the rightmost `X-Forwarded-For` hop, the one Render's proxy appends.
  The image trusts forwarded headers only from private ranges (`FORWARDED_ALLOW_IPS`). Never set it to `*`: a client
  could then choose its own address and bypass the limit. Behind a CDN, add its ranges.
- The image runs as an unprivileged user, and uvicorn is PID 1, so `SIGTERM` runs the shutdown hooks.

## Models through LAMB

With `LLM_PROVIDER=lamb` LAMB's assistants answer every model call: [lamb.md](lamb.md). On Render, in `render.yaml`, set
`LLM_PROVIDER` and `LAMB_BASE_URL`, declare `LAMB_API_KEY` and `LAMB_ASSISTANTS` with `sync: false`, and enter those two in
the dashboard **before** deploying: without them the start is refused. `TUTOR_MODEL*` and `TUTOR_EFFORT*` do nothing.

## Models through a LiteLLM proxy

With `LLM_PROVIDER=litellm` every model call goes to a LiteLLM proxy, such as the one behind LAMB's LLM access. The
proxy holds the provider keys, the list of models and the usage limits; the tutor only needs the proxy's URL, a key and
the names of the models it may use.

| Variable | Value |
|---|---|
| `LITELLM_BASE_URL` | The proxy's OpenAI-compatible URL, ending in `/v1` |
| `LITELLM_API_KEY` | The key the proxy issued for the tutor; it stays on the server |
| `TUTOR_MODEL`, `TUTOR_MODEL_<STAGE>` | Names from the proxy's model list. `TUTOR_MODEL_TRANSCRIPTION` needs a model that reads images |
| `TUTOR_EFFORT_<STAGE>` | Only for models that take `reasoning_effort`: nothing is sent otherwise |

On Render, `render.yaml` fixes `LLM_PROVIDER=openai` and, for six stages, a model and an effort of OpenAI's. Those
variables win over `TUTOR_MODEL`, and a Blueprint sync writes them again, so editing the dashboard is not enough: change
`LLM_PROVIDER` there and **remove every `TUTOR_MODEL_<STAGE>` and `TUTOR_EFFORT_<STAGE>`** from the file and from the
dashboard (a sync does not delete variables).

`uv run python scripts/check_provider.py` asks each configured model for every kind of call its stages make (strict
JSON schema, plain text with LaTeX, image) and reports what works. Run it first with a new proxy, key or model.

- **Retries** of the providers are the proxy's. The tutor asks it once more when the connection breaks, and gives up
  connecting after 5 seconds.
- **Usage limits.** A call refused because a token budget is spent (HTTP 429, error `type` `budget_exceeded`, or
  `auth_error` when a proxy callback rewords the refusal) is not a busy model. The student reads that the activity's
  quota is spent, the proxy's own text goes to the server log, and nothing of the turn is stored, so they can resend it
  later. A 429 of any other type is a busy model.
- **A refused or blocked key** (401) is a 503 for the student.
- **Size of a budget.** Measured on one run of each activity with Gemini models behind the proxy: a tutor turn takes
  about 10,000 tokens, a photo 3,000, a correction of Troba l'error 3,500 and one of Cert o fals 17,000.

## Behind a reverse proxy

On a server of one's own, in front of the app: https, a read timeout of at least 310 s (a turn may take 300 s), bodies
up to 10 MB (photos), the client address in `X-Forwarded-For`, and a clock kept right by NTP (launches older than five
minutes are refused).

## Supabase

1. Create a project in an EU region (Frankfurt, as the web service).
2. Create the schema: `supabase db push` with the CLI linked to the project, or run the files of
   `supabase/migrations/` in order in the SQL editor. Every table has row level security enabled with no policies, and
   the public roles (`anon`, `authenticated`) have no grants: the public API keys can read nothing, only the server,
   connecting as the owner, can.
3. `DATABASE_URL` is the **transaction pooler** URI (port 6543), as Supabase shows it. A `postgresql://` URL is
   accepted as is. URL-encode special characters in the password (`@ : / #`). The engine disables prepared
   statements, which the transaction pooler does not support.
4. Nothing needs loading by hand. The course is read from the YAML in the image on every start, and the pre-generated
   documents (both layouts of Troba l'error) and quizzes are imported on start when the database lacks them. `uv run
   python scripts/db.py import-generats` and `stats` do the same from a workstation. The "Pas a pas" layout needs
   the migration `20261031000000_mistake_parts.sql` (the `layout` columns and the part tables) applied first.

### Schema changes

Migrations are append-only. Change the SQLModel records, run `uv run poe schema`, and add a new
`supabase/migrations/<timestamp>_<what>.sql` (see [architecture.md](architecture.md#persistence-and-schema-changes)).
**Apply each migration to Supabase before merging**: the free Render plan has no pre-deploy command, so the new code
would otherwise start against the old schema. It refuses to: the start names every table and column the database lacks,
and the previous version goes on serving. Columns the code does not know are no problem, so a migration always goes first.
The one table the server starts without is `mistake_asked_hints` ([troba-l-error.md](troba-l-error.md#live-hints)).

## Configuration reference

`.env.example` lists every variable with its default.

| Variable | Default | What |
|---|---|---|
| `LLM_PROVIDER` | `openai` | `openai`, `lamb`, `anthropic`, `gemini`, `openrouter` or `litellm` |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` / `OPENROUTER_API_KEY` / `LITELLM_API_KEY` | — | Only the chosen provider's key is needed |
| `LAMB_BASE_URL`, `LAMB_API_KEY`, `LAMB_ASSISTANTS` | — | `lamb` only, all three ([lamb.md](lamb.md)) |
| `LITELLM_BASE_URL` | — | `litellm` only: the proxy's OpenAI-compatible URL, ending in `/v1`. Its model names go in `TUTOR_MODEL` / `TUTOR_MODEL_<STAGE>`; no effort is sent unless `TUTOR_EFFORT_<STAGE>` is set |
| `TUTOR_MODEL_<STAGE>`, `TUTOR_EFFORT_<STAGE>` | per provider | Model and effort of one stage |
| `TUTOR_MODEL` | — | One model for every stage, generation included; leave unset in production |
| `DATABASE_URL` | SQLite `data/tutor.db` | Required in production |
| `TUTOR_CLAU_PROFESSOR` | — | Professor key; required in production. Unset and no demo: nobody sees solutions |
| `TUTOR_PRODUCCIO` | `1` in the image, `0` elsewhere | `1`: refuse to start with a missing or unsafe setting. On Render it is always on |
| `LTI_PREVIOUS_SECRET` | — | The secret before `LTI_SECRET`, while it is being changed ([access.md](access.md#changing-the-secret)) |
| `LTI_CONSUMER_KEY`, `LTI_SECRET`, `PUBLIC_BASE_URL` | — | LTI 1.1 launches from a learning platform, all three or none ([access.md](access.md)) |
| `TUTOR_DEMO` | `0` | `1` shows solutions, traces, model setup and `/docs` to everyone; local only |
| `TUTOR_ACCES` | `obert` | Who may open a practice session: `obert`, or `lti` (only from a learning platform) |
| `TUTOR_GENERACIO` | `professor` | Who may start a live generation: `professor` or `tothom` |
| `TUTOR_MODEL_REQUESTS_PER_MINUTE` | 20 | Per client, on the endpoints that call a model |
| `TUTOR_MODEL_REQUESTS_PER_MINUTE_GLOBAL` | 150 | All clients together, on the same endpoints |
| `TUTOR_GENERATIONS_PER_DAY` | — (no limit) | Exercises each student may generate in a day ([access.md](access.md#how-much-a-student-may-use-in-a-day)) |
| `TUTOR_ANSWERS_PER_DAY` | — (no limit) | Turns, photos, gradings and live hints of each student in a day. Whoever does not enter from a platform shares one allowance |
| `TUTOR_QUIZ_GENERATION_DEADLINE_S` | 420 | Deadline of one quiz generation |
| `TUTOR_MISTAKES_GENERATION_DEADLINE_S` | 300 | Deadline of one "Troba l'error" generation |
| `TUTOR_LOG_PROMPTS` | `0` | `1` also stores full prompts in `llm_calls` (large) |
| `TUTOR_SYMPY_WORKERS` | 1 | sympy worker processes; one fits a 512 MB instance |
| `TUTOR_SYMPY_WORKER_MEMORY_MB` | 256 | Address-space cap per worker, POSIX only; `0` = none |
| `TUTOR_SYMPY_WARM_CACHE` | `0` | `1` decides every authored counterexample at start-up (minutes of CPU on a small instance) |
| `FORWARDED_ALLOW_IPS` | private ranges (image) | Proxies whose `X-Forwarded-For` uvicorn trusts |

## Logs and data

- Every model call: table `llm_calls` (stage, model, tokens, cached tokens, latency, outcome, error, raw response).
- Every tutor turn: table `tutor_turns` (student message, reply, origin, full trace). Professors browse them at
  `#/professor`.
- Inspect with the Supabase table or SQL editor, or `uv run python scripts/db.py stats` for row counts.
- Backups: `scripts/db.py backup` on SQLite ([above](#a-server-of-ones-own-with-sqlite)); on Postgres, Supabase's backups
  (paid plans) or `pg_dump "$DATABASE_URL"`.

## Free-tier limits

- Never set a SQLite `DATABASE_URL` on Render's free plan: it has no disk, and every deploy or pause would delete the data.
- The Render free instance (512 MB, one instance) sleeps when idle; the first request after a pause waits for a cold
  start.
- A Supabase free project pauses after a period of inactivity and must be resumed from its dashboard.
- Live generation takes minutes per document or quiz. Keep the ready pool stocked with the pre-generation scripts, so
  that students are never the ones waiting.
