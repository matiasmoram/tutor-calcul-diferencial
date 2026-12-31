# Open decisions

What we have built without knowing yet whether it is the right thing, and what would tell us. Each entry says what
happens today, what is known, what is not, and what would settle it. When one is settled, its result goes to the
document of its mode and the entry moves to the end.

**Read every figure here with this in mind.** The students were simulated by a model, and nearly every "reader" or
"reviewer" was a model too. No professor has labelled any of this data, and no real student has been measured. Figures
compare two versions with each other; they do not say how good either is.

| # | Question | Today | How sure |
|---|---|---|---|
| 1 | [Does the tutor teach?](#1-does-the-tutor-teach) | Not measured | We do not know |
| 2 | [A guided model, or a free one with a good prompt?](#2-a-guided-model-or-a-free-one-with-a-good-prompt) | Guided: at least three calls and code between them | Being studied |
| 3 | [What context should the model get?](#3-what-context-should-the-model-get) | The solution sheet and the theory it cites | Partly known |
| 4 | [Is the knowledge graph worth having?](#4-is-the-knowledge-graph-worth-having) | In the map and the links, not in the tutor | Known for the tutor, open for the rest |
| 5 | [Hints that answer the student](#5-hints-that-answer-the-student) | Merged; on Supabase it needs a migration, on SQLite nothing | Promising, not proved |
| 6 | [Exercises made on the fly, or only reviewed ones?](#6-exercises-made-on-the-fly-or-only-reviewed-ones) | Both | Known cost, unknown effect |
| 7 | [Should the tutor remember each student?](#7-should-the-tutor-remember-each-student) | No | Design agreed, postponed |
| 8 | [Which model, and through whom?](#8-which-model-and-through-whom) | Small ones for students, larger ones to write exercises | Weak comparisons |
| 9 | [How do we evaluate?](#9-how-do-we-evaluate) | Models judge models | Known to be unreliable |
| 10 | [Smaller ones](#10-smaller-ones) | | |

## 1. Does the tutor teach?

The question behind all the others.

- **Today.** We measure the replies: whether they are right, whether they give the answer away, whether they follow the
  plan.
- **Known.** Helping while one practises is not teaching. In a trial with nearly 1,000 students, a tutor with guardrails
  improved practice by 127 % and changed nothing in the exam without it; a plain chat improved practice by 48 % and
  lowered the exam by 17 % ([Bastani et al., PNAS 2025](https://papers.ssrn.com/abstract=4895486)). Ours is of the first
  kind.
- **Not known.** Whether a student of this course does better afterwards, alone.
- **What would settle it.** A check without the tutor, days later, on the same notion: three or four statements of Cert
  o fals with their justification. Then, with real students, half of the notions with the tutor and half without, chosen
  at random for each student. It needs identified students, and point 1 of *Smaller ones*.

## 2. A guided model, or a free one with a good prompt?

- **Today.** A turn is a diagnosis, a policy in code that decides what may be said, a reply that sees only that, and a
  guard that checks it ([tutor.md](tutor.md)). The alternative is one call: the statement, the solution sheet and a good
  Socratic prompt.
- **For guiding it.** The writer cannot give away a step it has not seen. What was decided can be read afterwards, which
  a professor needs. The same student gets the same policy twice.
- **For leaving it free.** One call is quicker and cheaper. It can follow a good idea that the sheet does not have.
  Every rule is code to maintain, and too much questioning is a fault too: sometimes the student needs to be told.
- **Not known.** Which parts earn their place: the judge inside the guard, the checks in code, the analysis before the
  reply, the sheet itself.
- **What would settle it.** An ablation with 150 cases and seven versions, from a single call to the whole tutor, judged
  blind, with the rule fixed beforehand. **It is under way; nothing is changed until it is read.** It can see large
  differences, not small ones, and it measures replies, not learning.

## 3. What context should the model get?

| Context | Today | What is known |
|---|---|---|
| The solution sheet of the exercise | Whole for the diagnosis and the judge; for the writer, only what the plan opens | Being measured in 2 |
| The catalogue of common mistakes | In the diagnosis | Asking for the mistakes first and the steps after made it find the step with the mistake in 54 of 60 solutions, instead of 37 |
| The theory | The items the sheet cites, and the index of the topic. Not the whole notes | More is not clearly better: two definitions chosen at random did about as well as two chosen by the graph (31 against 26, p = 0.60, which does not prove that they are equal) |
| The conversation | The latest messages whole, up to about 60; what came before, as state kept by code | Not compared with a summary, nor with less |
| What the student did in other exercises | Nothing | See 7 |

- **Not known.** Whether the writer would do better seeing the whole sheet with the order not to reveal it. That is the
  same question as 2.
- **What would settle it.** The versions with and without the sheet in the study of 2. For the rest, change one thing at
  a time, on the same recorded turns, at least three times each: repeated without any change, 13 of 40 turns gave
  another result.

## 4. Is the knowledge graph worth having?

What it is and its measurements: [graf.md](graf.md).

| Use | Verdict |
|---|---|
| Choosing definitions for the tutor's reply | **No gain shown.** The first run looked like one (42 against 20) and the second did not repeat it (35 against 25). Not used |
| Finding circular arguments | **No.** It caught none of the three planted |
| Finding gaps in the material and slips in the notes | **Yes.** It has already found both |
| The map of the course and the links between activities | In use. Nobody has asked students whether it helps |
| Choosing the next exercise by the notions it adds | **Open.** Promising on paper; it needs students |

- **What would settle it.** Whether the map is opened at all, and whether who opens it comes back. For the tutor, one
  version of the study of 2 adds the graph again.

## 5. Hints that answer the student

In Troba l'error the hint answers what the student has marked and written, instead of being the same for all
([troba-l-error.md](troba-l-error.md#live-hints)).

- **Known.** Compared blind with the fixed hint on 40 simulated students, it was preferred in 34. That average hides two
  groups: it won **21 of 21** when the student had given a reason, wrong or incomplete, and **13 of 19** in the other
  cases.
- **The rule written beforehand was not met.** One hint took something false for granted, when none could. Nine gave
  something away; six of them only confirmed a reason the student had already given, and without these there were three,
  when two were allowed. It was merged knowing this: it is a decision, not a result.
- **Not known.** How the final version does: the prompt and the checks changed after that reading. Whether real
  students, who write worse than simulated ones, get hints as good. Whether they find the mistake sooner. Whether a
  cheaper model would do (see 8).
- **What would settle it.** First, people making mistakes on purpose in 5 or 10 exercises. Then the real hints, which
  are stored with what the student had written: a professor reads 50. And one figure from the record: after a hint, how
  many find the mistake.

## 6. Exercises made on the fly, or only reviewed ones?

- **Today.** Students start with reviewed exercises and may ask for new ones, which nobody reviews before they see them.
- **Known.** The generator writes three versions of each mistake and keeps the best. The mistakes that a careful author
  would rewrite fell from 64 % to 34 %. Those that could be used exactly as they are rose from 19 % to 33 %, which is
  not significant (p = 0.13), and in another topic they did not change (33 % and 34 %). It makes three times as many
  calls: about 1.15 $ for each document.
- **Not known.** Whether a student notices, or is harmed by, a mediocre mistake. Whether they want a new exercise when
  there are three ready.
- **What would settle it.** How often students ask for a new one, how they do in it against the reviewed ones, and what
  they or a professor flag as wrong. Meanwhile the daily limit per student exists and is off ([access.md](access.md)).

## 7. Should the tutor remember each student?

Agreed on 28 December 2026 and **postponed**.

- **The design.** Nothing new is stored: code derives from the conversations which misconceptions of the catalogue have
  appeared and which were overcome. It is used first to choose the next exercise. A note for the tutor would come later,
  switched off.
- **Known.** With 739 students, the same tutor with and without a history gave the same learning ([Google and Eedi,
  2026](https://services.google.com/fh/files/misc/learnlm_oct26.pdf)); a fault of theirs left out the notes of earlier
  chats. Adapting which problem comes next did help in another trial (+0.15 standard deviations in an exam without AI,
  [Chung et al.](https://arxiv.org/abs/2608.16907)).
- **Not known.** Whether our catalogue is good enough: two mistakes under one name can be two different ideas, and no
  professor has reviewed it.
- **What has to come first.** The university's view on profiling students
  ([data-protection.md](data-protection.md#not-decided)). Our proposal is that the professor never sees it.

## 8. Which model, and through whom?

- **Today.** LAMB's assistants ([lamb.md](lamb.md)): `gpt-5.6-luna` for the tutor and the gradings, `gpt-5.6-sol` to
  write exercises and for the hints. The service on Render calls OpenAI until it is switched
  ([migration-upc.md](migration-upc.md)).
- **Known.** LAMB does not pass on the reasoning effort nor the JSON schema, so a turn is slower there. Its usage is not
  billed to our account.
- **Not known.** Whether the hints need `gpt-5.6-sol`, at about 3 cents each, some twenty times `luna`. `luna` did
  worse, but the comparison was not fair: the instructions had been tuned with `sol`, and `luna` ran with another prompt
  in front of them. Nor has `sol` been tried through OpenAI, where the effort can be set and would not be the one we
  measured.
- **What would settle it.** The same new cases for both, each with an assistant of its own, read blind.

## 9. How do we evaluate?

- **What went wrong.** Two readers, both models, got the same 47 hints and the same definition of "gives the answer
  away". One said 11 and the other 40, and they agreed in 18: hardly more than chance (kappa 0.10). **No absolute
  percentage of ours means much**, only the comparison of two versions by the same reader.
- **Other known faults.** Some changes were judged by the tutor's own guard, which had changed too. The simulated
  students know where the mistake is and mark it exactly. The documents used to measure whether the diagnosis finds
  mistakes contain only mistakes that a model had already found.
- **What we do from now on.** The rule is written before generating, with its exclusions. Two readers for the same
  items, and their agreement is reported. The version that is judged is the one that is published. Results that do not
  improve are reported as well. It is always said who judged: a person or a model.
- **What is missing.** A professor's labels: about 100 replies and 50 hints would tell which of our judges to trust.

## 10. Smaller ones

1. **Data protection**: notice to students, how long the record is kept, how a student is erased, where it runs
   ([data-protection.md](data-protection.md#not-decided)).
2. **What each mistake breaks.** After a mistake we name the theorem it breaks only when somebody has read it: 64 of the
   915 mistakes of the sheets and 74 of the 151 false statements. One more field in the sheets would give the rest. Is
   it worth the authors' time?
3. **«Document sencer»**, the layout students no longer see: keep its generator and its documents, or remove them?
4. **Who may enter.** Today, anyone with the link. Only from Atenea would identify students, and points 1 and 7 need it.
5. **The catalogue of misconceptions, the vocabulary of the graph and its proposed links**: a professor has to review
   them.

## Settled

| Question | Answer | Where |
|---|---|---|
| Step by step, or the whole document, in Troba l'error? | Step by step | [troba-l-error.md](troba-l-error.md) |
| Asking the generator again with the reasons of the rejection? | No: it was no better than a new attempt | [troba-l-error.md](troba-l-error.md#measurements) |
| A model to decide in Contraexemples? | No: code only, and "not proved" when it cannot tell | [contraexemples.md](contraexemples.md) |
