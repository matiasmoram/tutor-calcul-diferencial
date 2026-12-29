# Contraexemples

Code: `backend/core/counterexamples/`. Challenges: `backend/contraexemples/reptes.yaml`. Route: `#/contraexemples`.

Paths below are relative to the code directory named above, unless they start with `backend/` or `frontend/`.

## Purpose

The student builds the pathological function instead of reading it. A challenge asks for $f$ with properties at the
origin that look incompatible: partial derivatives but no continuity, the same limit along every line but no limit,
differentiable but not $C^1$, crossed second derivatives that differ. **No model is called**: every verdict is
computed with sympy.

## Student flow

1. Pick one of the 23 challenges (`#/contraexemples`, grouped by tema, with the difficulty as text and, in this browser
   tab, which ones are started or passed). A challenge is a workspace: on the sheet, the statement, the items of the
   notes it is about («Teoria:»), $f$ written by cases with its two fields, and the properties between rules; beside it,
   in the dock's **Gràfic** tab, the plot of the $f$ being written (`mountVisual` of the
   [Visualitzador](visualitzador.md)). «Comprova» is in the bar at the bottom of the sheet.
2. Write $f(x,y)$ off the origin and $f(0,0)$, plus a certificate for each property that needs one. One syntax for the
   whole app: the field reads what the Visualitzador reads (`2x`, `x²`, `|x|`, `√x`, `x^2`, `**`, `Abs`, `cbrt`…), and
   also LaTeX, capital letters and `f(x,y) = …`; `frontend/visual-core.js` prints it in sympy syntax before the request.
   «Es llegeix» draws the formula as it was understood, so that `xy/x²+y²` is seen not to be `xy/(x²+y²)`. A formula it
   cannot read is reported at its field and nothing is sent. «Com s'escriu i com es comprova» opens what a certificate
   is, what each status means and the rules of the syntax. A property with nothing to write says «Es comprova sola». The
   plot shows its controls once there is an $f$ to draw. Only the field of $f$ shows an example, a formula that is no
   answer («p. ex. x^2 + y^2»).
3. The plot follows the property being edited: the paths typed are drawn (path 2 dashed) with $f$ along them, or the
   partial derivative the property is about, for $t\to0^+$; a bound $G(r)$ is drawn against $\sup_{|x|=r}|f-f(0,0)|$ (or
   $|R|/r$ for differentiability) for $0<r\le0.5$, the range the checker samples; a direction is drawn as an arrow. «Fes
   servir aquest camí» copies the path dragged on the plot into the first empty path of the property; it shows only
   while that path is on the plot. The curve $M$ of Tema 6 is drawn even before there is an $f$. The plot never gives a
   verdict.
4. Submit. Each property comes back with a status on its own line (Demostrat, Plausible, No es compleix, No demostrat),
   and below it a reason and the computations behind it, and what to do next: change $f$ («No es compleix»), or first
   the certificate («No demostrat»). A failed property shows what to review («Repassa:»), leaving out what the top of
   the sheet links already. A formula that is not a function off the origin is told once, under the formula
   (`funcio_invalida`). Results are written in their places on the sheet (`cePinta`): the fields, the open folds and the
   plot stay as the student left them, and the bar says which properties are missing. An expression that the server
   refuses (422) is reported beside its own field, which takes the focus: the error names it in `camp`. Any edit
   withdraws the verdicts, also of a check still running. Verdicts are painted only on the challenge they were asked
   for; a draft of every challenge stays in the browser tab (`sessionStorage`).
5. Once every property passes, «Una solució» shows the authored example, written as mathematics, with its explanation,
   and the primary button becomes «Repte següent»: the next challenge of the list that is not passed, or «Torna a la
   llista» when all are.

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

