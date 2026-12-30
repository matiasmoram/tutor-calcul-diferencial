# Moving the tutor to a UPC server, with SQLite and LAMB

Today the tutor runs on Render (free plan), keeps its record in Supabase (Postgres) and calls OpenAI. The goal is one
small UPC server with the tutor and its SQLite file on a local disk, models through LAMB's assistants, and Atenea
pointing to it. The two moves are independent:

- **Models to LAMB** can be done first, on Render, with four variables ([below](#models-to-lamb-on-render-before-the-server)).
- **Record to SQLite** needs the server: Render's free plan has no disk.

Everything for the server is in `deploy/upc/`: `compose.yaml` (the tutor and Caddy for https), `Caddyfile`,
`tutor.env.example` (the tutor's settings) and `.env.example` (the address, for compose).

## Checked on 2026-12-30

On a workstation, with the code of `main`:

- The server in production mode (`TUTOR_PRODUCCIO=1`, LTI and `TUTOR_ACCES=lti`) on a new SQLite file and
  `LLM_PROVIDER=lamb`: it migrated the file, imported 846 Troba l'error documents and 35 quizzes, and started with no
  warning. `/api/config` with the professor key reports `provider: lamb` for every stage.
- Two real tutor turns through LAMB (`scripts/eval/smoke_turn.py`): valid diagnosis, reply and guard, theory cited.
- `scripts/db.py backup` with the server running, and `copy-from` from that file into a new one: the same row counts.
  A second `copy-from` into it is refused.
- `docker compose config` accepts `deploy/upc/compose.yaml`.

Not checked yet: the bundle on a real host (no Docker engine on the workstation that day), Caddy getting a certificate,
a copy from the real Supabase (it needs its URI), and the assistants in LAMB holding today's prompts (it needs a
browser session, see step 2).

## What to ask the faculty for

- A small machine, virtual is fine: 2 CPUs, 4 GB of memory, 20 GB of **local** disk (not a network folder: SQLite's
  locks are not reliable there), with Docker and the compose plugin.
- An address of its own (for instance `tutor.fme.upc.edu`) pointing to it, reachable from outside the UPC: students
  work from home and Atenea sends them there.
- Ports 80 and 443 open from the internet, so Caddy can get the certificate. If the faculty puts its own proxy in front
  instead, drop the `caddy` service, publish `127.0.0.1:8000:8000`, and give them the proxy's needs
  ([deploy.md](deploy.md#behind-a-reverse-proxy)): a read timeout of at least 310 s, bodies up to 10 MB, the client's
  address in `X-Forwarded-For` (and the proxy's address in `FORWARDED_ALLOW_IPS` if it is not a private one).
- Outgoing https to `lamb.upc.edu`.
- A daily copy of one folder (`/srv/tutor-copies`) to another machine.
- SSH access for whoever maintains the tutor.

## Before the day (nothing stops)

1. **Supabase holds every table of the code.** With Supabase's URI in `DATABASE_URL`:
   `uv run python scripts/db.py check-migrations`. It must report nothing missing; otherwise apply the missing files of
   `supabase/migrations/` first. `copy-from` refuses a source older than the code, before writing anything.
2. **The assistants hold today's prompts.** Sign in to LAMB, put `localStorage.userToken` in `LAMB_SESSION_TOKEN`, then
   `uv run python scripts/lamb_assistants.py sync` and `check`; keep the `LAMB_ASSISTANTS=` line it prints
   ([lamb.md](lamb.md#the-assistants)). A prompt LAMB does not hold yet goes to the general assistant (a warning in the
   log), so the tutor works without this step, only less well. Do not sync while a study is measuring the same
   assistants: it would change what it measures.
3. **The models answer.** With `LLM_PROVIDER=lamb` and the three `LAMB_*` variables in `.env`:
   `uv run python scripts/check_provider.py` and `uv run python scripts/eval/smoke_turn.py`.
4. **On the server:**

   ```
   git clone <the repository> tutor && cd tutor/deploy/upc
   cp .env.example .env              # TUTOR_DOMAIN=<the address>
   cp tutor.env.example tutor.env    # fill it in; PUBLIC_BASE_URL=https://<the address>
   chmod 600 tutor.env
   docker compose build
   ```

   Use a new `LTI_SECRET` (`python -c "import secrets; print(secrets.token_urlsafe(32))"`): the test one is known.
5. **A rehearsal of the copy**, on a workstation, while Render keeps running (it only reads from Supabase):

   ```
   SOURCE_DATABASE_URL='<Supabase URI>' DATABASE_URL=sqlite:///./rehearsal.db uv run python scripts/db.py copy-from
   DATABASE_URL='<Supabase URI>' uv run python scripts/db.py stats
   ```

   The two lists of counts must match. Then delete `rehearsal.db`: it holds the students' record.

## The day

In this order. The tutor is down from step 1 to step 4, a few minutes.

1. Suspend the service on Render (dashboard, *Suspend*), so nothing more is written to Supabase.
2. Bring the record, into the volume no server has used yet (a start would already load the prepared exercises):

   ```
   docker compose run --rm -e SOURCE_DATABASE_URL='<Supabase URI>' app python scripts/db.py copy-from
   ```

   It copies every row or none and prints the count of each table: compare them with the rehearsal.
3. `docker compose up -d`, and wait until `docker compose ps` says `healthy`.
4. Check:
   - `curl https://<the address>/health` answers `{"status":"ok"}`;
   - `docker compose logs app | grep config:` says `provider=lamb`, `database=sqlite`, `production=on`, `demo=off` and
     `launch_url=https://<the address>/lti/launch`, and no line says the database lacks a table;
   - `https://<the address>/?prof=<professor key>` shows the professors' panel with the old sessions.
5. In Atenea, change the external tool's URL to `https://<the address>/lti/launch` and its secret to the new one. Launch
   it as a professor and as a student.
6. Copies, in the server's crontab ([deploy.md](deploy.md#a-server-of-ones-own-with-sqlite)):

   ```
   0 4 * * * docker exec tutor python scripts/db.py backup /data/copies && docker cp tutor:/data/copies/. /srv/tutor-copies
   ```

   Run it once by hand and check that a file appears in `/srv/tutor-copies`.

## Going back

- **Before students have used the new server:** `docker compose down`, resume the service on Render, and put the old
  URL and secret back in Atenea. Supabase was only read.
- **After:** what was written on the new server is only there; `copy-from` does not write into Postgres. Fix forward,
  or accept losing those days.

## Afterwards, each decided on its own

- Delete the Render service, and later the Supabase project, once the copies of the new server have been put back once
  ([deploy.md](deploy.md#a-server-of-ones-own-with-sqlite), "Putting a copy back"). Both hold students' data until then.
- Remove the OpenAI key from wherever it was set.
- LAMB's API key `tutor-calcul` lasts until about 2027-06-22: renew it before.

## Models to LAMB on Render, before the server

Render does not apply `render.yaml` to the running service: change the variables in its dashboard.

1. Steps 2 and 3 of [Before the day](#before-the-day-nothing-stops).
2. In the dashboard, *Environment*: `LLM_PROVIDER=lamb`, `LAMB_BASE_URL=https://lamb.upc.edu/v1`, `LAMB_API_KEY` and
   `LAMB_ASSISTANTS`. Saving deploys. The `TUTOR_MODEL_*` and `TUTOR_EFFORT_*` variables do nothing with LAMB.
3. Check the `config:` line of the log (`provider=lamb`) and one turn of the tutor.

Going back is `LLM_PROVIDER=openai` again.
