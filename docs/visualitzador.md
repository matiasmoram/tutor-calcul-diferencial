# Visualitzador

One plot for functions of two variables, maps $F:\mathbb{R}^2\to\mathbb{R}^2$ and sets of the plane. It opens as a page
(`#/visual`), in the **Gràfic** tab of the study dock (tutor, Troba l'error, Cert o fals), and beside the form of each challenge of
[Contraexemples](contraexemples.md). Everything runs in the browser: no endpoint, no model, nothing stored.

The UI says it is numerical: «El càlcul és numèric: orienta, no demostra.»

## Files

| File | What it does |
|---|---|
| `frontend/visual-core.js` | `Vis`: the parser of formulas as students type them, evaluation with exact first and second derivatives (forward mode, no symbolic algebra), printers (app syntax, sympy, TeX), sampling and level curves, and the numerical studies (limits, directional derivatives, critical points, extrema on a set, windows). No DOM, no libraries. |
| `frontend/visual-latex.js` | `Vis.latex`: reads the statement of an exercise (LaTeX) and gives the options of the plot. |
| `frontend/visual-map.js` | `Vis.createMap`: the canvas map (equal units on both axes, pan, zoom, drag, keyboard, touch). |
| `frontend/visual-3d.js` | `Vis.create3d`: the surface, with Plotly's gl3d bundle loaded the first time a surface is shown. |
| `frontend/visual.js` | `mountVisual`, `visualForExercise`, `viewVisual`, `visualLink`. |
| `frontend/estudi.js` | `muntaEstudi`: the study dock, with the plot and the notes beside the work, and what a citation opens. |
| `frontend/visual.css` | Layout and look, with the tokens of `style.css`. |
| `scripts/frontend/visual-*.test.mjs` | Node tests of `visual-core.js` and `visual-latex.js`: `node --test scripts/frontend/visual-core.test.mjs scripts/frontend/visual-latex.test.mjs`. |

## What the student sees

- **Formula.** One field. It reads `2x`, `xy`, `x²`, `|x|`, `√x`, `sin x`, `sin²x`, `ln`, `tg`, `arctan`, implicit
  products, a decimal comma and `**`; `x^(1/3)` and other odd roots are the real ones (as in Contraexemples). A pair
  `(x²y, xy²)` is a map. Errors are in Catalan and point at the place; the last valid drawing stays, faded.
  Other letters are parameters with a slider (`a`, `b` of $ax^2+by^2$).
- **Chips** for a function: **Nivells** (level curves, the curve through the point in red, levels that the student
  types), **Límit** (a path through $a$ with a handle; family recta, paràbola, $x=my^2$; the strip shows $f$ on the path
  on both sides of $t=0$; «Cercles» shows $\sup|f-L|$ on circles), **Derivades** (direction $u$ with a handle; the strip
  shows $t\mapsto f(a+tu)$; «Pla tangent» draws the plane and lets the strip show the error of the plane), **Extrems**
  (restrictions, the region, $f$ along its boundary, the point snaps to the boundary). A map has no chips: domain with
  its grid and a small square, image of both, «DF(a)» and «det JF = 0» on request. A set without $f$ shows the set.
- **Corbes / Superfície.** In the dock one at a time; on the page side by side when there is room. The point of the map
  is a red ring on the surface, projected with the camera: dragging does not redraw the surface.
- **Values.** Only $f$ at the point. Gradient, slope, Hessian, Jacobian, critical points, candidates and conclusions are
  under «Més», one button each. Once an exercise is finished each button first asks «Què creus que veuràs?» (the answer stays in the
  page, «Salta» skips it).
- **Cita al missatge** (dock) writes a sentence with the numbers on screen into the tutor's box, never sends it.

Colours: level curves from `--c1` (low values) to `--c3` (high), on a fill from a 22 % tint of `--blue` (low) to the
sheet (high); the point, the curve through it and the gradient in `--point`; paths and constraints in `--ink` (path 2
dashed); everything else in the text inks. Contrast of every curve with every fill: at least 3.7:1 (light) and 4.8:1
(dark).

## Beside an exercise: the study dock

`muntaEstudi({ host, tema, visual, teoria, reservat, tabs, accions })` builds one dock (`estudi`) for the tutor,
Troba l'error and Cert o fals. **Visualitza** opens the plot of the exercise (in Cert o fals, of the statement whose button
was pressed) and **Teoria** the notes: first the results the tutor works with or that were cited, below every result of
the topic, with a search. The place, the draft and the marks stay as they were. A citation («Teorema 12 del Tema 3»)
opens that exact result in the dock, or in a dialog on the pages without one; with Ctrl or the middle button it is a link
to the PDF.

What it must not give away:

- While the exercise is not finished (tutor: `progres.tancat`; the others: not corrected) the plot is mounted with
  `reveal: "work"`: only $f$ itself (the formula, its curves and surface, the value at the point, the graph on the path or
  in the direction the student chooses) and nothing computed from its limits or derivatives: no value of the limit on a
  path, «Cercles», «Fita», tangent plane or its error, «DF(a)», «det JF = 0», $f$ along the boundary, gradient, Hessian,
  Jacobian, critical points, candidates or conclusion. When the work is corrected, `api.set({ reveal: "ask" })`; going back
  to `"work"` (another document) takes away everything that had been shown.
