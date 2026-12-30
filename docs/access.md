# Entrance from a learning platform

Code: `backend/core/access/`. Route: `POST /lti/launch`.

Paths below are relative to the code directory named above, unless they start with `backend/` or `frontend/`.

## Purpose

A student or a professor opens the tool as an activity of a course (Atenea, UPC's Moodle) with no login of its own. The
tool learns who enters, from which activity and as what, and nothing else about them.

## The launch

The platform posts a signed form from the user's browser: LTI 1.1, OAuth 1.0a with HMAC-SHA1.

| Step | Where |
|---|---|
| Every posted field and the public URL carry the platform's signature | `infra/oauth1_launch_authenticator.py` (oauthlib) |
| It is an LTI 1.1 basic launch with a platform, a user and an activity | `domain/services/launch_rules.py` |
| It is at most 5 minutes old | `domain/services/launch_rules.py` |
| Its nonce was not used before. Spent only now, so a forged launch burns no nonce | `LaunchNonceRepository` |
| The participant and the activity are recognised, or stored the first time | `application/launch_receiver.py` |
| An access is granted for 8 hours, and a page of the tool keeps its token in the tab and opens the app | `domain/entities/access.py`, `backend/apps/tutor_api/endpoints/access.py` |

A rejected launch gets a 401 page that says nothing about the cause, which goes to the server log.

The browser keeps the token for the life of the tab (`sessionStorage`) and sends it as `Authorization: Bearer`. There is
no cookie: platforms embed tools in frames, where browsers block third-party cookies, and a header cannot be sent by
another site. The token is never in an address: it would stay in the history, and a link could make a reader work as
someone else. The database holds its SHA-256 digest only. *Surt* (`DELETE /api/acces`) ends it before its time.

What remains: whoever gets hold of a fresh launch of their own can make another person's browser post it within five
minutes, once. It is how LTI 1.1 works, and the tool shows the activity entered.

## Identity

- **Participant**: `(tool_consumer_instance_guid, user_id)`. The same number in two platforms is two people.
- **Activity**: `(tool_consumer_instance_guid, resource_link_id)`. Its title and course follow the platform's.
- **Role**: professor if the launch carries the course role `Instructor` or `TeachingAssistant`; student otherwise. Roles
  in the institution or the platform do not count, so a lecturer enrolled as a student is a student. Content developers
  and administrators have no teaching role either.

The name and the email that a platform may send are never read. In Moodle, set both privacy options of the tool (share
the launcher's name, share the launcher's email) to *Never*.

## Whose a session is

Every practice session (tutor, Troba l'error, Cert o fals) is stored with its owner: the participant and the activity
they entered from. The rule is `OwnedSession.belongs_to` (`backend/core/shared/domain/ownership.py`), and each use case
applies it before any claim or model call: to anyone but its owner a session does not exist (404). A student who comes
back, or opens another tab, goes on with their session; from another activity they do not.

A session opened without entering from a platform has no owner, and is reachable by whoever knows its id, as before.
The Contraexemples mode stores nothing, so it has no owners.

`TUTOR_ACCES` decides who may open a session:

| Value | Who |
|---|---|
| `obert` (default) | Anyone; who enters from a platform has their sessions as theirs |
| `lti` | Only who enters from a platform, and whoever holds the professor key |

The course content (statements, notes, PDFs) is public either way. The rate limits count each participant by itself, so
a class behind the campus' address does not share one budget, and whoever may not practise is refused before any limit
counts them.

## How much a student may use in a day

Off unless set: without them nothing is counted or asked of the database. They come on top of the limits per minute.

| Variable | One use is | Counted from |
|---|---|---|
| `TUTOR_GENERATIONS_PER_DAY` | An exercise generated for the student, of Troba l'error or Cert o fals (about thirty calls) | Their sessions whose id has generation calls in `llm_calls` |
| `TUTOR_ANSWERS_PER_DAY` | A turn of the tutor, a transcribed photo, a grading (a part, in the step-by-step review) or a hint of Troba l'error written for the student | `tutor_turns`, `transcriptions`, `mistake_gradings`, `mistake_part_gradings`, `quiz_gradings`, `mistake_asked_hints` (`live`) |

Two kinds, because a generation costs far more than an answer, and the answers are of one order among them (3,500 to
17,000 tokens). There is no limit per week: seven days of the daily one bound it.

- **No table of its own.** Every finished use already leaves a row with its student and its time, so the count survives
  a restart, and a use that fails costs the student nothing. The uses in progress are counted in memory: two at
  once cannot both take the last one, as long as there is one server process.
- **The log is trusted.** A generation whose calls could not be written to `llm_calls` is not counted.
- **A hint with the day spent** still comes out: the one stored in the document, with no model. Only who has that one already
  gets the refusal.
- **Not a use**: a ready exercise, a stored hint, Contraexemples, Ordena, and waiting for the generation another student
  started. Nor is reading again a grading already stored. A grading counts even when nothing was marked or justified and
  no model was needed.
- **The day** changes at midnight in Barcelona, and a use belongs to the day it ends. A student counts by participant, in
  all their activities together.
- **Professors and whoever runs the tool** have no limit. What a professor used counts if they enter later the same day as
  a student.
- **Visitors who did not enter from a platform** cannot be told apart without keeping their address, so together they
  have the allowance of one student. The sessions opened with the professor key have no owner either, and count there. With
  `TUTOR_ACCES=obert`, then, a class that does not enter from the platform shares one allowance: use `lti`.
- **The refusal** is a 429 with `Retry-After`, the seconds until midnight, and a message that says when they can go on.
  The ready exercises still open. When what is left is only in progress, the 429 has no `Retry-After` and asks to wait
  for it to end.

The rule is `AllowanceKeeper` (`application/allowance_keeper.py`).

## What a professor sees

| | Student | Professor of the activity | Whoever runs the tool (professor key, demo mode) |
|---|---|---|---|
| Their own sessions | Yes | Yes | Yes |
| Solutions and traces while practising | No | Yes | Yes |
| Reviews of the tutor's conversations | None | Those of their activity | Every one, the anonymous ones included |
| Statistics of the group ([statistics.md](statistics.md)) | None | Those of their activity | Every activity together, the anonymous sessions included |
| The model setup | No | No | Yes |
| Starting a live generation, with `TUTOR_GENERACIO=professor` | No | No | Yes |
| Starting a live generation, with `TUTOR_GENERACIO=tothom` (production) | Yes | Yes | Yes |
| Limits per day, if set | Yes | None | None |
| A key to export their activity from a program ([export.md](export.md)) | No | Yes | No: theirs exports everything |

The scope is a value of the domain (`ReviewScope`), and the repository applies it in the query. Professors see each
student as a code the tool gave them, the same in all their sessions, and no name. Two activities of one course are two
scopes.

## Configuration

`LTI_CONSUMER_KEY`, `LTI_SECRET` and `PUBLIC_BASE_URL`, all three or none. Without them `/lti/launch` does not exist.
In production `PUBLIC_BASE_URL` must be https. The platform signs the URL, so it must be exactly the one users reach.

**The secret opens every activity as anyone.** The platform says who the user is and what role they have, so whoever knows
the secret can say it too. Configure the tool once for the whole site (*Manage tools*), never in a course, where
teachers would see the secret:

| Field | Value |
|---|---|
| Tool URL | `<PUBLIC_BASE_URL>/lti/launch` |
| LTI version | LTI 1.0/1.1 |
| Consumer key, shared secret | `LTI_CONSUMER_KEY`, `LTI_SECRET` |
| Default launch container | New window |
| Share launcher's name, share launcher's email | Never |
| Accept grades from the tool | Never |

`PUBLIC_BASE_URL` has no path. The clock of the server must be right: a launch is refused if it is off by five minutes.

### Changing the secret

1. Set `LTI_PREVIOUS_SECRET` to the current one and `LTI_SECRET` to a new one, and deploy. Both sign.
2. Write the new one in the platform.
3. Remove `LTI_PREVIOUS_SECRET`, and deploy.

If it leaked, skip to a new `LTI_SECRET` alone, and empty the `accesses` table.

## Limits

- One platform, one key. Several need a table of credentials instead of three variables.
- LTI 1.1 only. LTI 1.3 would be another `LaunchAuthenticator` and another reading of its claims into `Launch`; the rest
  stays.
- No grade is sent back.
- Nobody can end another person's access, short of the database.
