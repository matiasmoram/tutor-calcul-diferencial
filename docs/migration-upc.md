# To LAMB, and then to a UPC server with SQLite

The tutor ends on one small UPC server: the app, its SQLite file on a local disk, the models through LAMB's assistants,
and Atenea pointing to it. It gets there in two moves:

1. [Models to LAMB, on Render](#1-models-to-lamb-on-render). The record stays in Supabase: Render's free plan has no
   disk, and SQLite outside one is lost on every deploy or pause.
2. [To the UPC's server](#2-to-the-upcs-server), when there is one, and with it to SQLite.

## What has been checked

| What | How |
|---|---|
| The image starts on Postgres, its data is copied to SQLite with the same counts, and it starts on that | CI, on every change (`Docker image starts`) |
| The server in production mode on a new SQLite file with `LLM_PROVIDER=lamb` | On a workstation: it imports 846 Troba l'error documents and 35 quizzes and starts with no warning |
| Every kind of call a student makes, through LAMB: a photo, turns of the tutor, a hint and a correction of Troba l'error, a correction of Cert o fals. The conversation is still there after a restart | On a workstation, 2026-12-31: 21 calls in a row without a failure |

Not checked: a live generation through LAMB with today's prompts, a copy from the real Supabase, and `deploy/upc/` on a
real host (Caddy's certificate).

## 1. Models to LAMB, on Render

The service that runs was not created from `render.yaml`, so its settings are changed in the dashboard. Merging the code
changes nothing by itself: it goes on with OpenAI until step 3.

1. **The assistants hold today's prompts** (it can be done later). Sign in to LAMB, put `localStorage.userToken` in
   `LAMB_SESSION_TOKEN`, then `uv run python scripts/lamb_assistants.py sync` and keep the `LAMB_ASSISTANTS=` line it
   prints ([lamb.md](lamb.md#the-assistants)). A prompt no assistant holds goes to the general one, with a warning in the
   log: the tutor works without this step. Do not sync while a study is measuring the same assistants.
2. **Supabase holds every table.** Apply `supabase/migrations/20261228000000_mistake_asked_hints.sql` if it is pending:
   without it the server starts, but Troba l'error gives the stored hints only.
3. **The switch.** In *Environment*, all in one save, which deploys: `LLM_PROVIDER=lamb`,
   `LAMB_BASE_URL=https://lamb.upc.edu/v1`, `LAMB_API_KEY` and `LAMB_ASSISTANTS`. `TUTOR_MODEL_*` and `TUTOR_EFFORT_*` do
   nothing with LAMB, and can be removed.
4. **Check.** The `config:` line of the log says `provider=lamb`. Then one turn of the tutor, one correction and one hint
   of Troba l'error, and a launch from Atenea.

In *Settings*, set the health check path to `/health` and auto-deploy to *After CI Checks Pass*, as `render.yaml` says.

**Going back** is `LLM_PROVIDER=openai` again, with credit in its account.

## 2. To the UPC's server

Everything is in `deploy/upc/`: `compose.yaml` (the tutor and Caddy for https), `Caddyfile`, `tutor.env.example` (the
tutor's settings) and `.env.example` (the address, for compose).

### What to ask the faculty for

- A small machine, virtual is fine: 2 CPUs, 4 GB of memory, 20 GB of **local** disk (not a network folder: SQLite's
  locks are not reliable there), with Docker and the compose plugin.
- An address of its own (for instance `tutor.fme.upc.edu`) pointing to it, reachable from outside the UPC: students
  work from home and Atenea sends them there.
- Ports 80 and 443 open from the internet, so Caddy can get the certificate. If the faculty puts its own proxy in front
  instead, drop the `caddy` service, publish `127.0.0.1:8000:8000`, and give them the proxy's needs
  ([deploy.md](deploy.md#behind-a-reverse-proxy)): a read timeout of at least 430 s, bodies up to 10 MB, the client's
  address in `X-Forwarded-For` (and the proxy's address in `FORWARDED_ALLOW_IPS` if it is not a private one).
- Outgoing https to `lamb.upc.edu`.
- A daily copy of one folder (`/srv/tutor-copies`) to another machine.
- SSH access for whoever maintains the tutor.

### Before the day

```
git clone <the repository> tutor && cd tutor/deploy/upc
cp .env.example .env              # TUTOR_DOMAIN=<the address>
cp tutor.env.example tutor.env    # the LAMB_* values of Render; PUBLIC_BASE_URL=https://<the address>
chmod 600 tutor.env
docker compose build
```

Use a new `LTI_SECRET` (`python -c "import secrets; print(secrets.token_urlsafe(32))"`): the test one is known.

A rehearsal of the copy, on a workstation, while Render keeps running (it only reads from Supabase):

```
SOURCE_DATABASE_URL='<Supabase URI>' DATABASE_URL=sqlite:///./rehearsal.db uv run python scripts/db.py copy-from
DATABASE_URL='<Supabase URI>' uv run python scripts/db.py stats
```

The two lists of counts must match. Then delete `rehearsal.db`: it holds the students' record.

### The day

The tutor is down from step 1 to step 3, a few minutes.

1. Suspend the service on Render (dashboard, *Suspend*), so nothing more is written to Supabase.
2. Bring the record, into the volume no server has used yet (a start would already load the prepared exercises), and
   start:

   ```
   docker compose run --rm -e SOURCE_DATABASE_URL='<Supabase URI>' app python scripts/db.py copy-from
   docker compose up -d
   ```

   The copy takes every row or none, and prints the count of each table: compare them with the rehearsal. A source
   without `mistake_asked_hints` is accepted; any other table missing is refused before writing.
3. Check, once `docker compose ps` says `healthy`:
   - `curl https://<the address>/health` answers `{"status":"ok"}`;
   - `docker compose logs app | grep config:` says `provider=lamb`, `database=sqlite:/data/tutor.db`, `production=on`,
     `demo=off` and `launch_url=https://<the address>/lti/launch`;
   - `https://<the address>/#prof=<professor key>` shows the professors' panel with the old sessions. After a `#`, never a
     `?`: a fragment does not reach the server's log.
4. In Atenea, change the external tool's URL to `https://<the address>/lti/launch` and its secret to the new one. Launch
   it as a professor and as a student.
5. Copies, in the server's crontab ([deploy.md](deploy.md#a-server-of-ones-own-with-sqlite)):

   ```
   0 4 * * * docker exec tutor python scripts/db.py backup /data/copies && docker cp tutor:/data/copies/. /srv/tutor-copies
   ```

   Run it once by hand and check that a file appears in `/srv/tutor-copies`.

**Going back**, before students have used the new server: `docker compose down`, resume the service on Render, and put
the old URL and secret back in Atenea. Supabase was only read. After: what was written on the new server is only there,
and `copy-from` does not write into Postgres. Fix forward, or accept losing those days.

### Afterwards

- Delete the Render service, and later the Supabase project, once the copies of the new server have been put back once
  ([deploy.md](deploy.md#a-server-of-ones-own-with-sqlite), "Putting a copy back"). Both hold students' data until then.
  Postgres then has no user left in the code, and can be removed from it.
- Remove the OpenAI key from wherever it was set.
- LAMB's API key `tutor-calcul` lasts until about 2027-06-22: renew it before.
