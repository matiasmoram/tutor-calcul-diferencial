# What data the tool holds

An inventory for the data protection review: what is kept, who can read it and what reaches the models. It describes the
code, not a legal opinion, and ends with what is not decided.

## What is kept

| Data | Where | Why |
|---|---|---|
| A participant: the platform, the platform's number for the user, our random code | `participants` | To recognise a student who comes back |
| An activity: the platform, its resource link and course numbers, its title | `activities` | To give each professor their activity |
| An access: digest of the token, participant, activity, role, when it ends (8 hours) | `accesses`, deleted after it ends | To know who sends each request |
| A professor's export key: digest, participant, activity, when it ends (30 days; deleted once ended) | `export_keys` | To export from a program |
| Launch nonces, 10 minutes | `launch_nonces` | So a launch cannot be sent twice |
| Conversations with the tutor: the student's text, the replies, what each stage decided | `tutor_sessions`, `tutor_turns` | The service itself, and its review |
| What a photo said, as text. **The photo is not kept** | `transcriptions` | The student checks it before sending it |
| Annotations, answers, justifications and their grading | `mistake_*`, `quiz_*` | The service itself, and its review |
| Each hint of Troba l'error, with what the student had marked and written when they asked, sent or not in the end | `mistake_asked_hints` | To show it again after a reload, not to repeat it, and its review |
| Every call to a model: stage, model, tokens, time, the raw answer | `llm_calls` | Cost, failures and audit. The prompts only with `TUTOR_LOG_PROMPTS=1` |
| A flag on something a model wrote: what the page showed, where, why the reader thinks it is wrong, their code, activity and role | `reports` | To find and fix what the models get wrong ([avisos.md](avisos.md)) |

The daily limits per student ([access.md](access.md#how-much-a-student-may-use-in-a-day)) store nothing more: they count
these rows, and no address is kept to tell anonymous visitors apart.

Names and emails are never read from a launch, so they are not in the database, the logs or the exports. The students'
own text is kept as written, and can say anything.

In the student's browser, until the tab closes (`sessionStorage`): the access token, the unsent message of each tutor
exercise, the unsent explanations of each Troba l'error document and what is being written to ask for a hint, the last
exercise opened (for «Continua»), which exercises are finished and the ids of the open sessions of the tutor, Troba
l'error and Cert o fals (for a reload); a new entry from the platform clears all but the token. The drafts of Cert o
fals, Contraexemples and Ordena are kept there too, and cleared like the rest.
`localStorage`, which stays on a shared computer, holds only settings and the professor key.

In the server log: the address and path of each request (the web server's own line; the professor key travels in the
fragment, `#prof=`, which never reaches it), the activity and the role of each launch,
the activity and size of each export, and the failures of the models in the provider's words. No token, and no text of a
student unless a provider repeats it in an error.

## Who can read it

| Who | What |
|---|---|
| A student | Their own sessions, from the activity they entered |
| A professor who enters from an activity | The tutor's conversations of that activity, the statistics of its group and the export of its three modes. Students are codes, and the statistics show none |
| Whoever holds the professor key (`TUTOR_CLAU_PROFESSOR`) | Every activity |
| Whoever runs the database and the server | Everything |

## What reaches the models

| Stage | Sends |
|---|---|
| Diagnosis, reply, guard | The exercise and its solution sheet, the notes, and the conversation |
| Transcription | The photo, and the statement of the exercise |
| Grading of Troba l'error | The document, and what the student marked and wrote |
| Hints of Troba l'error | The document, what the student has marked and written so far, and the hints they already have |
| Grading of Cert o fals | The statements and their solutions, and the student's answers |
| Generation and verification of content | Course content only, nothing of any student |

No stage sends a name, a code, an activity or an address: the model does not know whose text it reads. Content can
therefore be generated with a provider that student text must not reach.

With `LLM_PROVIDER=lamb` every call goes to LAMB's server, and from there to the provider behind the model of each
assistant. What LAMB itself keeps of a call has not been checked.

With `LLM_PROVIDER=litellm` every call goes to the proxy, and from there to whatever it has behind each model name.

## Third parties

| What | Who | Note |
|---|---|---|
| Models | `LLM_PROVIDER`: OpenAI in today's `render.yaml` | See above |
| Server and database | Wherever they are deployed ([deploy.md](deploy.md): Render and Supabase, both in Frankfurt) | Hold everything listed above. With SQLite there is no database company: the record is a file on the server |
| KaTeX | cdnjs (Cloudflare) | The student's browser asks for it, so they see its address |
| Typeface | Google Fonts | The same. Both could be served by the tool itself |

## Not decided

1. **Where it runs.** Outside the university today.
2. **How long the record is kept**, and who deletes it. Nothing is deleted but accesses and nonces.
3. **Erasing a student.** There is no operation for it. Sessions hold the participant's code with no cascade, so it needs
   one in each context.
4. **What students are told**, and where: there is no notice in the tool.
5. **Exports sent to an external service.** The student's text leaves as written.
6. **The two third parties in the browser**, above.
7. **Drafts on a shared computer**: the next student to open the same quiz there finds them.