- **Only one-variable limits are trusted.** sympy's two-variable limits are unsound: with the angle left free, the polar
  limit of $x^2y/(x^4+y^2)$ is 0, yet the limit does not exist. So partial and directional derivatives are limits of
  difference quotients in $h$, iterated limits are two one-variable limits, and a path reduces $f$ to a function of $t$.
  Rules come first, and they are exact (`_exact_limit` in `deciders/one_variable.py`): the first term of a rational or
  analytic function and of their products and powers, the value of an expression continuous at the point, a bounded
  factor or a logarithm times a power of $t$ that tends to 0, and the limit of a sum, a product, a power, an exponential
  or an arctangent from those of its parts. Any other limit is sympy's, checked against the numbers at $t=10^{-9}$ and
  $10^{-12}$ and, when these are not yet near it, at $10^{-1000}$, where limits as slow as $1/\log t$ begin to show.
  With `Abs`, `sign`, `floor`, `Max` or `Min` each side is taken alone, and every jump or choice that is constant near 0
  is replaced by its value. An infinite limit has a sign only when it is known, and is never used as a value. The sign
  of an expression near 0 is that of its factors, of its lowest power, or of an exact limit.
- **"Near 0" is a symbol, not a sample.** In the iterated limits and the crossed derivatives the variable that goes last
  is `SMALL` or its opposite, a number below every constant of the formula: $\operatorname{sign}(y)\max(0,x^2-1/100)$ is
  0 there. A corner or a jump that is crossed at values of it as near 0 as one likes, as in
  `floor(1/(x^2+y^2)+x)`, leaves the property undecided.
- **A family of lines is one formula per sector.** Along $y=mx$ the special slopes are the real roots, isolated exactly,
  of the polynomials in $m$ that decide the leading terms, those of the first Taylor term for a sum such as $\sin y-2x$
  (`deciders/directions.py`). Each of them is tried, and one line in each sector between them. "Every line" is `ok` only
  when the list is complete and the limit for a generic $m$ equals the common one; an answer that is missing or cannot
  be compared leaves the property undecided. One exception stays `plausible`: every directional derivative exists in all
  those directions, but sympy cannot compute it for a generic one.
- **Powers are read as the student writes them.** $x^{p/q}$ with $q$ odd is the real root, for $x<0$ too. The rule is
  applied from the innermost power outwards on the formula as typed (`computed` in `deciders/context.py`), before sympy
  joins exponents: $(x^{2/3})^{3/2}$ is $|x|$, not $x$.
- **A path is a curve of the plane.** `deciders/paths.py` asks that both components be real for every small $t>0$, tend
  to 0 and not stay at the origin. Otherwise the certificate proves nothing.
- **Negative properties need witnesses.** "The limit does not exist" is shown by two paths with different limits, or
  one path without a limit, never by sympy alone.
- **Positive properties need a radial bound.** $G\to0$ is checked exactly. Then $f$ must tend to its value along curves,
  as an exact limit: every path given anywhere in the submission, the ray $(2t,t)$, and the curves where a part of $f$
  is 0 (`deciders/ridges.py`: the factors of every sum inside $f$, in a denominator, an exponent, `Abs`, `Max` or
  `Min`), because a ridge thinner than any grid runs along one of them. So must it along the special slopes, a ray in
  each sector between them (one every 7.5° when the list is not complete), some fixed rays, and the curves $y=cx^2$,
  $y=cx^3$, $y^2=\pm x^3$, $y^3=\pm x^4$ and their mirrors. A limit that is not computed leaves the bound undecided: a
  small value is not 0, since $(xy/r^2)^{200}$ is $2^{-200}$ on $y=x$. The inequality is sampled on a polar grid whose
  angles hug the axes, beside those zero curves at distances $10^{-3}$, $10^{-12}$ and $10^{-18}$, and at the extremes
  of an algebraic $f$ on lines at distances down to $10^{-40}$. Beside a zero curve $f$ must lose a tenth of its size
  between the last two distances, or be 0; otherwise, and when $f$ has more than 12 parts that are 0 at the origin, the
  bound is left undecided. A point counts only with the exact value; one where $f$ or $G$ cannot be computed leaves the
  bound undecided. Sampling makes the verdict **plausible**, not proved.
