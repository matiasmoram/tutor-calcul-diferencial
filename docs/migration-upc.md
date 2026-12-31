# To SQLite and LAMB, and then to a UPC server

The tutor ends on one small UPC server: the app, its SQLite file on a local disk, the models through LAMB's assistants,
and Atenea pointing to it. It gets there in two moves, so that on the second only the machine and its address change:

1. [On Render](#1-sqlite-and-lamb-on-render): from Supabase and OpenAI to SQLite on a disk and LAMB.
2. [To the UPC's server](#2-to-the-upcs-server), when there is one.

## What has been checked

| What | How |
|---|---|
| The image takes over a disk that belongs to root, the server runs as `tutor`, and Postgres is copied to SQLite with the same counts | CI, on every change (`Docker image starts`) |
| The server in production mode on a new SQLite file with `LLM_PROVIDER=lamb` | On a workstation: it imports 846 Troba l'error documents and 35 quizzes and starts with no warning |
| Every kind of call a student makes, through LAMB: a photo, turns of the tutor, a hint and a correction of Troba l'error, a correction of Cert o fals. The conversation is still there after a restart | On a workstation, 2026-12-31: 23 calls in a row without a failure |

Not checked: a live generation through LAMB with today's prompts, the disk of Render itself, a copy from the real Supabase, and `deploy/upc/` on a real host (Caddy's
certificate).

## 1. SQLite and LAMB on Render

The service that runs was not created from `render.yaml`, so its settings are changed in the dashboard. Merging the code
changes nothing by itself: it goes on with Postgres and OpenAI until step 4.

**It costs money**: the free plan has no disk, and SQLite outside one is lost on every deploy or pause. The smallest plan
that takes a disk, `0.5c-512mb`, was 7 $ a month and the disk 0.25 $ per GB (December 2026). It also ends the pauses.

1. **The assistants hold today's prompts** (it can be done later). Sign in to LAMB, put `localStorage.userToken` in
   `LAMB_SESSION_TOKEN`, then `uv run python scripts/lamb_assistants.py sync` and keep the `LAMB_ASSISTANTS=` line it
   prints ([lamb.md](lamb.md#the-assistants)). A prompt no assistant holds goes to the general one, with a warning in the
   log: the tutor works without this step. Do not sync while a study is measuring the same assistants.
2. **The disk.** In the dashboard, change the compute plan to `0.5c-512mb`; then *Disk*: mount path `/data`, 1 GB. Render
   deploys again, still on Postgres. In *Settings*, set the health check path to `/health` and auto-deploy to *After CI
   Checks Pass*, as `render.yaml` says.
3. **The record**, or skip this step to start with an empty one. In the service's *Shell*:

   ```
   SOURCE_DATABASE_URL="$DATABASE_URL" DATABASE_URL=sqlite:////data/tutor.db as-tutor /opt/venv/bin/python scripts/db.py copy-from
   ```

   It only reads from Supabase, copies every row or none, and prints the rows of each table. What students do between this
   step and the next one stays in Supabase: do both together, when nobody is practising. To repeat it, delete
   `/data/tutor.db` first: it does not write into a database that has rows.
4. **The switch.** In *Environment*, all in one save, which deploys:
   - `LLM_PROVIDER=lamb`, `LAMB_BASE_URL=https://lamb.upc.edu/v1`, `LAMB_API_KEY` and `LAMB_ASSISTANTS`;
   - `DATABASE_URL=sqlite:////data/tutor.db`, after writing down the old value;
   - remove `TUTOR_MODEL_*` and `TUTOR_EFFORT_*`: they do nothing with LAMB.
5. **Check.**
   - The `config:` line of the log says `provider=lamb`, `database=sqlite:/data/tutor.db`, `production=on` and `demo=off`,
     and no line says that the database lacks a table.
   - One turn of the tutor, one correction and one hint of Troba l'error, and a launch from Atenea.
   - Deploy again by hand: the conversations are still there. That is what the disk is for.
6. **Copies.** Render's snapshots of a disk are not for databases, and nothing runs `backup` there on its own. While
   Render lasts, take one by hand when there is something to lose (*Shell*, then `scp` from the workstation, with an
   [SSH key](https://render.com/docs/ssh) in the account):

   ```
   as-tutor /opt/venv/bin/python scripts/db.py backup /data/copies
   scp -s <service>@ssh.frankfurt.render.com:/data/copies/<copy>.db .
   ```

**Going back**: put back the old `DATABASE_URL` and `LLM_PROVIDER=openai` (with credit in its account). Supabase was only
read; what was done on SQLite stays in SQLite.

**Afterwards**: once a copy has been put back once, delete the Supabase project, which holds students' data until then.
Postgres then has no user left in the code, and can be removed from it.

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

### The day

The tutor is down from step 1 to step 3, a few minutes.

1. When nobody is practising, take a copy on Render and bring it, as in step 6 above. Then suspend the service: what is
   done between the copy and this is lost.
2. Put it in the volume and start:

   ```
   docker compose create app
   docker compose cp <copy>.db app:/data/tutor.db
   docker compose up -d
   ```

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
   0 4 * * * docker exec tutor as-tutor python scripts/db.py backup /data/copies && docker cp tutor:/data/copies/. /srv/tutor-copies
   ```

   Run it once by hand and check that a file appears in `/srv/tutor-copies`.

**Going back**, before students have used the new server: `docker compose down`, resume the service on Render, and put
the old URL and secret back in Atenea. After: take a copy here and put it on Render's disk, the same way round.

### Afterwards

- Delete the Render service, once the copies of the new server have been put back once
  ([deploy.md](deploy.md#a-server-of-ones-own-with-sqlite), "Putting a copy back"). Its disk holds students' data.
- Remove the OpenAI key from wherever it was set.
- LAMB's API key `tutor-calcul` lasts until about 2027-06-22: renew it before.
