# The interface

Read this before changing anything in `frontend/`. It is the project's design skill: what the app should look like, the
parts it is built from and the checks a change has to pass. (`.claude/` is git-ignored, so it lives here.)

## Who uses it, and when

One student, alone, usually at night, stuck on an exercise, reading long mathematics, often on a phone with the notebook
beside it. The tool should get out of the way: the statement at hand, one clear next step, nothing that moves without a
reason.

## Direction: the sheet, the desk and the red pen

- **The sheet** (`--sheet`) is a page of the problem collection: white, square corners, numbers hanging in the margin.
  Everything the student reads or writes is on it. **The desk** (`--ground`) is what surrounds it: tools, notes, plots.
  In the dark it is the same desk in navy, not black.
- **Two voices.** The course speaks in STIX Two Text (statements, notes, titles); the app speaks in Fira Sans (controls,
  messages, corrections). KaTeX is scaled to match the x-height of each.
- **The red pen** is the one flourish: the ring drawn around the exercise in hand (or the result, in the map), and the marks of a
  correction. Red means nothing else, except destructive or failed. Blue is for what can be pressed or is chosen.
- Space and one hairline (`--rule`) separate things. No cards, no gradients, no glass, no emoji, no decorative icons.
  Shadows only under what really floats: menu, dialog, drawer, the «Marca com a error» button.

## Tokens

They are all in `:root` of `style.css`; the other two sheets only use them. A colour, size, radius or duration that is not
a token needs a reason written next to it.

| What | Tokens |
|---|---|
| Colour | `--ground --sheet --ink --ink-2 --blue --red --amber --green --marker`; tints and rules are derived with `color-mix` |
| Plot | `--c0`…`--c5` (low level strong, high level faint), `--point` |
| Type | `--fs-13` (smallest allowed) … `--fs-36`; `--lh-ui --lh-course --lh-title`; `--measure` is the longest line |
| Space | `--s1` 4 px … `--s8` 64 px; `--gutter`, and `--margin-col` for the hanging numbers |
| Shape | `--r-control` 4 px, `--r-panel` 8 px, sheets have none |
| Touch | `--hit`: 36 px with a mouse, 44 px on a touch screen |
| Motion | `--t-fast` for hover and press, `--t-move` with `--ease` for what opens or arrives; both 0 with reduced motion |

The dark theme follows the system and only redefines the colours.

## Components

- **Buttons.** One `.btn.primary` per screen: the next step. `.btn` for the rest, `.quiet` inside other controls,
  `.link-btn` for what is almost text. A disabled button stays readable; a busy one says what it is doing in words.