- In Troba l'error › Teoremes the original text of the result is the answer key (`reservat`): until the correction it is
  not listed, and its citations are plain text.
- The dock is closed on arrival. In a few exercises the drawing is itself the question (t2-12b, t4-6d, t4-10, t5-9a).

The API does not say which results an exercise of Troba l'error or a statement of Cert o fals is about before the
correction, so there the dock offers the topic's list and does not suggest one.

## Opening from an exercise

`visualForExercise(ex)` (= `Vis.latex.forExercise`) returns the options or `null` when there is nothing concrete to draw.
It reads every definition $f(x,y)=\dots$, $F(u,v)=(\dots,\dots)$, $F_1$, $F_2$, $(r,\varphi)\mapsto(\dots)$, with variables
$(x,y)$, $(s,t)$, $(u,v)$, $(r,\varphi)$; functions by cases (the value at a point, a curve where it is defined apart, a
set of the statement: indicator functions), limits, points of the prose ($a=(1,0)$, «en el punt $(4,1)$»,
$\frac{\partial f}{\partial y}(1,1)$, $F(2,1)$), directions ($\mathbf v=(2,1)$), sets $\{(x,y)\mid\dots\}$,
$[a,b]\times[c,d]$, bare equations and inequalities, parameters with their range ($a,b\in\mathbb{R}^+$), the levels a
statement names, and $\gamma(t)$. It skips what it cannot read: functions of three variables, abstract functions, integrals,
the points of a question about the inverse. The chip is chosen from the statement (limit, differentiability, extrema…).

On the 333 exercises of temes 1-6, 157 open a plot. The other 176 have three variables, an abstract function or nothing to
draw. The 157 were compared with their statements one by one, and their values, first and second derivatives, level
curves, critical points and Jacobians with sympy (about 47,000 comparisons).

## Numerical studies (visual-core.js)

- **Limit at $a$** (`Vis.limit`): paths (lines, curves $y=\pm m t^k$ and $x=\pm m t^k$ with $k=2,3$, and curves tangent to oblique lines),
  both sides, sampled at $t=10^{-2},\dots,10^{-8}$; a path *settles* when three samples in a row agree to $10^{-3}$
  relative. States: `camins` (two paths settle at different values), `existeix` (all agree on $L$ and
  $\sup_{|x-a|=r}|f-L|$ shrinks), `evitable` (the same, and $f(a)\neq L$), `dubtos` (paths agree but the circles do not
  shrink, or a quarter of the paths do not settle), `inestable`, `nodef`. $L$ is the common value of the paths, never
  $f(a)$. Known blind spot: a path flatter than every power ($y=e^{-1/x^2}$) is not tried.
- **Critical points** (`Vis.critical`): Newton with the exact Hessian from a grid of seeds, within 400 ms. A point is
  degenerate when the smallest eigenvalue is not larger than its own variation at $10^{-3}$ of the window; more than 8
  degenerate points, or 3 in line, means a curve of critical points and no list.
- **Extrema on a set** (`Vis.candidates`): interior critical points, Lagrange points on each boundary curve, corners and
  singular points. Bounded if the set does not reach the edge of a window three times larger; a strict inequality opens
  the set only where its curve meets the rest; $f$ constant on a curve is reported as such; a candidate is called máxim or
  mínim only if no sampled point of the set does better.

## Links and the page

`visualLink(params)` builds `#/visual?f=…&a=…&fa=…&g=…&mode=…` (`g`: constraints separated by `;`; `F1`, `F2` for a map).
The old links `#/visual/explorador?f=&g=`, `#/visual/punt?f=&a=&fa=` and `#/visual/canvis?F1=&F2=` still open. The page
writes its state into the URL with `history.replaceState` (no new history entry), so a reload or a link keeps it, and a
change of theme only repaints.

## Component

`mountVisual(container, opts)` with `opts = { f, a, fa, pieces, constraints, curves, map, paths, direction, bound, params,
labels, mode, compact, readOnly, reveal, source, actions, onChange, onError, others, examples }` returns
`{ set, state, cite, path, resize, focusPoint, snapshot, destroy, node }`. `path()` gives the path on screen in app syntax
and in sympy syntax. One WebGL context at a time: a new surface releases the previous one.

## Libraries

Plotly 3.1.1, gl3d bundle (437 KB brotli instead of 1.09 MB of the full bundle), from cdnjs with Subresource Integrity,
loaded only when a surface is shown. math.js is no longer used. Without a connection the map, the strips and every number
still work; only the surface says «No s'ha pogut carregar la superfície. Comprova la connexió.»

## Limits

Everything is floating point: a limit «sembla» to exist, a function «seria» differentiable. The rigorous checker is
[Contraexemples](contraexemples.md).
