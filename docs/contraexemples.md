# Contraexemples

Code: `backend/core/counterexamples/`. Challenges: `backend/contraexemples/reptes.yaml`. Route: `#/contraexemples`.

Paths below are relative to the code directory named above, unless they start with `backend/` or `frontend/`.

## Purpose

The student builds the pathological function instead of reading it. A challenge asks for $f$ with properties at the
origin that look incompatible: partial derivatives but no continuity, the same limit along every line but no limit,
differentiable but not $C^1$, crossed second derivatives that differ. **No model is called**: every verdict is
computed with sympy.

## Student flow

1. Pick one of the 23 challenges (`#/contraexemples`, grouped by tema, with the difficulty as text). A challenge is a
   workspace: on the sheet, the statement, the items of the notes it is about («Teoria:»), the fields of $f$ and the
   properties; beside it, in the dock's **Gràfic** tab, the plot of the $f$ being written (`mountVisual` of the
   [Visualitzador](visualitzador.md)). «Comprova» is in the bar at the bottom of the sheet.
2. Write $f(x,y)$ off the origin and $f(0,0)$, plus a certificate for each property that needs one. One syntax for the
   whole app: the field reads what the Visualitzador reads (`2x`, `x²`, `|x|`, `√x`, `x^2`, `**`, `Abs`, `cbrt`…), and
   also LaTeX, capital letters and `f(x,y) = …`; `frontend/visual-core.js` prints it in sympy syntax before the request.
   «Es llegeix» draws the formula as it was understood, so that `xy/x²+y²` is seen not to be `xy/(x²+y²)`. A formula it
   cannot read is reported at its field and nothing is sent. «Com es fa» says what to do, what a certificate is and what
   each status means; «Sintaxi» opens the rules. The fields have no example values (the old ones were answers).
3. The plot follows the property being edited: the paths typed are drawn (path 2 dashed) with $f$ along them for
   $t\to0^+$; a bound $G(r)$ is drawn against $\sup_{|x|=r}|f-f(0,0)|$ (or $|R|/r$ for differentiability) for
   $0<r\le0.5$, the range the checker samples; a direction is drawn as an arrow. «Fes servir aquest camí» copies the path
   dragged on the plot into the first empty path of the property. The plot never gives a verdict.
4. Submit. Each property comes back with a status (Demostrat, Plausible, No es compleix, No demostrat), a reason and the
   computations behind it, and what to do next: change $f$ («No es compleix»), or first the certificate («No
   demostrat»). A failed property shows what to review («Repassa:»). A formula that is not a function off the origin is
   told once, under the formula (`funcio_invalida`). Any edit withdraws the verdicts, also of a check
   still running. Verdicts are painted only on the
   challenge they were asked for; a draft of every challenge stays in the browser tab
   (`sessionStorage`).
5. Once every property passes, «Una solució» shows the authored example with its explanation.

## Properties and certificates

Twenty-nine property kinds (`domain/values/properties.py`), each with the certificate it needs:

| Certificate | Properties | What the student gives |
|---|---|---|
| none | same limit along every line, that limit equals $f(0,0)$, equal iterated limits, different iterated limits, some iterated limit does not exist, partials exist, some partial does not exist, every directional derivative exists, directional derivatives linear in the direction, crossed second derivatives differ | nothing |
| paths | the limit does not exist, $f$ is not continuous | 1 or 2 paths $(x(t),y(t))\to(0,0)$ as $t\to0^+$ |
| none (Tema 6) | $f$ is $C^2$ near the origin, the Lagrange condition holds, the gradient is or is not zero, strict conditioned minimum or maximum, no conditioned extremum, $q_{Hf}$ positive on $T_M$, $q_{Hf}\ge0$ in the whole plane (Tema 5), $q_{HF}$ null on $T_M$ or indefinite in the plane | nothing |
| two paths (Tema 6) | the origin is not a free local extremum | one path with $f>f(0,0)$ and one with $f<f(0,0)$ |
| paths, optional | $f$ is not differentiable | paths if needed; often decided without (a missing partial, or a directional derivative that is not $\nabla f\cdot v$) |
| radial bound | $f$ is continuous, $f$ is differentiable | $G(r)$ with $\lvert f(r\cos\theta, r\sin\theta)-f(0,0)\rvert\le G(r)$ (for differentiability, the same for the remainder) and $G\to0$ |
| direction | some directional derivative does not exist | $v=(u,w)$ |
| partial + path | a partial derivative is not continuous | which partial, and a path |

## How a verdict is reached (trust model)

- **Only one-variable limits are trusted.** sympy's two-variable limits are unsound: with the angle left free, the
  polar limit of $x^2y/(x^4+y^2)$ is 0, yet the limit does not exist. So partial and directional derivatives are
  limits of difference quotients in $h$, iterated limits are two one-variable limits, and a path reduces $f$ to a
  function of $t$. A limit of a rational function is computed exactly from its lowest terms, and
  that of an expression continuous at the point is its value there; every other sympy limit is
  cross-checked numerically, down to $10^{-1000}$, where limits as slow as $1/\log t$ begin to show.
- **Negative properties need witnesses.** "The limit does not exist" is shown by two paths with different limits, or
  one path without a limit, never by sympy alone.
- **Positive properties need a radial bound.** $G\to0$ is checked exactly. The inequality is sampled on a polar grid
  whose angles hug the axes, so that a curve such as $y=x^2$ is caught, and it is also checked exactly along fixed
  rays and along every path given anywhere in the submission. On lines at distances down to $10^{-40}$ the extremes of
  an algebraic $f$ are located, since a ridge along a curve is thinner than any grid. A point counts as a violation only
  with the exact value. Sampling makes the verdict **plausible**, not proved.