- **`.seg`** is one choice among a few; **`.tabs`** changes what is below; **`summary`** has the same chevron everywhere.
- **Verdicts** are a word, an icon and a colour, always the three (`verdicte()` in `errades.js`).
- **Lists** are rows on the sheet: the label in blue if it opens something, the state on the right in `--ink-2`.
- **Workspaces** (tutor, Troba l'error, a quiz of Cert o fals, Contraexemples) fill the window: the sheet scrolls, the bar with the primary action
  stays at the bottom, the dock is beside it or, under 900 px, a drawer.
- **States.** Every list and every load has: loading (`carregant()`), empty (what is missing and what to do), error (what
  happened and a way out). A wait of more than a few seconds says how long it usually takes.

- **The map of the course** (`mapa-dibuix.js`) is a drawing on the sheet, with the notes of what is chosen on the desk (under it
  below 900 px). Its marks are the one exception to `--hit`: the nearest one takes the tap, and the list under the drawing has
  the same links.

## Citations

Wherever the course names a result or an exercise («Definició 3», «teorema de Weierstrass», «exercici 5(b)») it is a link, with
the same look and behaviour on every page. All of it is in `cites.js`.

- **Look**: `.cita`, blue with a dotted underline. A name without number is a link only the first time in each text.
- **Press or tap**: the result opens beside the work, in the dock, or in a dialog on the pages without one. The place is not lost.
- **The quick look**: 350 ms with the mouse on it, or reaching it with Tab, shows its statement in a panel. The mouse can go into
  the panel; Esc closes it and nothing else; there is none on a touch screen. A long statement is cut, and says so. Any element
  with `data-cita="T6.3"` has it, like the buttons that name one result.
- **To paint a text of the course**: `linkCitations(node, tema)` after `math()`, once the page has waited for `ensureCites()`.
  Never on what the student wrote.
- **What stays as text**: the title of the page itself, the text of a row or button that is already a link, an item inside its own
  text, and `resultatReservat`, the result that is the answer key of the work on screen (Troba l'error of a result, Ordena).
- **In a paragraph to be marked** (`citaMarcable`) it has no address, so that a long press selects its words. Dragging over it
  selects, a double click selects its word, and Enter opens it.

`node --test scripts/frontend/cites.test.mjs` reads the whole course and fails if a citation leads nowhere. If it is a mistake of
the text, correct the text; if it is not a citation, add it to `AVISOS` in `contingut.mjs` with its reason.

## Connections

The activities lead to each other in three ways, all in `connexions.js`. Each appears once, where it is needed, in few words, and
only when there is something ready.

- **«Repassa»**, `repassa(id, why)`: after a mistake, the result it breaks and in what («A l'afirmació li falta una hipòtesi»).
  It is a line of `.xips`, whose results look and open like a citation. When the data does not say which result it is,
  there is nothing: never the likely one. Of a step of Troba l'error the sheet only says what it rests on, and that is what the
  line says («Aquest pas es recolza en»).
- **«I ara?»**, `iAra(seguir, activity, id)`: at the end of an activity, at most two ways on, each to a different activity and with
  its reason. The server says them in order; the page leaves out what is done in this tab and writes the rest. It is not
  «recommended for you»: it follows from what was just done.
- **«Per practicar-ho»**, `perPracticar(id)`: one line under a result, the same in Teoria, in the map and in a card of the dock.
  Several things of a kind are a button with how many, that shows their names. From a work half done they open in another tab.

What is asked for before time is not hidden by the page: the server does not send it ([architecture.md](architecture.md),
Connections). To add an activity: its words and address in `connexions.js`, and its place in the order in `core/connections`.

## Mathematics

- Course text at 18 px with 1.55 of leading and at most `--measure` wide.
- A display formula scrolls inside its own box. The box that has `overflow-x: auto` also has `overflow-y: hidden`: KaTeX
  overhangs by a pixel or two and would show a vertical scrollbar.
- Never style, unscoped, a class that KaTeX uses (`inner base tag rule text root accent op`…).
- Student and model text goes through `el()` and `math()`, never through `innerHTML`.

## Before you finish

1. 390, 768, 1024 and 1440 px, light and dark, looking at the screenshots. The page never scrolls sideways.
2. Text at 4.5:1 or more on every ground it can fall on (also `--tint-ground`), control outlines at 3:1.
3. Everything with the keyboard, with a visible focus ring; the focus never lands behind a bar or on a hidden page.
4. Targets of 44 px on a touch screen. Colour is never the only signal.
5. Nothing moves while an answer arrives: the conversation stays at its last line when the box or the head change height.
6. Motion only where it shows what changed: 150 to 250 ms, `transform` and `opacity`. The ring being drawn is the exception.
7. Catalan, short and concrete. A button says what it does; an error, what happened and what to do; `…` for what is running.
8. No dead rules. Raise the `?v=` of the assets in `index.html`.

## Sources

Read in December 2026 and distilled in our own words; nothing was copied or installed.

- [anthropics/skills, `frontend-design`](https://github.com/anthropics/skills/tree/main/skills/frontend-design) (Apache 2.0,
  the skill's `LICENSE.txt`): choose from the subject, spend the boldness in one place, the list of generic looks to avoid.
- [vercel-labs/web-interface-guidelines](https://github.com/vercel-labs/web-interface-guidelines) (MIT): focus, forms,
  touch, long content, theme colour and most of the checklist.
- [pbakaus/impeccable](https://github.com/pbakaus/impeccable) (Apache 2.0): a tool should disappear into its task;
  the same component vocabulary on every screen; every control with all its states.
- [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) (MIT): the order of
  priorities, with accessibility and touch before style, and the touch and contrast thresholds.
- [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) (MIT): keep the item in hand identifiable and the work
  usable with the keyboard open; keep drafts after an error.
