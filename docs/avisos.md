# Avisos

Code: `backend/core/reports/`, `backend/apps/tutor_api/endpoints/reports.py`, `frontend/avisos.js`.
Route: `#/professor/avisos`.

## Purpose

Beside everything a model wrote there is a ⚑ button: a tutor reply, a statement of Cert o fals and the grading of an
answer, a part of a Troba l'error document, its hint and the grading of each mark. Whoever reads it can flag it as wrong
and say why. The flag is a small ticket for the professors and for whoever runs the tool.

## What a flag keeps

| Field | |
|---|---|
| `mode`, `on` | The activity, and where in it ("torn 3", "part 2, error e1", "afirmació a4") |
| `sessio` | The practice session: its record and its model calls |
| `mostrat` | The text the page showed, as the reader saw it (at most 6000 characters) |
| `comentari` | Why it looks wrong (required) |
| `pagina` | The page's address |
| who | The reader's code and activity when they entered from the platform, and their role (`alumne`, `professor`, `operador`, `anonim`) |
| `estat`, `nota` | `obert` or `resolt`, and what whoever resolved it found |

## Who sees them

- A professor who entered from an activity sees the flags raised in that activity, marks them resolved and opens the
  tutor conversation they point to.
- Whoever runs the tool (the professor key, or demo mode) sees every flag, anonymous ones included, and, for each, the
  model calls of its session: stage, model, tokens, latency, error, the answer and, with `TUTOR_LOG_PROMPTS=1`, the
  prompt (`GET /api/professor/crides/{sessio}`).
- A student never sees flags, theirs included.

## Endpoints

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/avisos` | `{mode, sessio, on, mostrat, comentari, pagina}` | `{id}` (rate limited per client) |
| `GET /api/professor/avisos?estat=obert` | — | the flags of the scope, newest first |
| `POST /api/professor/avisos/{id}/estat` | `{estat, nota}` | the flag |
| `GET /api/professor/crides/{sessio}` | — | the session's model calls (whoever runs the tool only) |

Table: `reports` (SQLite migration `0002_reports.sql`, Postgres `20261229000000_reports.sql`).