- **The domain is part of the proof.** A challenge asks for a function on the whole plane minus the origin.
  `deciders/definedness.py` lists what $f$ needs for that (denominators and logarithms, even roots, `tan`…) from the
  formula as typed, before sympy cancels anything. `deciders/signs.py` proves a condition from its shape, and
  `deciders/plane.py` decides it exactly for polynomials, also in $|x|$, $|y|$ and their roots: a pole at $x=1000$ or a
  hole at one point is found as well as one near the origin. When a condition stays open, no property passes.
- **Tema 6: extrema conditioned to $M=\{y=x^2\}$** (`deciders/conditioned.py`). $M$ is the same in every challenge
  (`VARIETY`) and the plot draws it. On $M$, $f$ is a function of one variable, $f(t,t^2)$: the sign of
  $f(t,t^2)-f(0,0)$ on each side is read from its first nonzero coefficient, a one-variable limit. The second
  derivatives are only computed for an $f$ built from operations that keep it smooth (polynomials, exp, sin, cos,
  tan, asin, quotients whose denominator is not 0 at the origin, $|u|^p u^k$ with $p+k>2$); any other $f$ stays
  undecided.

Statuses (`domain/values/verdict.py`):

| Status | Meaning | Passes |
|---|---|---|
| `ok` | Decided exactly | yes |
| `plausible` | Exact limits, but a sampled inequality or sampled directions | yes |
| `falla` | The property is shown false for this $f$, or $f$ is not a real function off the origin | no |
| `indeterminat` | Not decided: sympy cannot tell, the domain of $f$ is not proved, or the certificate is missing or proves nothing (shown as "No demostrat") | no |

The response reports `superat` (all properties pass) and `rigoros` (all are `ok`).

## Hardening

- Input is parsed with the shared whitelisted parser, never evaluated as Python, at most 300 characters per
  expression. Nested exponentials deeper than 2, numeric exponents above 1000, and constants outside
  $[10^{-6}, 10^6]$ are rejected with a reason (422), as are common slips such as `|x|` for `Abs(x)`.
- $f$ must be real on the whole plane minus the origin. For a condition that is
  neither proved nor decided a counterexample is looked for: sign changes on circles, isolated zeros at simple rational points and a 4096-angle sweep at three radii, each confirmed
  with exact values. A denominator that seems to touch 0 without crossing it, such as $1+\sin x$ or
  $2+\sin x+\cos y$, leaves $f$ undecided.
- Values are computed with 400 digits, after a check that they fit in memory (`exp(exp(1/r^2))` does not).
- sympy's "no limit" counts only when the numbers confirm it: the function must visibly keep oscillating, jumping or
  growing at every scale. An unbounded or oscillating answer is first retried on rewritten forms (expand, trigsimp,
  simplify). A finite limit that the numbers contradict is left undecided. Equality of limits is exact, with no
  tolerance.

## Ties to the notes

`reptes.yaml` maps every property kind to the items of `backend/teoria` that define it (`teoria_propietats`). Each
challenge cites the items it is about (`teoria`) and the items that already contain such a counterexample
(`teoria_reservada`, shown only with the authored example). Hints and explanations cite the notes, and the citations
become links to the PDF page. The server refuses to start if a challenge or a property cites an item that does not
exist (`SpecCatalog.check_theory`).

## Authoring a challenge

An entry of `reptes:` has `id`, `tema`, `titol`, `enunciat`, `propietats`, `teoria`, `teoria_reservada`,
`dificultat`, `pista`, `exemple` (`funcio`, `valor`, `certificats`) and `explicacio`. The tests run every authored
example through the checker, so a challenge whose own example does not pass fails CI.

## Execution

`SubmissionGrader` (`application/submission_grader.py`) parses the submission (cheap, on the event loop), then
`PoolPropertyChecker` decides each property in its own process of the server's `SympyCheckPool`, under the pool's
deadline per check (25 s). Decided verdicts are kept in a process-wide cache. `TUTOR_SYMPY_WORKERS` sets the number of
worker processes (default 1), `TUTOR_SYMPY_WORKER_MEMORY_MB` caps each one's memory on POSIX (default 256), and
`TUTOR_SYMPY_WARM_CACHE=1` decides every authored example at start-up.

## Endpoints

| Endpoint | Body | Returns |
|---|---|---|
| `GET /api/contraexemples` | — | Challenges with their properties |
| `GET /api/contraexemples/{id}` | — | Statement, hint, theory items, properties; the authored example for professors |
| `POST /api/contraexemples/{id}/comprova` | `{funcio, valor, certificats: {<property>: {camins, fita, direccio, parcial}}}` | `superat`, `rigoros`, `veredictes`; the example once passed |

The check endpoint is rate-limited per client, since each submission keeps sympy workers busy. Nothing is stored.

## Limits

- `plausible` is a sampled verdict, not a proof.
- sympy can fail to decide a limit that a human would settle; the student then sees `indeterminat` and may add or
  change a certificate.
- Known to stay undecided although they hold: `sqrt(x^2+y^2)^3` as a $C^2$ function, functions with a double
  exponential of $1/r^2$, and `max(0, 1-|y-x^2|/(x^4+y^4))` along $x=0$. `test_adversarial.py` keeps them with the other
  functions whose answer is known (more than 500).
- $f$ is one formula: a function in pieces is written with `|x|`, `sign`, `max` and `min`, and one that is not defined
  on a line, such as $x\sin(1/y)$, is refused even where the notes set it to 0 there.
- The set of properties is fixed; a new kind needs a decider in `domain/services/deciders/` and its definition in
  `teoria_propietats`.
