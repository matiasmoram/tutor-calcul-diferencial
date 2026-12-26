# Statistics for professors

Page: `#/professor/estadistiques`. Endpoint: `GET /api/professor/estadistiques?des_de=&fins=` (dates with their time zone,
both optional). Code: `domain/services/statistics.py` and `application/statistics_reader.py` in each of
`backend/core/{tutoring,mistakes,quizzes}/`, and `backend/core/shared/domain/attendance.py`.

It tells a professor how the group is doing: how much the tool is used, where students get stuck and what they get wrong.
A professor who entered from an activity sees that activity; whoever holds the professor key, every one together
([access.md](access.md)). They are counts and averages: no student, not even as a code.

## What counts

| Figure | Definition |
|---|---|
| Session | One in which the student did something: a message to the tutor, or something handed in. The period looks at when it was opened |
| Students | The different ones who entered from a platform. Anonymous sessions are counted apart: nobody knows how many people they are |
| Week | From Monday, in UTC |
| Solved | The tutor closed the exercise: also when it had to show a step, or to state the conclusion itself |
| With a step shown | The tutor had to show at least one whole step |
| Hardest step | The one that needed a hint of level 3 or more, or was shown, in the most sessions |
| Conceptual mistakes | Those the tutor worked on with the student, grouped by the catalogue of `backend/concepcions.yaml`, once per session |
| Mean mark | Every session weighs the same. In a document per parts, the mean of the parts handed in so far |
| Mistakes not seen | By kind, those of the documents handed in that no mark of the student was matched to |
| Most missed statements | The ten answered wrong, or left blank, the most times |
| Well justified | Right verdict and a justification graded «correcta» |

## Limits

- Contraexemples stores nothing, so it is not here.
- The practice of a professor who tries the activity counts like a student's: a session does not hold the role.
- Nothing is precomputed: every visit reads the sessions of the scope and period, without the conversations.
