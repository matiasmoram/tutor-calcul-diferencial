"use strict";

/* The Visualitzador: one plot for functions of two variables, maps F: R² → R² and sets, mounted in a page or inside an
   exercise. mountVisual(container, opts) is the component; viewVisual() its full page (#/visual); visualForExercise() what
   an exercise opens with; visualLink() a link to the page. The mathematics is in visual-core.js (Vis), the reader of
   statements in visual-latex.js, the canvas map in visual-map.js and the surface in visual-3d.js.

   The picture and the value of f at a point are always there. Everything that answers an exercise (gradient, Hessian,
   kinds of points, candidates, conclusions) waits for a click, and says that it is numerical. */

(() => {
  const PAIR = ["x", "y"];
  const MODES = [["nivells", "Nivells"], ["limit", "Límit"], ["derivades", "Derivades"], ["extrems", "Extrems"]];
  const times = (m, power) => ({ 0: "0", 1: power, "-1": `-${power}` })[m] ?? `${m}*${power}`;
  const FAMILIES = [
    { id: "recta", label: "Recta", at: (t, m) => [t, m * t], x: "t", y: (m) => times(m, "t") },
    { id: "parabola", label: "Paràbola", at: (t, m) => [t, m * t * t], x: "t", y: (m) => times(m, "t^2") },
    { id: "parabola2", label: "x = m·y²", at: (t, m) => [m * t * t, t], x: (m) => times(m, "t^2"), y: "t" },
  ];
  const NOTE = "El càlcul és numèric: orienta, no demostra.";
  const REGION_TEXT = { "màxim": "màxim", "mínim": "mínim", suprem: "suprem (no s'assoleix)", "ínfim": "ínfim (no s'assoleix)" };

  /* ---------- small helpers ---------- */

  function h(tag, attrs = {}, ...children) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k === "text") n.textContent = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) if (c != null && c !== false) n.append(c);
    return n;
  }
  const texNode = (src) => {
    const s = h("span", { class: "vz-tex" });
    if (window.katex) { try { window.katex.render(src, s, { throwOnError: false }); return s; } catch { /* plain text below */ } }
    s.textContent = src;
    return s;
  };
  const button = (text, onclick, cls = "btn small") => h("button", { type: "button", class: cls, text, onclick });
  const check = (label, on, change) => {
    const i = h("input", { type: "checkbox" });
    i.checked = on;
    i.addEventListener("change", () => change(i.checked));
    return h("label", { class: "vz-check" }, i, h("span", { text: label }));
  };
  const txt = (v, d) => Vis.text(v, d), pl = (v, d) => Vis.plain(v, d);
  const point2 = (p, d = 2) => `(${txt(p[0], d)}; ${txt(p[1], d)})`;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const splitTop = (s) => { const out = []; let d = 0, last = 0; for (let i = 0; i < s.length; i++) { if ("([{".includes(s[i])) d++; else if (")]}".includes(s[i])) d--; else if (s[i] === "," && d === 0) { out.push(s.slice(last, i)); last = i + 1; } } out.push(s.slice(last)); return out; };

  /* ---------- strip: a small plot under the map ---------- */

  function drawStrip(canvas, spec) {
    const r = canvas.getBoundingClientRect(), dpr = Math.min(window.devicePixelRatio || 1, 2), t = Vis.theme();
    canvas.width = Math.round(r.width * dpr); canvas.height = Math.round(r.height * dpr);
    const c = canvas.getContext("2d"), w = r.width, hh = r.height;
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, w, hh);
    if (!spec || !w) return null;
    const { curves, log } = spec;
    const all = curves.flatMap((k) => k.y.filter(Number.isFinite));
    const fin = all.filter((v) => !log || v > 0);
    c.font = `400 13px ${t.font}`;
    if (!fin.length) {
      c.fillStyle = t.ink2; c.textAlign = "center"; c.textBaseline = "middle";
      c.fillText(spec.empty || "Sense dades", w / 2, hh / 2);
      return null;
    }
    const L = (v) => (log ? Math.log10(v) : v);
    // A spike next to a point where f is not defined must not flatten the rest.
    const sorted = fin.map(L).sort((p, q) => p - q), qn = (u) => sorted[Math.round(u * (sorted.length - 1))];
    let lo = qn(0.02), hi = qn(0.98);
    if (spec.range) [lo, hi] = spec.range;
    if (hi - lo < (log ? 0.8 : 0.5)) { const mid = (lo + hi) / 2; lo = mid - (log ? 0.5 : 0.25); hi = mid + (log ? 0.5 : 0.25); }
    const pad = 0.1 * (hi - lo);
    lo -= pad; hi += pad;
    const x0 = 46, x1 = w - 10, y0 = 8, y1 = hh - 24;
    const xs = curves.flatMap((k) => k.x);
    const a = Math.min(...xs.map(L).filter(Number.isFinite)), b = Math.max(...xs.map(L).filter(Number.isFinite));
    const X = (v) => x0 + ((L(v) - a) / (b - a || 1)) * (x1 - x0), Y = (v) => y1 - ((clamp(L(v), lo - pad, hi + pad) - lo) / (hi - lo)) * (y1 - y0);
    c.strokeStyle = t.ink; c.lineWidth = 1; c.globalAlpha = 0.25;
    c.beginPath();
    for (const v of [lo, (lo + hi) / 2, hi]) { const y = y1 - ((v - lo) / (hi - lo)) * (y1 - y0); c.moveTo(x0, y); c.lineTo(x1, y); }
    if (spec.zero != null && spec.zero >= a && spec.zero <= b) { const x = x0 + ((spec.zero - a) / (b - a || 1)) * (x1 - x0); c.moveTo(x, y0); c.lineTo(x, y1); }
    c.stroke(); c.globalAlpha = 1;
    c.fillStyle = t.ink2; c.textBaseline = "middle"; c.textAlign = "right";
    const at = (v) => (log ? `10^${txt(v, 1)}` : txt(v, 2));
    c.fillText(at(hi), x0 - 5, y0 + 8); c.fillText(at(lo), x0 - 5, y1 - 4);
    c.textAlign = "center";
    if (spec.xlabel) c.fillText(spec.xlabel, (x0 + x1) / 2, hh - 10);
    for (const k of curves) {
      c.strokeStyle = k.color === "point" ? t.red : t.ink; c.lineWidth = 2; c.setLineDash(k.dash ? [7, 5] : []);
      c.beginPath();
      let on = false;
      k.x.forEach((v, i) => { const y = k.y[i]; if (!Number.isFinite(y) || (log && !(y > 0)) || Y(y) < y0 - 30 || Y(y) > y1 + 30) { on = false; return; } c[on ? "lineTo" : "moveTo"](X(v), Y(y)); on = true; });
      c.stroke(); c.setLineDash([]);
      if (k.dots) k.x.forEach((v, i) => { const y = k.y[i]; if (!Number.isFinite(y) || (log && !(y > 0))) return; c.beginPath(); c.arc(X(v), Y(y), 3, 0, 7); c.fillStyle = k.color === "point" ? t.red : t.ink; c.fill(); });
      if (k.mark) { const [mx, my] = k.mark; if (Number.isFinite(my)) { c.beginPath(); c.arc(X(mx), Y(my), 5, 0, 7); c.fillStyle = t.red; c.fill(); c.lineWidth = 2; c.strokeStyle = t.sheet; c.stroke(); } }
    }
    return { X, Y };
  }

  /* ---------- the component ---------- */

  function mountVisual(container, opts = {}) {
    const S = { src: "", pieces: null, mapPieces: null, name: opts.name || "f", labels: opts.labels || PAIR, kind: "f", F: null, main: null, fns: [], thin: [], fa: null, faText: "",
      a: null, p: [0.6, 0.4], cons: [], consText: "", curveRels: [], params: {}, spec: {}, mode: "nivells", view: "corbes", m: 1, fam: FAMILIES[0], dir: 0.3,
      own: true, paths: null, bound: null, win: [[-2, 2], [-2, 2]], levelText: "", levelsAsked: [], open: new Set(), asked: new Set(), plane: false, taylor: false, tail: "quotient", size: 0.6, jac: false,
      detCurve: false, linear: false, crit: null, cand: null, sample: null, lv: null, bd: null, snapped: false, shown: false, error: "" };
    const modeGiven = opts.mode && opts.mode !== "auto" ? opts.mode : null;
    const map = Vis.createMap({ onDrag, onPick, onView, onKey });
    const map2 = Vis.createMap({ onView: () => drawImage() });
    const surface = Vis.create3d();
    // "free" (the page), "ask" (first «Què creus que veuràs?»), "never", or "work": an exercise still being solved, where
    // only f itself is on offer (its values, curves and graph on a path), and nothing computed from its limits or its
    // derivatives. api.set({ reveal }) changes it when the exercise ends or another one starts.
    let revealMode = opts.reveal || "free";
    // Buttons of the host. One with `path: true` is about the path on screen: it shows only while there is one.
    const hostActions = (opts.actions || []).map((act) => ({ act, b: button(act.label, () => act.run({ ...cite(), state: api.state() })) }));
    const working = () => revealMode === "work";
    let alive = true, frame = 0, inputTimer = 0;

    /* ---------- elements ---------- */

    const el = {};
    el.formula = h("input", { type: "text", class: "vz-input", spellcheck: "false", autocomplete: "off", autocapitalize: "off", "aria-label": "Fórmula" });
    el.lhs = h("span", { class: "vz-lhs", "aria-hidden": "true" });
    el.preview = h("div", { class: "vz-preview", "aria-hidden": "true" });
    el.error = h("div", { class: "vz-error", role: "alert" });
    el.ff = h("label", { class: "vz-ff" }, el.lhs, el.formula);
    el.params = h("div", { class: "vz-params" });
    el.fa = h("input", { type: "text", class: "field vz-fa", "aria-label": "Valor de la funció a a", inputmode: "decimal" });
    el.faRow = h("label", { class: "vz-fa-row" }, h("span", { class: "vz-label" }, "Valor a ", texNode("a")), el.fa);
    el.cons = h("textarea", { class: "field vz-cons", rows: "2", spellcheck: "false", placeholder: opts.compact ? null : "x^2 + y^2 <= 1", "aria-label": "Restriccions, una per línia" });
    el.consRow = h("label", { class: "vz-cons-row" }, h("span", { class: "vz-label", text: "Restriccions (una per línia)" }), el.cons);
    el.consError = h("div", { class: "vz-error", role: "alert" });
    el.others = h("div", { class: "seg vz-others", role: "group", "aria-label": "Funció" });
    el.modes = h("div", { class: "seg vz-modes", role: "group", "aria-label": "Què mires" });
    el.views = h("div", { class: "seg vz-views", role: "group", "aria-label": "Vista" });
    el.stage = h("div", { class: "vz-stage" }, map.node, map2.node, surface.node);
    el.stripBox = h("div", { class: "vz-strip" }, h("canvas", { "aria-hidden": "true" }));
    el.strip = el.stripBox.firstChild;
    el.ctl = h("div", { class: "vz-ctl" });
    el.read = h("output", { class: "vz-read", "aria-live": "polite" });
    el.actions = h("div", { class: "vz-actions" });
    el.more = h("details", { class: "vz-more" }, h("summary", { text: "Més" }));
    el.moreBody = h("div", { class: "vz-more-body" });
    el.more.append(el.moreBody);
    el.note = h("p", { class: "vz-note" });
    el.busy = h("div", { class: "vz-busy", role: "status" });
    const root = h("div", { class: `vz ${opts.compact ? "compact" : "full"}` },
      h("div", { class: "vz-side" }, opts.readOnly ? null : el.ff, opts.readOnly ? null : el.preview, el.error, el.others, el.params, el.faRow, el.consRow, el.consError, examplesBox()),
      h("div", { class: "vz-main" },
        h("div", { class: "vz-bar" }, el.modes, el.views),
        el.stage, el.stripBox),
      // On the page the panel sits under the formula, beside the plot; in the dock and on a phone, under the plot.
      h("div", { class: "vz-panel" }, el.ctl, h("div", { class: "vz-foot" }, el.read, el.actions), el.busy, el.more, el.note));
    container.replaceChildren(root);
    map.setLabel("Mapa. Fletxes: mou el punt; + i −: apropa; 0: torna a la vista inicial.");
    map2.setLabel("Imatge de l'aplicació.");

    /* ---------- formula ---------- */

    const varOpts = (P = S.paramValues()) => ({ vars: S.labels, params: P, allow: !opts.readOnly || !!opts.allowParams });
    S.paramValues = () => Object.fromEntries(Object.entries(S.params).map(([k, v]) => [k, v.value]));

    function compile(text, { keepPieces = false } = {}) {
      // Throws ParseError. Builds S.F (with the value at a), S.main (what is drawn), S.kind.
      const src = text.trim();
      if (!keepPieces) S.pieces = S.mapPieces = null;
      if (S.pieces) {
        const g = Vis.piecewise(S.pieces, varOpts());
        for (const p of g.parts) for (const n of p.params) addParam(n);
        const built = Vis.piecewise(S.pieces, varOpts());
        const thin = built.parts.flatMap((p) => p.when.filter((c) => c.eq));
        const drawn = built.parts.filter((p) => !p.when.length || p.when.some((c) => !c.eq));
        S.kind = "f"; S.fns = built.parts; S.thin = thin;
        S.fn = built; S.main = (x, y) => { const q = drawn.find((p) => p.when.every((c) => c.holds(x, y))); return q ? q.f(x, y) : NaN; };
        S.jetFn = built;
        return;
      }
      const isMap = /^\(/.test(src) && src.endsWith(")") && splitTop(src.slice(1, -1)).length === 2;
      if (isMap) {
        const parts = splitTop(src.slice(1, -1));
        parts.forEach((p) => Vis.parse(p, { vars: S.labels }).params.forEach(addParam));
        S.fns = parts.map((p, i) => (S.mapPieces ? Vis.piecewise(S.mapPieces[i], varOpts()) : Vis.fn(p, varOpts())));
        S.kind = "map"; S.fn = null; S.main = null; S.jetFn = null; S.thin = [];
        return;
      }
      const { params } = Vis.parse(src, { vars: S.labels, params: !opts.readOnly || !!opts.allowParams });
      for (const n of params) addParam(n);
      S.kind = "f"; S.fn = Vis.fn(src, varOpts()); S.fns = [S.fn]; S.jetFn = S.fn; S.main = S.fn.f; S.thin = [];
    }

    function addParam(n) {
      if (S.params[n]) return;
      S.params[n] = { min: -3, max: 3, step: 0.05, value: 1, ...(S.spec[n] || {}) };
    }

    function setF() {
      // f with its value at the special point.
      const a = S.a, fa = S.fa, g = S.main && S.fn ? S.fn.f : null;
      S.F = g ? (x, y) => (a && fa != null && Math.abs(x - a[0]) < 1e-12 && Math.abs(y - a[1]) < 1e-12 ? fa : g(x, y)) : null;
    }

    function parse(text, o) {
      try {
        compile(text, o);
        S.error = "";
        el.error.textContent = "";
        el.formula.setAttribute("aria-invalid", "false");
        el.ff.classList.remove("bad");
        root.classList.remove("stale");
        setF();
        return true;
      } catch (e) {
        if (!(e instanceof Vis.ParseError)) throw e;
        S.error = e.message;
        el.error.textContent = e.message;
        el.formula.setAttribute("aria-invalid", "true");
        el.ff.classList.add("bad");
        if (S.fn || S.fns.length) root.classList.add("stale");
        opts.onError?.({ field: "f", message: e.message, pos: e.pos });
        return false;
      }
    }

    function readConstraints(text) {
      const lines = text.split("\n").map((s) => s.trim()).filter(Boolean);
      try {
        const rel = lines.map((l) => Vis.relation(l, varOpts()));
        for (const r of rel) for (const n of r.g.params) addParam(n);
        S.cons = rel;
        el.consError.textContent = "";
        el.cons.setAttribute("aria-invalid", "false");
        return true;
      } catch (e) {
        if (!(e instanceof Vis.ParseError)) throw e;
        el.consError.textContent = e.message;
        el.cons.setAttribute("aria-invalid", "true");
        return false;
      }
    }

    /* ---------- options ---------- */

    function adopt(o, first = false) {
      const has = (k) => o[k] !== undefined;
      if (has("labels") && o.labels) S.labels = o.labels;
      if (has("name")) S.name = o.name || "f";
      if (has("params") && o.params) { S.spec = o.params; S.params = {}; for (const [k, v] of Object.entries(o.params)) S.params[k] = typeof v === "number" ? { min: -3, max: 3, step: 0.05, value: v } : { min: -3, max: 3, step: 0.05, value: 1, ...v }; }
      if (has("a") && o.a) { S.aPicked = false; S.a = o.a.slice(); S.p = o.a.slice(); }
      else if (has("a") && o.a === null && first) S.a = null;
      if (has("fa")) { S.fa = o.fa == null || o.fa === "" ? null : number(o.fa); S.faText = o.fa == null ? "" : String(o.fa); }
      if (has("pieces")) S.pieces = o.pieces;
      if (has("mapPieces") || has("map") || has("f")) S.mapPieces = o.mapPieces || null;
      if (has("paths")) S.paths = o.paths;
      if (has("bound")) {  // a bound that arrives is what the strip has to show, and one that goes leaves nothing to
        if (!S.bound !== !o.bound) S.tail = o.bound ? "fita" : "quotient";
        S.bound = o.bound;
      }
      if (has("direction") && o.direction) S.dir = Math.atan2(o.direction[1], o.direction[0]);
      if (has("levels") && o.levels?.length) { S.levelsAsked = o.levels; S.levelText = o.levels.map((v) => pl(v, 4)).join("; "); }
      if (has("constraints")) { S.consText = (o.constraints || []).join("\n"); el.cons.value = S.consText; }
      if (has("f") || has("map")) {
        S.src = o.map ? `(${o.map.join(", ")})` : o.f ?? "";
        el.formula.value = pretty(S.src);
      }
      if (first && has("curves")) S.curvesText = o.curves || [];
    }

    function number(v) {
      if (typeof v === "number") return Number.isFinite(v) ? v : null;
      try { const n = Vis.parse(String(v), { vars: [], params: false }); const c = Vis.constant(n.ast); return c == null ? null : c; } catch { return null; }
    }

    function pretty(src) {
      // Show what a student would type: 2x²y, not 2*x^2*y.
      try {
        if (!src || /^\(.*,.*\)$/s.test(src)) return src;
        Vis.parse(src, { vars: S.labels });
        // Not the 2 of x^2.5, nor a power that has another one above or below.
        const sup = (n) => new RegExp(`(?<!\\^\\(?\\d*\\)?)\\^(?:${n}(?![\\d.^²]|,\\d)|\\(${n}\\)(?![\\^²]))`, "g");
        return src.replace(/\*\*/g, "^").replace(/\*/g, "·").replace(sup(2), "²").replace(sup(3), "³");
      } catch { return src; }
    }

    function compileAll() {
      // Everything depends on the formula: the window, the levels, the lists.
      S.crit = S.cand = S.bd = null;
      S.sample = null;
      readConstraints(el.cons.value);
      S.curveRels = [];
      for (const c of S.curvesText || []) { try { S.curveRels.push(Vis.relation(c, varOpts())); } catch { /* a curve in other variables */ } }
      if (!S.src.trim()) { S.kind = "none"; S.fn = null; S.main = null; S.F = null; return; }
      parse(S.src, { keepPieces: !!(S.pieces || S.mapPieces) });
    }

    function chooseWindow() {
      const pts = [];
      if (S.a) pts.push(S.a);
      if (S.kind === "map") {
        const box = opts.a || [];
        S.win = Vis.autoWindow(null, S.cons.filter((c) => !c.eq || S.cons.length > 1), box.length ? [box] : S.curveRels.length ? [] : [[0, 0]], S.curveRels);
        if (S.labels[1] === "φ" || S.labels[1] === "t") { const r = S.win[0]; S.win = [[Math.min(0, r[0]), Math.max(2, r[1])], [-4, 4]]; }
        if (!S.cons.length && !S.curveRels.length && !S.a) S.win = S.labels[1] === "φ" ? [[0, 2], [0, 6.3]] : [[-2, 2], [-2, 2]];
      } else if (S.kind === "f") {
        const f = S.fn && !S.pieces ? S.fn : null;
        S.win = Vis.autoWindow(f ? { jet: f.jet, hess: f.hess, f: f.f } : null, S.cons, pts, S.curveRels);
      } else S.win = Vis.autoWindow(null, S.cons, pts, S.curveRels);
      S.win = S.win.map((r) => [r[0], r[1]]);
      map.setWindow(...S.win);
    }

    /* ---------- modes and controls ---------- */

    function modeList() {
      if (S.kind === "map") return [];
      if (S.kind === "none") return [];
      return MODES;
    }

    function currentMode() {
      if (S.kind === "map") return "canvi";
      if (S.kind === "none") return S.cons.length || S.curveRels.length ? "regio" : "nivells";
      return S.mode;
    }

    function defaultMode() {
      if (modeGiven && modeGiven !== "canvi" && modeGiven !== "regio") return modeGiven;
      return S.cons.length ? "extrems" : "nivells";
    }

    function controls() {
      const m = currentMode(), kids = [];
      const slider = (label, value, min, max, step, on, fmt = (v) => txt(v, 2)) => {
        const i = h("input", { type: "range", min, max, step });
        i.value = value;
        const out = h("output", { text: fmt(value) });
        i.addEventListener("input", () => { out.textContent = fmt(+i.value); on(+i.value); });
        return Object.assign(h("label", { class: "vz-slider" }, h("span", { class: "vz-label", text: label }), i, out), { input: i, output: out });
      };
      if (m === "nivells") {
        const f = h("input", { type: "text", class: "field vz-num", "aria-label": "Nivells", placeholder: "0; 1", inputmode: "decimal" });
        f.value = S.levelText;
        f.addEventListener("change", () => { S.levelText = f.value; S.levelsAsked = f.value.split(/[;\s]+/).map(number).filter((v) => v != null); base(); overlay(); });
        kids.push(h("label", { class: "vz-field" }, h("span", { class: "vz-label", text: "Nivell" }), f));
      } else if (m === "limit") {
        if (S.paths) kids.push(check("Camí propi", S.own, (v) => { S.own = v; redraw(); }));
        if (S.own) {
          const sel = h("select", { class: "field", "aria-label": "Família de camins" }, FAMILIES.map((f) => h("option", { value: f.id, text: f.label })));
          sel.value = S.fam.id;
          sel.addEventListener("change", () => { S.fam = FAMILIES.find((f) => f.id === sel.value); redraw(); });
          const s = slider("m", clamp(S.m, -4, 4), -4, 4, 0.01, (v) => { S.m = v; overlay(); strip(); readout(); link3d(); }, (v) => txt(v, 2));
          el.mSlider = s.input;
          el.mOut = s.output;
          kids.push(sel, s);
        }
        if (!working()) kids.push(check("Cercles", S.tail === "cercles", (v) => { S.tail = v ? "cercles" : "quotient"; strip(); }));
        if (S.bound && !working()) kids.push(check("Fita", S.tail === "fita", (v) => { S.tail = v ? "fita" : "quotient"; strip(); }));
      } else if (m === "derivades") {
        const s = slider("Direcció", (S.dir * 180 / Math.PI + 360) % 360, 0, 359, 1, (v) => { S.dir = v * Math.PI / 180; overlay(); strip(); readout(); link3d(); }, (v) => `${txt(v, 0)}°`);
        el.dirSlider = s.input; el.dirOut = s.output;
        // Where f has a value apart the plane of the partial derivatives may not be tangent: the student decides.
        kids.push(s);
        if (!working()) {
          const error = check("Error del pla tangent", S.tail === "error", (v) => { S.tail = v ? "error" : "quotient"; strip(); });
          error.hidden = !S.plane;
          kids.push(check(S.fa != null || S.pieces ? "Pla tangent candidat" : "Pla tangent", S.plane, (v) => { S.plane = v; error.hidden = !v; redraw(); }), error);
        }
        if ((opts.taylor || S.taylorShown) && !working()) kids.push(check("Taylor d'ordre 2", S.taylor, (v) => { S.taylor = v; redraw(); }));
        if (S.a && Math.hypot(S.p[0] - S.a[0], S.p[1] - S.a[1]) > 1e-9) kids.push(button(`Torna a ${point2(S.a)}`, () => { S.p = S.a.slice(); redraw(); }));
      } else if (m === "extrems") {
        if (S.cons.length && !working()) kids.push(check("f a la vora", S.tail === "vora" || S.tail === "quotient", (v) => { S.tail = v ? "vora" : "off"; strip(); }));
      } else if (m === "canvi") {
        kids.push(slider("Quadradet", S.size, 0.05, 2, 0.05, (v) => { S.size = v; overlay(); drawImage(); }, (v) => txt(v, 2)));
        if (!working()) {
          kids.push(check("DF(a)", S.linear, (v) => { S.linear = v; drawImage(); }));
          kids.push(check("det JF = 0", S.detCurve, (v) => { S.detCurve = v; base(); drawImage(); }));
        }
      }
      el.ctl.replaceChildren(...kids);
      el.ctl.hidden = !kids.length;
    }

    function bar() {
      const list = modeList();
      el.modes.hidden = list.length === 0;
      el.modes.replaceChildren(...list.map(([id, label]) => h("button", { type: "button", "aria-pressed": String(S.mode === id), text: label, onclick: () => setMode(id) })));
      const two = S.kind === "f";
      el.views.hidden = !two || full3d();
      el.views.replaceChildren(...[["corbes", "Corbes"], ["superficie", "Superfície"]].map(([id, label]) => h("button", { type: "button", "aria-pressed": String(S.view === id), text: label, onclick: () => setView(id) })));
      el.others.hidden = !(opts.others?.length && S.kind === "f");
      if (!el.others.hidden) {
        const list2 = [{ name: opts.name || "f", f: opts.f, a: opts.a, fa: opts.fa, pieces: opts.pieces }, ...opts.others];
        el.others.replaceChildren(...list2.map((d) => h("button", { type: "button", "aria-pressed": String(S.name === d.name), text: d.name, onclick: () => { adopt({ name: d.name, f: d.f, pieces: d.pieces || null, a: d.a || S.a, fa: d.fa }); rebuild({ keepWindow: false }); } })));
      }
    }

    function setMode(id) {
      S.mode = id;
      S.tail = "quotient";
      bar(); sideRows(); controls(); fillMore();
      redraw();
      changed("mode");
    }

    function setView(v) {
      S.view = v;
      bar();
      stage();
      redraw();
    }

    const full3d = () => !opts.compact && S.kind === "f" && root.clientWidth >= 900;

    function stage() {
      const f = S.kind === "f", both = full3d(), surf = f && (both || S.view === "superficie"), mapOn = S.kind !== "f" || both || S.view === "corbes";
      map.node.hidden = !mapOn;
      surface.node.hidden = !surf;
      map2.node.hidden = S.kind !== "map";
      el.stage.classList.toggle("both", both || S.kind === "map");
      el.stage.classList.toggle("image", S.kind === "map");
      root.dataset.kind = S.kind;
    }

    /* ---------- drawing ---------- */

    const schedule = (fn) => { if (frame) return; frame = requestAnimationFrame(() => { frame = 0; if (alive) fn(); }); };

    function resample(fast = false) {
      const [X, Y] = map.window(), [w, hh] = map.size;
      if (!w || !X.every(Number.isFinite)) return;
      S.view2 = [X, Y];
      const k = fast ? 7 : 5;
      if (S.kind === "f" && S.main) {
        S.sample = Vis.sample(S.main, X, Y, clamp(Math.round(w / k), 41, 161), clamp(Math.round(hh / k), 41, 161));
        S.lv = Vis.levels(S.sample);
      } else { S.sample = null; S.lv = null; }
    }

    function base() {
      if (!alive) return;
      if (!S.sample && S.kind === "f") resample();
      const [X, Y] = map.window(), thin = [];
      const line = (rel) => Vis.segments(Vis.sample(rel.g.f, X, Y, 121, 121), 0);
      for (const r of S.thin) thin.push(line(r));
      const curves = [];
      for (const c of S.cons.concat(S.curveRels)) curves.push({ segs: line(c), dash: c.strict ? [4, 5] : [], width: c.eq ? 3 : 2.2 });
      const inequalities = S.cons.filter((c) => !c.eq);
      const inside = inequalities.length ? (x, y) => inequalities.every((c) => c.h(x, y) <= 0) : null;
      const scene = { axes: S.labels, sample: S.sample, levels: S.lv?.list || [], lo: S.lv?.lo, hi: S.lv?.hi, veil: inside, thin, curves };
      if (S.kind === "map") Object.assign(scene, mapScene());
      if (S.levelsAsked.length && currentMode() === "nivells" && S.sample) scene.studied = S.levelsAsked;
      map.draw({ ...scene, ...overlayScene() });
    }

    function overlayScene() {
      const m = currentMode(), o = { marks: [], handles: [], paths: [], arrows: [], areas: [], levelAt: null };
      const F = S.F;
      if (m === "canvi") {
        const q = square();
        o.areas.push({ pts: q, color: "ink" });
        o.handles.push({ id: "point", p: S.p, kind: "point", label: "a" });
        return o;
      }
      if (m === "regio") { o.handles.push({ id: "point", p: S.p, kind: "point" }); return o; }
      const hostPaths = (a) => (S.paths || []).forEach((p, i) => o.paths.push({ pts: hostPath(p, a), dash: i && !p.name ? [7, 5] : [], label: p.name || String(i + 1) }));
      if (!F) {  // no function yet, or not one: what the host draws is there all the same
        if (S.a) hostPaths(S.a);
        return o;
      }
      const v = F(...S.p);
      if (m === "nivells") {
        if (Number.isFinite(v)) o.levelAt = v;
        if (S.open.has("grad")) o.arrows.push({ from: S.p, vec: gradAt(S.p), kind: "point", label: "∇f" });
        o.handles.push({ id: "point", p: S.p, kind: "point" });
      } else if (m === "limit") {
        const a = limitPoint();
        hostPaths(a);
        if (S.own) {
          o.paths.push({ pts: ownPath(a, 8), label: S.paths?.length ? "" : "" });
          o.handles.push({ id: "path", p: pathHandle(a), kind: "ink", r: 7 });
        }
        o.handles.push({ id: "point", p: a, kind: "point", fixed: !!S.a, label: "a" });
      } else if (m === "derivades") {
        const len = 0.28 * map.unitsPerPixel() * Math.min(...map.size);
        const u = [Math.cos(S.dir), Math.sin(S.dir)], away = [u[0], u[1]];
        o.arrows.push({ from: S.p, vec: u, px: len / map.unitsPerPixel(), kind: "ink", label: "u" });
        o.handles.push({ id: "dir", p: [S.p[0] + u[0] * len, S.p[1] + u[1] * len], kind: "ink", r: 6 });
        if (S.open.has("grad")) {
          const g = gradAt(S.p), n = Math.hypot(...g);
          if (n > 1e-12) { o.arrows.push({ from: S.p, vec: g, kind: "point", label: "∇f" }); away[0] += g[0] / n; away[1] += g[1] / n; }
        }
        // The name of the point goes on the side where no arrow leaves it.
        o.handles.push({ id: "point", p: S.p, kind: "point", label: "a", away });
      } else if (m === "extrems") {
        if (S.crit && S.open.has("crit")) for (const q of S.crit.points) o.marks.push({ p: q.p, kind: q.kind });
        if (S.cand && S.open.has("cand")) for (const q of S.cand.cands) o.marks.push({ p: q.p, kind: "candidat", label: q.ext ? REGION_TEXT[q.ext] : "" });
        o.handles.push({ id: "point", p: S.p, kind: "point" });
      }
      return o;
    }

    function overlay() { map.overlay(overlayScene()); }

    function redraw(recompute = true) {
      if (!alive) return;
      if (recompute) { S.sample = null; resample(); }
      base(); strip(); readout(); link3d(true); if (S.kind === "map") drawImage();
    }

    function onView(kind) {
      if (!alive || !container.isConnected) return;
      S.bd = null;  // the boundary is cut to the window
      if (kind === "pan") {
        schedule(() => { resample(true); base(); });
        return;
      }
      if (kind === "resize") { stage(); bar(); }
      schedule(() => { resample(); base(); strip(); if (S.kind === "map") drawImage(); if (kind === "resize") link3d(true); });
      if (kind === "settle") changed("window");
    }

    /* ---------- points and paths ---------- */

    /* The gradient of f with the values it has apart. The derivatives of the formula are those of f only where the formula
       holds around the point: at the special point, on a curve with another value or at a corner, the quotients decide. */
    const apart = (p) => (S.a && S.fa != null && Math.abs(p[0] - S.a[0]) < 1e-12 && Math.abs(p[1] - S.a[1]) < 1e-12) || !S.jetFn.regular(...p);
    // What is followed along a path of the host: f, or the partial derivative it asks for (`partial: "x"`).
    const along = (p) => (p.partial ? (x, y) => gradAt([x, y])[S.labels.indexOf(p.partial)] : S.F);
    const alongName = (p) => (p.partial ? `∂f/∂${p.partial}` : "f");
    const gradAt = (p) => Vis.gradient(S.F, apart(p) ? null : S.jetFn.jet, p);

    function firstPoint() {
      // The point of the problem or, without one, a point off the centre: nothing degenerate sits on it.
      if (S.a) return S.a.slice();
      if (S.kind === "none") return S.p;  // nothing is computed there
      const [X, Y] = S.win, [u, v] = S.kind === "map" ? [0.62, 0.58] : [0.65, 0.6];
      return [X[0] + (X[1] - X[0]) * u, Y[0] + (Y[1] - Y[0]) * v];
    }

    const limitPoint = () => S.a || S.p;
    const clipPath = (a, reach) => (p) => (Math.abs(p[0] - a[0]) < reach * 1.2 && Math.abs(p[1] - a[1]) < reach * 1.2 ? p : [NaN, NaN]);

    function ownPath(a, reach) {
      const out = [];
      for (let k = 0; k <= 160; k++) { const t = -reach + (2 * reach * k) / 160, q = S.fam.at(t, S.m); out.push(clipPath(a, reach)([a[0] + q[0], a[1] + q[1]])); }
      return out;
    }
    function pathHandle(a) {
      // At a third of the window, so the handle never touches the point.
      const R = 0.32 * map.unitsPerPixel() * Math.min(...map.size);
      let best = [a[0] + R, a[1]];
      for (let k = 1; k <= 60; k++) { const t = (R * 1.6 * k) / 60, q = S.fam.at(t, S.m); if (Math.hypot(...q) >= R) { best = [a[0] + q[0], a[1] + q[1]]; break; } }
      return best;
    }
    function hostPath(p, a) {
      const x = pathFn(p.x), y = pathFn(p.y);
      if (!x || !y) return [];
      const out = [];
      for (let k = 0; k <= 120; k++) {
        const t = 1e-3 * 10 ** ((k / 120) * 3);  // t from 0.001 to 1
        out.push([x.f(t), y.f(t)]);
      }
      // A named path is a set the question is about, not an approach: both sides of the point.
      if (p.name) for (let k = 0; k <= 120; k++) out.unshift([x.f(-k / 120), y.f(-k / 120)]);
      return out.filter((q) => q.every(Number.isFinite));
    }
    function pathFn(src) {
      if (src == null || String(src).trim() === "") return null;
      try { return Vis.fn(String(src), { vars: ["t"], allow: false }); } catch { return null; }
    }

    function square() {
      const s = S.size / 2, [x, y] = S.p;
      return [[x - s, y - s], [x + s, y - s], [x + s, y + s], [x - s, y + s]];
    }

    function onDrag(id, p, phase) {
      const m = currentMode();
      if (id === "point") { movePoint(m === "extrems" ? snap(p) : p); }
      else if (id === "path") {
        const a = limitPoint(), d = [p[0] - a[0], p[1] - a[1]];
        if (Math.abs(d[0]) > 1e-9 && S.fam.id === "recta") S.m = clamp(d[1] / d[0], -40, 40);
        else if (S.fam.id === "parabola" && Math.abs(d[0]) > 1e-9) S.m = clamp(d[1] / (d[0] * d[0]), -60, 60);
        else if (S.fam.id === "parabola2" && Math.abs(d[1]) > 1e-9) S.m = clamp(d[0] / (d[1] * d[1]), -60, 60);
        if (el.mSlider) { el.mSlider.value = clamp(S.m, -4, 4); el.mOut.textContent = txt(S.m, 2); }
        schedule(() => { overlay(); strip(); readout(); link3d(); });
      } else if (id === "dir") {
        S.dir = Math.atan2(p[1] - S.p[1], p[0] - S.p[0]);
        if (el.dirSlider) { const d = (S.dir * 180 / Math.PI + 360) % 360; el.dirSlider.value = d; el.dirOut.textContent = `${txt(d, 0)}°`; }
        schedule(() => { overlay(); strip(); readout(); link3d(); });
      }
      if (phase === "end") changed(id === "point" ? "a" : "path");
      else if (phase === "move") changed("drag");
    }

    function movePoint(p) {
      if (S.mode === "limit" && S.a && S.kind === "f") return;
      S.p = p;
      S.snapped = S.snapped && S.mode === "extrems";
      if (S.mode === "limit" && !S.a) S.aAuto = p;
      schedule(() => { overlay(); strip(); readout(); link3d(); if (S.kind === "map") drawImage(); if (S.open.size) fillMore(); });
    }

    function onPick(p) {
      if (S.kind === "f" && currentMode() === "limit" && S.a) return;
      if (S.kind !== "f") { movePoint(p); onDrag("point", p, "end"); return; }
      movePoint(currentMode() === "extrems" ? snap(p) : p);
      changed("a");
    }

    function snap(p) {
      // A point that is close to the boundary of the region stays on it: its position there runs the strip.
      S.snapped = false;
      if (!S.cons.length || S.kind !== "f") return p;
      const lines = boundary();
      let best = null;
      for (const [i, l] of lines.entries()) l.forEach((q, k) => { const d = Math.hypot(q[0] - p[0], q[1] - p[1]); if (!best || d < best.d) best = { d, q, i, k }; });
      const reach = 14 * map.unitsPerPixel();
      if (best && best.d < reach) { S.snapped = true; return best.q.slice(); }
      return p;
    }

    function boundary() {
      // Polylines of the constraints that are active, cut to the rest of the region.
      if (S.bd) return S.bd;
      const out = [];
      S.cons.forEach((c, i) => {
        const others = S.cons.filter((_, j) => j !== i), [X, Y] = map.window();
        for (const l of Vis.contourLines(Vis.grid(c.g.f, X, Y, 161), 0)) {
          let run = [];
          for (const p of l) { if (others.every((k) => (k.eq ? Math.abs(k.g.f(...p)) < 1e-2 : k.h(...p) <= 1e-9))) run.push(p); else { if (run.length > 1) out.push(run); run = []; } }
          if (run.length > 1) out.push(run);
        }
      });
      S.bd = out;
      return out;
    }

    function onKey(e) {
      const step = (e.shiftKey ? 10 : 1) * map.unitsPerPixel() * 2, m = currentMode();
      const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
      if (d) {
        e.preventDefault();
        if (m === "limit" && S.kind === "f" && S.a) {
          S.m = clamp(S.m + (d[0] + d[1]) * (e.shiftKey ? 0.5 : 0.05), -40, 40);
          if (el.mSlider) { el.mSlider.value = clamp(S.m, -4, 4); el.mOut.textContent = txt(S.m, 2); }
          overlay(); strip(); readout(); link3d(); changed("path");
        } else { S.snapped = false; movePoint([S.p[0] + d[0] * step, S.p[1] + d[1] * step]); }
        if (S.kind !== "f") changed("a");
      } else if (e.key === "[" || e.key === "]") {
        e.preventDefault();
        S.dir += (e.key === "[" ? 1 : -1) * Math.PI / 36;
        if (el.dirSlider) { const q = (S.dir * 180 / Math.PI + 720) % 360; el.dirSlider.value = q; el.dirOut.textContent = `${txt(q, 0)}°`; }
        overlay(); strip(); readout(); link3d();
      } else if (e.key === "Enter" && m === "limit" && !S.a) { e.preventDefault(); S.a = S.p.slice(); S.aPicked = true; redraw(); changed("a"); }
    }

    /* ---------- strip ---------- */

    function strip() {
      const m = currentMode();
      let spec = null;
      if (S.kind === "f" && S.F) {
        if (m === "limit") spec = limitStrip();
        else if (m === "derivades") spec = S.plane && S.tail === "error" ? errorStrip() : quotientStrip();
        else if (m === "extrems" && S.cons.length && S.tail !== "off" && !working()) spec = boundaryStrip();
      }
      el.stripBox.hidden = !spec;
      if (spec) drawStrip(el.strip, spec);
    }

    function limitStrip() {
      const a = limitPoint(), F = S.F;
      const out = [];
      if (S.tail === "cercles") {
        const L = limitValue(a);
        const rs = Vis.linspace(-5, -0.3, 25).map((e) => 10 ** e);
        const y = rs.map((r) => { const c = Vis.circle(F, a, L ?? 0, r, 360); return c ? c.m : NaN; });
        return { log: true, curves: [{ x: rs, y, dots: true, color: "point" }], xlabel: L == null ? "r" : `radi r: sup |f − ${txt(L, 2)}|`, empty: "Sense dades" };
      }
      if (S.tail === "fita" && S.bound?.G) return boundStrip(a);
      const T = 0.45 * Math.max(0.2, (S.win[0][1] - S.win[0][0]) / 4), n = 200;
      (S.paths || []).forEach((p, i) => {
        const x = pathFn(p.x), y = pathFn(p.y);
        if (!x || !y) return;
        const ts = Vis.linspace(1e-4, 1, n);
        out.push({ x: ts, y: ts.map((t) => along(p)(x.f(t), y.f(t))), dash: i > 0 });
      });
      if (S.own) {
        const x = [], y = [];
        for (let k = 0; k <= n; k++) { const t = -T + (2 * T * k) / n, q = S.fam.at(t, S.m); if (Math.abs(t) < 1e-12) { x.push(0); y.push(NaN); continue; } x.push(t); y.push(F(a[0] + q[0], a[1] + q[1])); }
        out.push({ x, y, color: "point" });
      }
      return { curves: out, zero: 0, xlabel: "t → 0", empty: "Sense valors al camí" };
    }

    function boundStrip(a) {
      const F = S.F, G = pathFnIn(S.bound.G, "r"), rs = Vis.linspace(-4, -0.301, 30).map((e) => 10 ** e), fa = S.fa ?? F(...a);
      const grad = S.bound.kind === "dif" ? Vis.partials(F, a, fa) : null;
      const sup = rs.map((r) => {
        if (grad) { const e = Vis.planeError(F, a, fa, grad, r); return e; }
        const c = Vis.circle(F, a, fa, r, 720);
        return c ? c.m : NaN;
      });
      return { log: true, curves: [{ x: rs, y: sup, dots: true, color: "point" }, ...(G ? [{ x: rs, y: rs.map((r) => G.f(r)), dash: false }] : [])], xlabel: grad ? "radi r: |R|/r (punts) i G(r) (línia)" : "radi r: sup |f − f(a)| (punts) i G(r) (línia)", empty: "Sense dades" };
    }
    function pathFnIn(src, v) { if (!src) return null; try { return Vis.fn(src, { vars: [v], allow: false }); } catch { return null; } }

    function quotientStrip() {
      const a = S.p, u = [Math.cos(S.dir), Math.sin(S.dir)], F = S.F;
      const reach = 0.35 * Math.max(0.4, S.win[0][1] - S.win[0][0]) / 2, x = [], y = [];
      for (let k = 0; k <= 200; k++) { const t = -reach + (2 * reach * k) / 200; x.push(t); y.push(F(a[0] + t * u[0], a[1] + t * u[1])); }
      const curves = [{ x, y, mark: [0, F(...a)] }];
      if (S.plane || S.open.has("slope")) {
        const fa = F(...a), g = Vis.directional(F, a, fa, u);
        if (Number.isFinite(g.value)) curves.push({ x, y: x.map((t) => fa + g.value * t), dash: true, color: "point" });
      }
      return { curves, zero: 0, xlabel: "t, en la direcció u", empty: "f no està definida aquí" };
    }

    function errorStrip() {
      const a = S.p, F = S.F, fa = F(...a), g = Vis.partials(F, a, fa), rs = Vis.linspace(-5, -0.3, 25).map((e) => 10 ** e);
      const ok = g.every(Number.isFinite);
      return { log: true, curves: ok ? [{ x: rs, y: rs.map((r) => Vis.planeError(F, a, fa, g, r)), dots: true, color: "point" }] : [], xlabel: "radi r: error del pla tangent / r", empty: "Sense les dues parcials no hi ha pla tangent" };
    }

    function boundaryStrip() {
      const b = boundary(), F = S.F, x = [], y = [];
      let s = 0;
      let mark = null, near = Infinity;  // the vertex under the point: the polylines change with the window
      b.forEach((l, i) => {
        if (i) { x.push(s); y.push(NaN); }
        l.forEach((p, k) => {
          if (k) s += Math.hypot(p[0] - l[k - 1][0], p[1] - l[k - 1][1]);
          x.push(s); y.push(F(...p));
          const d = S.snapped ? Math.hypot(p[0] - S.p[0], p[1] - S.p[1]) : Infinity;
          if (d < near) { near = d; mark = [s, F(...p)]; }
        });
      });
      return { curves: [{ x, y, mark }], xlabel: "f a la vora", empty: "Cap vora a la finestra" };
    }

    function limitValue(a) {
      const r = S.own ? Vis.settle([1e-2, 1e-3, 1e-4, 1e-5, 1e-6, 1e-7].map((t) => { const q = S.fam.at(t, S.m); return S.F(a[0] + q[0], a[1] + q[1]); })) : { state: "nodef" };
      if (r.state === "ok") return r.value;
      const st = Vis.limit(S.F, a, S.fa);
      return st.state === "existeix" || st.state === "evitable" || st.state === "dubtos" ? st.L : null;
    }

    /* ---------- readout ---------- */

    function readout() {
      const m = currentMode();
      for (const { act, b } of hostActions) if (act.path) b.hidden = !(m === "limit" && S.own && S.F);  // there is no path on screen
      let t = "";
      if (S.kind === "none") t = currentMode() === "regio" ? regionText() : "Escriu una funció de x i y.";
      else if (m === "canvi") t = mapText();
      else if (!S.F) t = S.error ? "" : "Escriu una funció de x i y.";
      else {
        const p = S.mode === "limit" ? limitPoint() : S.p, v = S.F(...p);
        if (m === "limit") {
          t = [S.own && pathText(p), S.paths?.length && hostText(p)].filter(Boolean).join("  ·  ");
        } else if (m === "nivells") t = `f${point2(p)} ${Number.isFinite(v) ? `≈ ${txt(v)}` : "no està definida"}`;
        else if (m === "derivades") {
          t = `f${point2(p)} ${Number.isFinite(v) ? `≈ ${txt(v)}` : "no està definida"}`;
          if (S.open.has("slope")) { const g = Vis.directional(S.F, p, v, [Math.cos(S.dir), Math.sin(S.dir)]); t += Number.isFinite(g.value) ? ` · pendent ≈ ${txt(g.value)}` : " · sense pendent numèric"; }
        } else t = `f${point2(p)} ${Number.isFinite(v) ? `≈ ${txt(v)}` : "no està definida"}${S.snapped ? " (a la vora)" : S.cons.every((c) => c.holds(...p)) ? "" : " (fora del conjunt)"}`;
      }
      el.read.textContent = t;
    }

    function pathName(num, square) {
      // The path through the point of the limit: «y = x», «y = −x», «y − 0,4 = 2(x − 0,6)²», not «y = 1x».
      const a = limitPoint(), k = num(S.m);
      const from = (v, w) => { const d = num(Math.abs(w)); return d === "0" ? v : `${v} ${w < 0 ? "+" : "−"} ${d}`; };
      const x = from("x", a[0]), y = from("y", a[1]);
      const [left, right, power] = S.fam.id === "recta" ? [y, x, ""] : S.fam.id === "parabola" ? [y, x, square] : [x, y, square];
      const factor = /^[−-]?1$/.test(k) ? k.replace("1", "").replace("-", "−") : k;
      return `${left} = ${k === "0" ? "0" : `${factor}${right.length > 1 && (factor || power) ? `(${right})` : right}${power}`}`;
    }

    function pathText(a) {
      if (working()) return `Pel camí ${pathName(txt, "²")}`;  // the strip draws f on it; what it tends to is the question
      const r = Vis.alongPath(S.F, a, { at: (t) => S.fam.at(t, S.m) }, 1), q = Vis.alongPath(S.F, a, { at: (t) => S.fam.at(t, S.m) }, -1);
      const say = (x) => (x.state === "ok" ? `≈ ${txt(x.value)}` : x.state === "creix" ? "creix sense parar" : "no s'estabilitza");
      const both = r.state === q.state && r.state === "ok" && Math.abs(r.value - q.value) < 1e-3 * (1 + Math.abs(r.value));
      return `Pel camí ${pathName(txt, "²")}, f ${both ? `s'acosta a ${txt(r.value)}` : `${say(r)} (t → 0⁺) i ${say(q)} (t → 0⁻)`}`;
    }

    function hostText(a) {
      const one = (p) => { const x = pathFn(p.x), y = pathFn(p.y); if (!x || !y) return null; const r = Vis.settle([1e-2, 1e-3, 1e-4, 1e-5, 1e-6, 1e-7].map((t) => along(p)(x.f(t), y.f(t)))); return r; };
      void a;
      if (working()) return "";
      return (S.paths || []).map((p, i) => { const r = one(p); return r ? `${p.name ? `Sobre ${p.name}` : `Camí ${i + 1}`}: ${r.state === "ok" ? `${alongName(p)} ≈ ${txt(r.value)}` : `${p.partial ? `${alongName(p)} ` : ""}no s'estabilitza`}` : null; }).filter(Boolean).join("  ");
    }

    function regionText() {
      if (!S.cons.length) return point2(S.p);
      const inn = S.cons.every((c) => c.holds(...S.p));
      return `${point2(S.p)} ${inn ? "és del conjunt" : "no és del conjunt"}`;
    }

    function mapText() {
      const y = S.fns.map((f) => f.f(...S.p));
      return `F${point2(S.p)} ≈ ${point2(y)}`;
    }

    /* ---------- map F: R² → R² ---------- */

    function mapScene() {
      const [X, Y] = map.window();
      const fam = [];
      const nL = 12;
      for (const which of ["v", "h"]) {
        const lines = [];
        for (const k of Vis.linspace(X[0], X[1], nL)) if (which === "v") lines.push(Vis.linspace(Y[0], Y[1], 60).map((t) => [k, t]));
        for (const k of Vis.linspace(Y[0], Y[1], nL)) if (which === "h") lines.push(Vis.linspace(X[0], X[1], 60).map((t) => [t, k]));
        fam.push({ color: which === "v" ? "a" : "b", lines });
      }
      const extra = {};
      if (S.detCurve) extra.thin = [detSegments()];
      return { families: fam, fill: false, sample: null, levels: [], ...extra };
    }

    const jacobian = (p) => S.fns.map((c) => Vis.gradient(c.f, c.regular(...p) ? c.jet : null, p));
    // On the grid of «det JF = 0» only the formulas: the quotients would cost thousands of evaluations a point.
    const det = (p, J = jacobian(p)) => J[0][0] * J[1][1] - J[0][1] * J[1][0];
    function detSegments() { const [X, Y] = map.window(); return Vis.segments(Vis.sample((x, y) => det([x, y], S.fns.map((c) => c.grad(x, y))), X, Y, 121, 121), 0); }

    function drawImage() {
      if (S.kind !== "map" || !map2.size[0]) return;
      const [X, Y] = map.window(), F = (x, y) => S.fns.map((f) => f.f(x, y));
      const lines = [];
      const fam = [];
      for (const which of ["v", "h"]) {
        const L = [];
        const ks = which === "v" ? Vis.linspace(X[0], X[1], 12) : Vis.linspace(Y[0], Y[1], 12);
        for (const k of ks) {
          const pts = (which === "v" ? Vis.linspace(Y[0], Y[1], 80).map((t) => F(k, t)) : Vis.linspace(X[0], X[1], 80).map((t) => F(t, k)));
          L.push(pts.map((p) => (p.every(Number.isFinite) && p.every((v) => Math.abs(v) < 1e4) ? p : [NaN, NaN])));
        }
        fam.push({ color: which === "v" ? "a" : "b", lines: L });
        lines.push(...L);
      }
      const all = lines.flat().filter((p) => p.every(Number.isFinite));
      if (all.length && !map2.userView) {
        const xs = all.map((p) => p[0]).sort((a, b) => a - b), ys = all.map((p) => p[1]).sort((a, b) => a - b), q = (v, t) => v[Math.round(t * (v.length - 1))];
        const bx = [q(xs, 0.03), q(xs, 0.97)], by = [q(ys, 0.03), q(ys, 0.97)], s = Math.max(bx[1] - bx[0], by[1] - by[0], 1e-6) * 0.06;
        map2.setWindow([bx[0] - s, bx[1] + s], [by[0] - s, by[1] + s]);
      }
      const dense = [], q = square(), n = 24;
      for (let k = 0; k < 4; k++) for (let i = 0; i < n; i++) { const a = q[k], b = q[(k + 1) % 4], t = i / n; dense.push(F(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)); }
      const areas = [{ pts: dense.filter((p) => p.every(Number.isFinite)) }];
      if (S.linear) {
        const f0 = F(...S.p), J = jacobian(S.p);
        areas.push({ dash: [6, 5], pts: q.map((c) => { const d = [c[0] - S.p[0], c[1] - S.p[1]]; return [f0[0] + J[0][0] * d[0] + J[0][1] * d[1], f0[1] + J[1][0] * d[0] + J[1][1] * d[1]]; }) });
      }
      const thin = [];
      if (S.detCurve) {
        const s = detSegments(), im = [];
        for (let k = 0; k < s.length; k += 4) { const u = F(s[k], s[k + 1]), w = F(s[k + 2], s[k + 3]); if ([...u, ...w].every(Number.isFinite)) im.push(...u, ...w); }
        thin.push(im);
      }
      map2.draw({ axes: ["u", "v"], families: fam, areas, thin, handles: [{ id: "f", p: F(...S.p), kind: "point", fixed: true, label: "F(a)" }], fill: false });
    }

    /* ---------- surface ---------- */

    const surfaceOn = () => S.kind === "f" && (full3d() || S.view === "superficie");

    function link3d(rebuild3 = false) {
      if (!surfaceOn() || !S.main) { el.busy.textContent = ""; return; }
      const p = S.mode === "limit" ? limitPoint() : S.p;
      if (rebuild3) { surfaceScene(); return; }
      const v = S.F(...p);
      surface.point(p, v);
      if (S.mode === "limit" || S.plane) schedule3d();
    }
    let t3 = 0;
    function schedule3d() { clearTimeout(t3); t3 = setTimeout(() => alive && surfaceScene(), 120); }

    function surfaceScene() {
      const [X, Y] = S.win, n = 81, xs = Vis.linspace(X[0], X[1], n), ys = Vis.linspace(Y[0], Y[1], n);
      // Its own heights: the map may be much wider than the square the surface is drawn on.
      const { lo, hi, step, list } = S.lv3 = Vis.levels(Vis.sample(S.main, X, Y, n));
      const pad = (hi - lo) * 0.1 || 0.5, cap = (v) => (Number.isFinite(v) ? clamp(v, lo - pad, hi + pad) : null);
      const z = ys.map((y) => xs.map((x) => cap(S.main(x, y))));
      if (z.every((row) => row.every((v) => v === null))) {
        surface.release();
        el.busy.textContent = "La funció no està definida en aquesta finestra.";
        return;
      }
      const scene = { n, xs, ys, z, lo: lo - pad, hi: hi + pad, step, levels: list, X, Y, axes: S.labels, key: S.src + S.win, paths: [], plane: [] };
      const inequalities = S.cons.filter((c) => !c.eq);
      if (inequalities.length) scene.region = ys.map((y) => xs.map((x) => (inequalities.every((c) => c.h(x, y) <= 0) ? cap(S.main(x, y)) : null)));
      const m = S.mode, F = S.F;
      const p = m === "limit" ? limitPoint() : S.p;
      if (m === "limit" && S.own) scene.paths.push(curve3(ownPath(p, (X[1] - X[0]) * 0.9)));
      if (m === "limit") (S.paths || []).forEach((q, i) => scene.paths.push({ ...curve3(hostPath(q, p)), dash: i > 0 }));
      if (m === "derivades" && F) {
        const u = [Math.cos(S.dir), Math.sin(S.dir)], R = 0.4 * (X[1] - X[0]) / 2;
        scene.paths.push(curve3(Vis.linspace(-R, R, 60).map((t) => [p[0] + t * u[0], p[1] + t * u[1]])));
        if (S.plane || S.taylor) {
          const fa = F(...p), g = gradAt(p);
          if (Number.isFinite(fa) && g.every(Number.isFinite)) {
            const R2 = 0.35 * (X[1] - X[0]) / 2, a = Vis.linspace(p[0] - R2, p[0] + R2, 12), b = Vis.linspace(p[1] - R2, p[1] + R2, 12);
            if (S.plane) scene.plane.push({ xs: a, ys: b, z: b.map((y) => a.map((x) => fa + g[0] * (x - p[0]) + g[1] * (y - p[1]))), opacity: 0.3, color: "ink" });
            if (S.taylor) { const H = S.jetFn.hess(...p); scene.plane.push({ xs: a, ys: b, color: "point", opacity: 0.3, z: b.map((y) => a.map((x) => { const d = [x - p[0], y - p[1]]; return fa + g[0] * d[0] + g[1] * d[1] + 0.5 * (H[0][0] * d[0] * d[0] + 2 * H[0][1] * d[0] * d[1] + H[1][1] * d[1] * d[1]); })) }); }
          }
        }
      }
      const f0 = F(...p);
      surface.draw(scene).then(() => { if (!alive) return; el.busy.textContent = ""; surface.point(p, Number.isFinite(f0) ? clamp(f0, lo - pad, hi + pad) : NaN); }).catch((e) => { if (alive) el.busy.textContent = e.message; });
      if (!surface.ready()) el.busy.textContent = "Carregant…";
    }
    function curve3(pts) {
      const x = [], y = [], z = [], [X, Y] = S.win, { lo, hi } = S.lv3;
      for (const p of pts) {
        if (!p.every(Number.isFinite) || p[0] < X[0] || p[0] > X[1] || p[1] < Y[0] || p[1] > Y[1]) { x.push(null); y.push(null); z.push(null); continue; }
        x.push(p[0]); y.push(p[1]); z.push(clamp(S.main(...p), lo - 1, hi + 1));
      }
      return { x, y, z };
    }

    /* ---------- reveals ---------- */

    function fillMore() {
      const m = currentMode(), items = [];
      const add = (id, label, render) => items.push(reveal(id, label, render));
      if (revealMode !== "never" && !working()) {
        if (m === "nivells" && S.F) add("grad", "Mostra el gradient", () => gradText(S.p));
        if (m === "limit" && S.F) add("conc", "Mostra la conclusió", () => limitText());
        if (m === "derivades" && S.F) {
          add("slope", "Mostra el pendent", () => slopeText());
          add("grad", "Mostra el gradient", () => gradText(S.p));
          add("conc", "Mostra la conclusió", () => diffText());
        }
        if (m === "extrems" && S.F) {
          add("crit", "Troba els punts crítics", () => critText());
          if (S.cons.length) add("cand", "Troba els candidats", () => candText());
          add("hess", "Mostra la hessiana", () => hessText());
        }
        if (m === "canvi") add("jac", "Mostra la jacobiana", () => jacText());
      }
      if (revealMode === "never" && opts.compact) { el.more.hidden = true; return; }
      el.more.hidden = false;
      const extra = [button("Adapta la finestra", () => { chooseWindow(); redraw(); })];
      if (!opts.compact && m !== "canvi" && S.kind === "f") extra.push(button("Baixa la imatge", download));
      el.moreBody.replaceChildren(...items, h("div", { class: "vz-tools" }, extra));
    }

    function reveal(id, label, render) {
      const box = h("div", { class: "vz-reveal" });
      const open = () => {
        S.open.add(id);
        box.replaceChildren(result(render()));
        base(); readout();
        if (id === "slope" || id === "grad") strip();
        changed("reveal");
      };
      if (S.open.has(id)) {
        box.append(result(render()));
        return box;
      }
      const btn = button(label, () => {
        if (revealMode !== "ask" || S.asked.has(id)) { open(); return; }
        S.asked.add(id);
        const i = h("input", { type: "text", class: "field", "aria-label": "Què creus que veuràs?", placeholder: "Què creus que veuràs?" });
        const go = button("Mostra-ho", open), skip = button("Salta", open, "btn small quiet");
        i.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); open(); } });
        box.replaceChildren(h("div", { class: "vz-ask" }, h("span", { class: "vz-label", text: "Què creus que veuràs?" }), i, go, skip));
        i.focus();
      });
      box.append(btn);
      return box;
    }

    // One line per sentence: plain strings would run together («…a a.Resultat numèric…»).
    const result = (r) => linkCitations(h("div", { class: "vz-result" }, ...[].concat(r).map((x) => (typeof x === "string" ? h("p", { text: x }) : x))));

    const vec = (v) => `(${v.map((x) => txt(x)).join("; ")})`;

    function gradText(p) {
      if (!Number.isFinite(S.F(...p))) return [`f no està definida a ${point2(p)}.`];
      const g = gradAt(p);
      return g.every(Number.isFinite) ? [`∇f${point2(p)} ≈ ${vec(g)}`] : [`Sembla que no hi ha gradient a ${point2(p)}: falta alguna derivada parcial.`];
    }
    function slopeText() {
      const v = S.F(...S.p), g = Vis.directional(S.F, S.p, v, [Math.cos(S.dir), Math.sin(S.dir)]);
      if (!Number.isFinite(v)) return ["f no està definida a a."];
      if (!Number.isFinite(g.value)) return [Number.isFinite(g.plus) && Number.isFinite(g.minus) ? `Per un costat ≈ ${txt(g.plus)} i per l'altre ≈ ${txt(g.minus)}: no coincideixen.` : "El quocient no s'estabilitza numèricament."];
      return [`Pendent en la direcció de l'angle ${txt(S.dir * 180 / Math.PI, 0)}°: ≈ ${txt(g.value)}`];
    }
    function limitText() {
      const a = limitPoint(), r = Vis.limit(S.F, a, S.fa), out = [];
      if (r.state === "camins") out.push("Camins diferents donen valors diferents: sembla que el límit no existeix (Proposició 10 del Tema 2).");
      else if (r.state === "existeix") { out.push(`Sembla que el límit existeix i val ${txt(r.L)}.`); if (r.cont) out.push("Coincideix amb f(a): sembla que f és contínua a a."); }
      else if (r.state === "evitable") out.push(`Sembla que el límit val ${txt(r.L)}, diferent de f(a) = ${txt(r.fa)}: f no seria contínua a a.`);
      else if (r.state === "dubtos") out.push(r.why === "camins" ? `Els camins que s'estabilitzen s'acosten a ${txt(r.L)}, però d'altres no s'estabilitzen: no es pot dir res.` : `Els camins provats coincideixen (${txt(r.L)}), però sup |f − L| no tendeix a 0: sembla que el límit no existeix.`);
      else if (r.state === "inestable") out.push(r.creix ? "Els valors creixen sense parar: no hi ha límit finit." : "Els valors no s'estabilitzen: numèricament no es pot dir res.");
      else out.push("No hi ha prou punts definits a prop de a.");
      out.push("Resultat numèric: no és una demostració.");
      return out;
    }
    function diffText() {
      const a = S.p, F = S.F, fa = F(...a), out = [];
      if (!Number.isFinite(fa)) return ["f no està definida a a."];
      const g = Vis.partials(F, a, fa);
      if (!g.every(Number.isFinite)) out.push("Sembla que falta alguna derivada parcial: f no seria diferenciable a a.");
      else {
        const es = [1e-3, 1e-4, 1e-5].map((r) => Vis.planeError(F, a, fa, g, r));
        const small = es.every(Number.isFinite) && es[2] < 1e-2 * (1 + Math.hypot(...g)) && es[2] < es[0];
        const smooth = small || es[2] < 1e-6;
        out.push(smooth ? "L'error del pla tangent sembla tendir a 0: f seria diferenciable a a." : "L'error del pla tangent no sembla tendir a 0: f no seria diferenciable a a.");
        const other = smooth ? null : [0, 1, 2].map((k) => Math.PI * (k + 1) / 5).map((t) => { const u = [Math.cos(t), Math.sin(t)], d = Vis.directional(F, a, fa, u); return Number.isFinite(d.value) ? Math.abs(d.value - (g[0] * u[0] + g[1] * u[1])) : 0; });
        if (other && Math.max(...other) > 1e-2) out.push("Les derivades direccionals no són lineals en u.");
      }
      out.push("Resultat numèric: no és una demostració.");
      return out;
    }
    function critText() {
      S.crit ??= Vis.critical(S.jetFn, ...S.win);
      if (S.crit.many && !S.crit.points.length) return ["Sembla que hi ha infinits punts crítics. Busca'n la corba."];
      const out = S.crit.many ? ["Sembla que hi ha infinits punts crítics, a més d'aquests:"] : [];
      if (!S.crit.points.length) return [out.length ? out[0] : "Cap punt crític a la finestra.", ...out.slice(1)];
      const label = { mínim: "mínim local", màxim: "màxim local", sella: "punt de sella", degenerat: "degenerat: la hessiana no decideix" };
      out.push(list(S.crit.points.map((q) => ({ p: q.p, text: `${label[q.kind]}, f ≈ ${txt(q.v)}` }))));
      return out;
    }
    function hessText() {
      if (!Number.isFinite(S.F(...S.p))) return [`f no està definida a ${point2(S.p)}.`];
      const H = S.jetFn.hess(...S.p), g = gradAt(S.p);
      if (apart(S.p) || !H.flat().every(Number.isFinite)) return [`A ${point2(S.p)} la fórmula no dona la hessiana: cal calcular-hi les derivades segones amb la definició.`];
      const e = Vis.eig(H), out = [`Hf${point2(S.p)} ≈ ((${txt(H[0][0])}; ${txt(H[0][1])}), (${txt(H[1][0])}; ${txt(H[1][1])})), valors propis ≈ ${txt(e[0])} i ${txt(e[1])}`];
      if (Math.hypot(...g) > 1e-3) out.push("En aquest punt el gradient no és 0.");
      return out;
    }
    function candText() {
      const res = S.cand ??= Vis.candidates(S.jetFn, S.cons, ...S.win), out = [];
      if (res.constant) return [`f és constant al conjunt: val ${txt(res.constant.value)} a tots els punts.`];
      if (!res.cands.length) out.push("Cap candidat a la finestra.");
      else out.push(list(res.cands.map((q) => ({ p: q.p, text: `${({ interior: "punt crític interior", lagrange: "Lagrange", singular: "punt singular", cantonada: "cantonada" })[q.type]}, f ≈ ${txt(q.v)}${q.ext ? `: ${REGION_TEXT[q.ext]}${res.bounded ? "" : " (a la finestra)"}` : ""}${q.open ? ", fora del conjunt (vora oberta)" : ""}` }))));
      out.push(!res.bounded ? "El conjunt surt de la finestra: els extrems absoluts poden no existir." : !res.closed ? "El conjunt no és tancat: el màxim o el mínim poden no assolir-se." : "Conjunt compacte: f hi assoleix màxim i mínim (Teorema 23 del Tema 2).");
      out.push("Resultat numèric: en pot faltar algun.");
      return out;
    }
    function jacText() {
      const J = jacobian(S.p), d = det(S.p);
      if (!S.fns.every((f) => Number.isFinite(f.f(...S.p)))) return [`F no està definida a ${point2(S.p)}.`];
      if (!Number.isFinite(d)) return [`Sembla que no hi ha jacobiana a ${point2(S.p)}: falta alguna derivada parcial.`];
      return [`JF${point2(S.p)} ≈ ((${txt(J[0][0])}; ${txt(J[0][1])}), (${txt(J[1][0])}; ${txt(J[1][1])})), det ≈ ${txt(d)}`,
        Math.abs(d) > 1e-6 ? "det ≠ 0: inversa local a prop de a (Teorema 5 del Tema 4)." : "det = 0 (numèricament): el teorema de la funció inversa no s'aplica."];
    }
    function list(rows) {
      return h("ul", { class: "vz-list" }, rows.map((q) => h("li", {}, button(point2(q.p, 3), () => { S.p = q.p.slice(); S.snapped = false; redraw(false); overlay(); strip(); readout(); changed("a"); }, "btn small quiet"), h("span", { text: q.text }))));
    }

    /* ---------- tools and API ---------- */

    function download() {
      const go = (url) => { if (!url) return; const a = h("a", { href: url, download: "grafica.png" }); document.body.append(a); a.click(); a.remove(); };
      if (surfaceOn() && !full3d()) surface.snapshot().then(go); else go(map.snapshot());
    }

    function cite() {
      const m = currentMode();
      const c = (v) => pl(v, 2);
      if (S.kind === "none" && !S.cons.length) return { kind: "punt", text: `Miro el punt $(${c(S.p[0])},${c(S.p[1])})$. ` };
      if (S.kind === "none") return { kind: "punt", text: `El punt $(${c(S.p[0])},${c(S.p[1])})$ ${S.cons.every((k) => k.holds(...S.p)) ? "és" : "no és"} del conjunt. ` };
      if (m === "canvi") { const y = S.fns.map((f) => f.f(...S.p)); return { kind: "punt", text: `$F(${c(S.p[0])},${c(S.p[1])})\\approx(${c(y[0])},${c(y[1])})$. ` }; }
      const p = m === "limit" ? limitPoint() : S.p, v = S.F ? S.F(...p) : NaN;
      if (m === "limit") {
        const path = pathName(c, "^2").replace(/−/g, "-");
        if (working()) return { kind: "cami", text: `Miro $f$ pel camí $${path}$ quan m'acosto a $(${c(p[0])},${c(p[1])})$. ` };
        const r = Vis.alongPath(S.F, p, { at: (t) => S.fam.at(t, S.m) }, 1);
        return { kind: "cami", text: `Pel camí $${path}$, $f$ ${r.state === "ok" ? `sembla acostar-se a $${c(r.value)}$` : "no s'estabilitza"} quan m'acosto a $(${c(p[0])},${c(p[1])})$. ` };
      }
      if (m === "derivades") { const g = Vis.directional(S.F, p, v, [Math.cos(S.dir), Math.sin(S.dir)]); return { kind: "direccio", text: `A $(${c(p[0])},${c(p[1])})$, en la direcció $(${c(Math.cos(S.dir))},${c(Math.sin(S.dir))})$, ${S.open.has("slope") && Number.isFinite(g.value) ? `el pendent que veig és $\\approx ${c(g.value)}$` : "miro el pendent"}. ` }; }
      if (m === "nivells") return { kind: "nivell", text: Number.isFinite(v) ? `La corba de nivell que passa per $(${c(p[0])},${c(p[1])})$ és la de valor $c\\approx ${c(v)}$. ` : `$f$ no està definida a $(${c(p[0])},${c(p[1])})$. ` };
      return { kind: "punt", text: Number.isFinite(v) ? `$f(${c(p[0])},${c(p[1])})\\approx ${c(v)}$. ` : `$f$ no està definida a $(${c(p[0])},${c(p[1])})$. ` };
    }
    function path() {
      // The path on screen in app syntax (t, m·t^k) and for the symbolic checker (t, m*t**k).
      const a = limitPoint(), m = pl(S.m, 2), f = S.fam;
      const bx = (typeof f.x === "function" ? f.x(m) : f.x), by = typeof f.y === "function" ? f.y(m) : f.y;
      const shift = (e, w) => (w === 0 ? e : `${pl(w, 2)}+${e}`);
      const x = shift(bx, a[0]), y = shift(by, a[1]);
      return { x, y, xSym: x.replace(/\^/g, "**"), ySym: y.replace(/\^/g, "**") };
    }

    function changed(type) { opts.onChange?.(api.state(), { type }); }

    function examplesBox() {
      if (opts.compact || opts.readOnly || !opts.examples) return null;
      const s = h("select", { class: "field", "aria-label": "Exemples" }, h("option", { value: "", text: "Exemples" }), opts.examples.map((e, i) => h("option", { value: String(i), text: e.label })));
      s.addEventListener("change", () => { const e = opts.examples[Number(s.value)]; s.value = ""; if (e) { adopt({ f: e.f ?? "", map: e.map ?? null, pieces: null, a: e.a ?? null, fa: e.fa ?? null, constraints: e.constraints || [] }, true); rebuild({ keepWindow: false }); } });
      return s;
    }

    function sideRows() {
      const m = currentMode();
      el.consRow.hidden = !(m === "extrems" || m === "regio" || el.cons.value);
      el.faRow.hidden = !(S.kind === "f" && (m === "limit" || m === "derivades") && !opts.readOnly && (opts.fa !== undefined || S.fa != null || needsFa()));
      el.lhs.replaceChildren(texNode(S.kind === "map" ? "F =" : `${S.name}(${S.labels.map((l) => (l === "φ" ? "\\varphi" : l)).join(",")}) =`));
      el.params.replaceChildren(...Object.entries(S.params).map(([n, spec]) => {
        const i = h("input", { type: "range", min: spec.min, max: spec.max, step: spec.step });
        i.value = spec.value;
        const out = h("output", { text: txt(spec.value, 2) });
        i.addEventListener("input", () => { spec.value = +i.value; out.textContent = txt(spec.value, 2); if (reparam()) schedule(() => { redraw(); changed("params"); }); });
        return h("label", { class: "vz-slider" }, texNode(n), i, out);
      }));
    }
    function reparam() {
      // New values of the parameters: same formula, same window.
      if (S.src.trim() && !parse(S.src, { keepPieces: !!(S.pieces || S.mapPieces) })) return false;
      readConstraints(el.cons.value);
      S.crit = S.cand = S.bd = null;
      return true;
    }
    const needsFa = () => S.fn && S.a && !Number.isFinite(S.fn.f(...S.a));

    function previewFormula() {
      const list = S.fns.length && !S.error ? S.fns.map((f) => f.tex()) : null;
      el.preview.replaceChildren(list ? texNode(S.kind === "map" ? `\\left(${list.join(",\\ ")}\\right)` : S.pieces ? list[list.length - 1] : list[0]) : "");
    }

    function rebuild({ keepWindow = false } = {}) {
      S.open.clear();
      compileAll();
      if (!keepWindow) chooseWindow();
      S.mode = S.kind === "f" ? (S.modeSet ? S.mode : defaultMode()) : S.mode;
      S.modeSet = true;
      stage(); bar(); sideRows(); controls(); fillMore(); previewFormula();
      redraw();
      setNote();
    }
    function setNote() {
      const src = opts.source && opts.fromStatement !== false && S.src && !opts.readOnly ? `Fórmula llegida de l'enunciat${opts.source?.label ? ` de l'exercici ${opts.source.label}` : ""}. Comprova-la.` : "";
      el.note.textContent = src ? `${src} ${NOTE}` : NOTE;
    }

    el.formula.addEventListener("input", () => {
      clearTimeout(inputTimer);
      inputTimer = setTimeout(() => {
        S.src = el.formula.value;
        opts.fromStatement = false;
        S.pieces = S.mapPieces = null;
        S.spec = {};
        S.fa = null;
        S.faText = "";
        rebuild({ keepWindow: S.kind !== "none" });
        changed("f");
      }, 150);
    });
    el.formula.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); clearTimeout(inputTimer); S.src = el.formula.value; opts.fromStatement = false; S.pieces = S.mapPieces = null; rebuild({ keepWindow: true }); changed("f"); } });
    el.cons.addEventListener("change", () => { S.consText = el.cons.value; S.snapped = false; S.crit = S.cand = S.bd = null; if (readConstraints(S.consText)) { chooseWindow(); sideRows(); controls(); fillMore(); redraw(); changed("f"); } });
    el.fa.addEventListener("change", () => { const v = el.fa.value.trim() ? number(el.fa.value) : null; el.fa.setAttribute("aria-invalid", String(el.fa.value.trim() !== "" && v == null)); S.fa = v; S.faText = el.fa.value; setF(); redraw(); changed("f"); });

    const api = {
      set(partial) {
        if (partial.reveal && partial.reveal !== revealMode) {
          revealMode = partial.reveal;
          if (working()) {  // another exercise begins: what was shown of the last one goes, from the plot too
            S.open.clear(); S.asked.clear();
            S.crit = S.cand = null;
            S.plane = S.taylor = S.linear = S.detCurve = false;
            S.tail = "quotient";
            // The point may be on one of the points that were computed, and so may the one chosen for the limit.
            if (S.aPicked) { S.a = null; S.aPicked = false; }
            S.p = firstPoint();
            S.snapped = false;
          }
          controls(); fillMore();
          redraw(false);
        }
        if (Object.keys(partial).every((k) => k === "reveal")) return;
        // Typing in the host changes the formula: the window stays unless the function is a new one.
        const sameF = partial.f === undefined || partial.f === S.src || (S.src && partial.f && S.kind === "f");
        adopt(partial);
        if (partial.mode && partial.mode !== "auto" && MODES.some(([id]) => id === partial.mode)) { S.mode = partial.mode; S.modeSet = true; }
        const structural = ["f", "map", "pieces", "constraints", "params", "labels"].some((k) => partial[k] !== undefined);
        if (structural) { rebuild({ keepWindow: sameF && partial.map === undefined && partial.labels === undefined }); }
        else if (partial.fa !== undefined) { setF(); redraw(); sideRows(); }
        else { controls(); fillMore(); redraw(partial.a !== undefined); }
        if (partial.fa !== undefined) el.fa.value = S.faText;
      },
      state() {
        return { f: S.kind === "map" ? null : S.src || null, map: S.kind === "map" ? S.fns.map((f) => f.expr()) : null, a: S.kind === "f" && S.mode === "limit" ? limitPoint() : S.p, fa: S.fa, special: S.a,
          window: S.win, mode: currentMode(), m: S.m, family: S.fam.id, dir: S.dir, levels: S.levelsAsked, params: S.paramValues(), constraints: S.cons.map((c) => c.src), paths: S.paths, camera: null };
      },
      cite, path,
      resize() { map.resize(); map2.resize(); surface.resize(); },
      focusPoint() { map.focus(); },
      snapshot: () => Promise.resolve(surfaceOn() && !full3d() ? surface.snapshot() : map.snapshot()),
      destroy() {
        alive = false;
        cancelAnimationFrame(frame);
        clearTimeout(inputTimer);
        clearTimeout(t3);
        ro.disconnect();
        themeMq.removeEventListener("change", retheme);
        window.removeEventListener("resize", onWindow);
        map.destroy(); map2.destroy(); surface.destroy();
        root.remove();
      },
      node: root,
    };

    /* host buttons */
    for (const { b } of hostActions) el.actions.append(b);
    const ro = new ResizeObserver(() => schedule(() => { stage(); bar(); map.resize(); surface.resize(); }));
    ro.observe(root);
    const onWindow = () => schedule(() => { map.resize(); map2.resize(); surface.resize(); });
    window.addEventListener("resize", onWindow);
    // Light and dark: same state, new colours.
    const themeMq = matchMedia("(prefers-color-scheme: dark)");
    const retheme = () => { if (!alive) return; base(); if (S.kind === "map") drawImage(); strip(); surface.theme(); };
    themeMq.addEventListener("change", retheme);

    adopt(opts, true);
    if (S.mode !== "limit" && S.a) S.p = S.a.slice();
    if (opts.fa != null) { el.fa.value = String(opts.fa); S.faText = String(opts.fa); }
    S.modeSet = false;
    if (modeGiven && modeGiven !== "canvi" && modeGiven !== "regio") { S.mode = modeGiven; S.modeSet = true; }
    if (opts.mode === "extrems" && opts.constraints?.length) S.consText = opts.constraints.join("\n");
    S.own = opts.paths === undefined || opts.paths === null || !opts.paths.some((p) => !p.name);
    if (opts.window) S.win = opts.window;
    S.taylorShown = /Taylor|polinomi/i.test(opts.taylorHint || "");
    if (!S.a) {
      // No special point: the first point is off centre, so nothing degenerate sits on it.
      const R = S.win[0][1] - S.win[0][0];
      S.p = [S.win[0][0] + R * 0.65, S.win[1][0] + R * 0.6];
    }
    rebuild();
    if (!S.a) S.p = firstPoint();
    if (S.kind === "map" && !S.a) { const [X, Y] = S.win; S.size = 0.3 * Math.min(X[1] - X[0], Y[1] - Y[0]); }
    if (S.kind === "map") S.size = Math.min(S.size, 0.35 * Math.min(S.win[0][1] - S.win[0][0], S.win[1][1] - S.win[1][0]));
    controls();
    redraw();
    return api;
  }

  /* ---------- exercise, link and page ---------- */

  function visualForExercise(ex) { return Vis.latex.forExercise(ex); }

  const OLD = { explorador: 1, punt: 1, canvis: 1, grafic: 1 };

  function visualLink(...args) {
    // visualLink({ f, a, fa, g, map, mode }) or, as the old links did, visualLink("explorador", {...}).
    const [id, params] = typeof args[0] === "string" ? args : ["", args[0] || {}];
    const p = { ...params };
    const flat = {};
    for (const [k, v] of Object.entries(p)) if (v != null && v !== "" && !(Array.isArray(v) && !v.length)) flat[k] = Array.isArray(v) ? v.join(k === "g" || k === "constraints" ? ";" : ",") : String(v);
    if (flat.constraints) { flat.g = flat.constraints; delete flat.constraints; }
    const q = new URLSearchParams(flat).toString();
    return `#/visual${id && OLD[id] ? `/${id}` : ""}${q ? `?${q}` : ""}`;
  }

  function optionsFrom(part) {
    // "" | "?f=…" | "explorador?f=…&g=…" | "punt?f=…&a=…" | "canvis?F1=…&F2=…"
    const [id, query = ""] = (part || "").replace(/^\//, "").split("?");
    const q = new URLSearchParams(query), o = {};
    const numbers = (s) => { const v = (s || "").split(",").map(Number); return v.length === 2 && v.every(Number.isFinite) ? v : null; };
    if (q.get("F1") && q.get("F2")) o.map = [q.get("F1"), q.get("F2")];
    else if (q.get("f")) o.f = q.get("f");
    if (numbers(q.get("a"))) o.a = numbers(q.get("a"));
    if (q.get("fa") != null) o.fa = Number.isFinite(Number(q.get("fa"))) ? Number(q.get("fa")) : q.get("fa");
    if (q.get("g")) o.constraints = q.get("g").split(";").map((s) => s.trim()).filter(Boolean);
    if (q.get("vars")) o.labels = q.get("vars").split(",");
    if (q.get("ex")) o.source = { label: q.get("ex") };
    const mode = q.get("mode");
    if (mode && MODES.some(([m]) => m === mode)) o.mode = mode;
    else if (id === "punt") o.mode = o.a ? "limit" : "limit";
    else if (o.constraints?.length) o.mode = "extrems";
    return o;
  }

  const EXAMPLES = [
    { label: "x³ + y³ − 3xy", f: "x^3 + y^3 - 3xy" },
    { label: "x² − y²", f: "x^2 - y^2" },
    { label: "sin x + sin y + cos(x+y)", f: "sin(x) + sin(y) + cos(x+y)" },
    { label: "xy / (x² + y²)", f: "x*y/(x^2 + y^2)", a: [0, 0] },
    { label: "x − x² − y² al disc x² + y² ≤ 1", f: "x - x^2 - y^2", constraints: ["x^2 + y^2 <= 1"] },
    { label: "x sobre l'el·lipse x² + 2y² = 3", f: "x", constraints: ["x^2 + 2*y^2 = 3"] },
    { label: "(x²y, xy²)", map: ["x^2*y", "x*y^2"] },
    { label: "polars (r cos φ, r sin φ)", map: ["x*cos(y)", "x*sin(y)"] },
  ];

  let page = null;

  function viewVisual(part) {
    if (typeof show === "function") show("visual");
    const root = document.querySelector("#view-visual");
    page?.destroy();
    page = null;
    if (typeof crumbs === "function") crumbs([["Inici", "#/"], ["Visualitzador", null]]);
    const o = optionsFrom(part);
    if (!o.f && !o.map && !o.constraints) o.f = "x^3 + y^3 - 3xy";
    const host = h("div", { class: "vz-host" });
    root.replaceChildren(h("h1", { class: "sr", text: "Visualitzador" }), host);
    let timer = 0;
    // The state goes to the URL without a new history entry or a route change: a reload and a link keep it.
    const onChange = (s, { type } = {}) => {
      if (type === "drag") return;
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (!root.contains(host) || !location.hash.startsWith("#/visual")) return;
        const params = { mode: s.mode === "canvi" || s.mode === "regio" ? null : s.mode };
        if (s.map) { [params.F1, params.F2] = s.map; } else if (s.f) params.f = s.f;
        if (s.constraints.length) params.constraints = s.constraints;
        const a = s.special || (s.mode === "limit" ? s.a : null);
        if (a) params.a = a.map((v) => Vis.plain(v, 4));
        if (s.fa != null) params.fa = s.fa;
        history.replaceState(history.state, "", visualLink(params));
      }, 400);
    };
    page = mountVisual(host, { ...o, compact: false, reveal: "free", examples: EXAMPLES, onChange });
  }

  window.addEventListener("hashchange", () => {
    if (page && !location.hash.startsWith("#/visual")) { page.destroy(); page = null; }
  });

  Object.assign(window, { mountVisual, visualForExercise, viewVisual, visualLink });
})();