- **The domain is part of the proof.** A challenge asks for a function on the whole plane minus the origin.
  `deciders/definedness.py` lists what $f$ needs for that (denominators and logarithms, even roots, `tan`…) from the
  formula as typed, before sympy cancels anything. `deciders/signs.py` proves a condition from its shape, and
  `deciders/plane.py` decides it exactly for polynomials, also in $|x|$, $|y|$ and their roots: a pole at $x=1000$ or a
  hole at one point is found as well as one near the origin. A power $u^v$ with a variable exponent needs $v>0$ wherever
  $u=0$: $|x|^{|y|}$ is defined, and $|x|^{x^2}$ is not ($0^0$). When a condition stays open, no property passes.
- **Tema 6: extrema conditioned to $M=\{y=x^2\}$** (`deciders/conditioned.py`). $M$ is the same in every challenge
  (`VARIETY`) and the plot draws it. On $M$, $f$ is a function of one variable, $f(t,t^2)$: the sign of
  $f(t,t^2)-f(0,0)$ on each side is read from its factors or from its first nonzero coefficient, a one-variable limit; a
  side where it is always 0 is an extremum that is not strict. The second derivatives are only computed for an $f$ built
  from operations that keep it smooth: polynomials, exp, sin, cos, tan, asin, quotients whose denominator is not 0 at
  the origin, powers above 2 of $|u|$, or of $u$ with its sign or its positive part, powers above 1 of a $u\ge0$, and
  $\cos w$ and $\sin(w)/w$ with $w^2$ smooth, as $w=\sqrt{x^2+y^2}$. They are taken on a formula without corners that
  has the same second derivatives at the origin (`_smooth_form`): sympy differentiates $|x|\operatorname{sign}(x)$,
  which is $x$, and gets 0 at $x=0$. Any other $f$ stays undecided.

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
  expression. What is not one real expression (`x,y`, `sin`, `1,5*x`) is rejected with a reason and the name of its field
  (422), as are common slips such as `|x|` for `Abs(x)` and nested exponentials deeper than 2.
- Sizes are bounded before sympy computes anything (`backend/core/shared/math/sizes.py`), from the logarithm of each
  number: one outside $[10^{-6},10^6]$, a product or power of numbers outside $[10^{-12},10^{12}]$, or an exponent
  outside $[1/1000,1000]$ is a 422. `(9**999)**999` is never computed. This runs on the event loop; everything slower
  runs in the worker, under its deadline.
- Paths are read only for the properties that the challenge asks for.
- $f$ must be real on the whole plane minus the origin. For a condition that is neither proved nor decided a
  counterexample is looked for: sign changes on circles, isolated zeros at simple rational points and a 4096-angle sweep
  at three radii, each confirmed with exact values. A denominator that seems to touch 0 without crossing it, such as
  $1+\sin x$ or $2+\sin x+\cos y$, leaves $f$ undecided.
- Values are computed with hundreds of digits, after a check that they fit in memory (`exp(exp(1/r^2))` does not).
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

An entry of `reptes:` has `id`, `tema`, `titol`, `enunciat`, `propietats`, `teoria`, `posa_a_prova` (optional: the
result of `teoria` whose limits it shows, that links to it), `teoria_reservada`,
`dificultat`, `pista`, `exemple` (`funcio`, `valor`, `certificats`) and `explicacio`. The tests run every authored
example through the checker, so a challenge whose own example does not pass fails CI.

## After changing the checker

Two things rest on its verdicts, besides the tests of the authored examples:

