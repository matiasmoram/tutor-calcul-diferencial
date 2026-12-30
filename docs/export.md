# Export of the practice sessions

Everything the students did is kept on the tool's side: the conversations with the tutor, what they marked and wrote in
Troba l'error, and their answers in Cert o fals. A professor takes the record out as JSON and analyses it with whatever
they like; the tool has no analytics of its own.

Code: `SessionExporter` (`backend/core/tutoring`), `MistakeSessionExporter` (`backend/core/mistakes`),
`QuizSessionExporter` (`backend/core/quizzes`), and `backend/apps/tutor_api/endpoints/exports.py`.

## Endpoints

| Endpoint | One item per |
|---|---|
| `GET /api/professor/exportacio/tutor` | Conversation, with every turn: the student's text and the reply, the action, the step, the hint level, the mistakes and the intent the diagnosis saw, rejected drafts, latency, tokens |
| `GET /api/professor/exportacio/errades` | Session, with each submission (the document or one part): annotations, what each one found, score; and each hint given (`pistes_donades`): what the student had marked and written, the hint, and whether it was written for them (`viva`) or is the document's |
| `GET /api/professor/exportacio/afirmacions` | Quiz, with the answers: verdict, justification, how it was judged, hints |

| Parameter | |
|---|---|
| `des_de`, `fins` | Sessions opened from (included) and until (excluded). ISO 8601 **with its time zone** |
| `limit` | 1 to 50, 50 by default |
| `despres` | The `seguent` of the previous page |

Answer: `{"sessions": [...], "seguent": "<cursor>" | null}`, oldest first. 60 pages a minute per activity; a 429
says to wait. A tutor turn an older version stored in a shape this one cannot read is left out, counted in
`torns_illegibles` and logged. Sessions left unfinished are included. A
session that goes on after being exported has to be exported again: the period is that of its opening.

## From a program

`scripts/tutor_cli.py` downloads an activity to one file per mode, with one session per line. It needs nothing but
Python 3.11, and can be copied out of the repository.

1. Enter the tool from the activity as a professor, open *Professorat*, and generate a key. It is shown once.
2. Run:

```
export TUTOR_URL=https://tutor.example.edu
export TUTOR_CLAU=exp.XXXX
python tutor_cli.py exporta --desti dades --des-de 2026-12-01
```

3. Ask the questions about the files in `dades/` with whatever you use to analyse data.

The key opens the export of that activity and nothing else: no chat, no panel. It lasts 30 days, a new one replaces it,
it can be revoked in the panel, and it ends when its owner enters that activity again without a teaching role. It is read from the environment, never from the command line, and is sent over
https only. The database holds its SHA-256 digest only. `POST /api/professor/clau` issues it and `DELETE
/api/professor/clau` revokes it. An agent can run the same program with the same key and the same limits.

## Who, and what does not leave

A professor, or the program that holds their key, exports the sessions of the activity they entered from; whoever holds
the professor key, every one (`ReviewScope`, [access.md](access.md)). Each call leaves a line in the server log.

Students are a code this tool gave them, the same in all their sessions. Their name, email and platform identifier are
not in the export; the last one stays in the `participants` table, and the first two are never stored. **The students'
own text is exported as they wrote it, so it can still say who they are**: whoever sends an export to an external
service has to take that into account.

The solutions, the content released to the replies, the drafts and the prompts are not exported.