- `contraexemples/ja_resolts.json`: which challenges are solved by the functions that quizzes, documents, exercises, proofs and
  other challenges print, so that «I ara?» does not send there who has just read the answer, and «Repte
  següent» leaves it for the end. Nothing notices by itself that
  the checker has changed. After any change in `domain/services/deciders/` run
  `uv run python scripts/find_shown_solutions.py --tot` (some three minutes) and look at the
  diff: one line per function, so it says which verdicts are new. A stricter checker only leaves out fewer challenges; one
  that accepts more, without this, would offer a challenge already solved.
- After changing or adding a challenge, the same script without `--tot`: it notices by the properties asked for.

## Execution

`SubmissionGrader` (`application/submission_grader.py`) parses the submission (cheap, on the event loop), then
`PoolPropertyChecker` decides each property in its own process of the server's `SympyCheckPool`, under the pool's
deadline per check (25 s). Decided verdicts are kept in a process-wide cache; a time-out or a failed
check is not. `TUTOR_SYMPY_WORKERS` sets the number of worker processes (default 1), `TUTOR_SYMPY_WORKER_MEMORY_MB` caps
each one's memory on POSIX (default 256), and `TUTOR_SYMPY_WARM_CACHE=1` decides every authored example at start-up.

## Endpoints

| Endpoint | Body | Returns |
|---|---|---|
| `GET /api/contraexemples` | — | Challenges with their properties |
| `GET /api/contraexemples/{id}` | — | Statement, hint, theory items, properties; the authored example for professors |
| `POST /api/contraexemples/{id}/comprova` | `{funcio, valor, certificats: {<property>: {camins, fita, direccio, parcial}}}` | `superat`, `rigoros`, `veredictes`; the example and `seguir` (where to go next, [architecture.md](architecture.md), Connections) once passed |

The check endpoint is rate-limited per client, since each submission keeps sympy workers busy. Nothing is stored.

## Limits

- `plausible` is a sampled verdict, not a proof.
- sympy can fail to decide a limit that a human would settle; the student then sees `indeterminat` and may add or
  change a certificate.
- A bound can pass as plausible for a false property when the ridge is on a curve that is not looked at: the zeros of a
  sum that is neither a polynomial of degree at most 24 nor affine in $x$ or $y$ (as $\sin y-x^2-x^3$), or a ridge that
  is not on the zeros of a part of $f$, such as that of $2ye^{-1/r^2}/(y^2+e^{-2/r^2})$, which is 1 on $y=e^{-1/r^2}$. A
  bound that hardly decreases, such as $r^{1/100}$, hides more: then a cusp $x^p=y^q$ other than those above, or a
  narrow sector whose special slopes are not all known, may pass too.
- Known to stay undecided although they hold. As $C^2$ functions: $e^{-1/r^2}$, $\sqrt[3]{x^6}$, $x^4y/r^2$,
  $(e^{r^2}-1)/r^2$, $xyr^2\log r^2$. Extrema where the leading term oscillates through 0: $x\sin(1/r^2)$,
  $x^2(1+2\sin(1/r^2))$. `floor(1/r^2)` in an iterated limit. The same limit along every line for a power with a
  variable exponent ($(r^2)^{r^2}$, $2^{1+xy}$), for a `floor` or `max` that chooses by the slope, and for
  `max(0, 1-|y-x^2|/(x^4+y^4))` along $x=0$. Denominators such as $e^x-1-x+y^2$ and $x^2e^y+y^2e^x$, and $\arcsin(x/(1+|x|))$,
  whose domain is not proved. Functions with a double exponential of $1/r^2$. `test_adversarial.py` keeps more than 600
  functions whose answer is known, and `test_false_assumptions.py` those that a false assumption of the checker once let
  through.
- $f$ is one formula: a function in pieces is written with `|x|`, `sign`, `max` and `min`, and one that is not defined
  on a line, such as $x\sin(1/y)$, is refused even where the notes set it to 0 there.
- The set of properties is fixed; a new kind needs a decider in `domain/services/deciders/` and its definition in
  `teoria_propietats`.
