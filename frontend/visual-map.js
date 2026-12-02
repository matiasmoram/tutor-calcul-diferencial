"use strict";

/* The map of the Visualitzador: a canvas with equal units on both axes, level curves, curves, a region, paths, arrows and
   points that are dragged with the mouse, a finger or the keyboard. It draws what it is given (a scene) and reports what
   the person does; it knows no mathematics of the exercise. Vis.createMap(hooks) -> { node, setWindow, draw, … }.

   hooks: onDrag(id, [x, y], phase)  phase "start" | "move" | "end"; id of a draggable of the scene
          onPick([x, y])             a click on the background
          onView()                   pan, zoom or resize: the scene has to be sampled again
          onKey(event)               keys the map does not use (arrows, brackets…) while it has the focus
   scene: { sample, levels, step, fill, curves[], thin[], veil(x, y), marks[], handles[], paths[], arrows[], areas[], lines[],
            levelLines[], overlay only }  - see draw() */

(() => {
  const css = (name, fallback) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
  const dark = () => (document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches);

  // Colours of the art direction, with the same values if the page has not defined the tokens.
  const PALETTE = {
    light: { sheet: "#FFFFFF", ground: "#E4ECF2", ink: "#14212B", ink2: "#4A5B68", blue: "#00609C", red: "#B3202C", green: "#1B7046", c: ["#003E66", "#00609C", "#3C8ABF"] },
    dark: { sheet: "#172533", ground: "#0F1A24", ink: "#E8EEF3", ink2: "#A9B8C5", blue: "#8FC7F2", red: "#FF9C92", green: "#8FD9A8", c: ["#CBE6FA", "#8FC7F2", "#6AA3C4"] },
  };
  const hex = (c) => {
    if (/^#[0-9a-f]{6}$/i.test(c)) return [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
    const m = /rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/.exec(c);
    return m ? [1, 2, 3].map((i) => Number(m[i])) : [128, 128, 128];
  };
  const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  const rgb = (v) => `rgb(${v.map((x) => Math.round(x)).join(",")})`;

  function theme() {
    const d = PALETTE[dark() ? "dark" : "light"], q = (n, k) => css(n, d[k]);
    const t = { sheet: q("--sheet", "sheet"), ground: q("--ground", "ground"), ink: q("--ink", "ink"), ink2: q("--ink-2", "ink2"),
      blue: q("--blue", "blue"), red: css("--point", css("--red", d.red)), green: q("--green", "green"), font: css("--font-ui", "system-ui, sans-serif"),
      c: [1, 2, 3].map((i) => css(`--c${i}`, d.c[i - 1])) };
    for (const k of ["sheet", "ground", "ink", "ink2", "blue", "red", "green"]) t[k] = rgb(hex(t[k]));
    // Low values are the strong ones: a tint of blue on the sheet, and lines from c1 (low) to c3 (high).
    t.lo = rgb(mix(hex(t.sheet), hex(t.blue), 0.22));
    const ramp = t.c.map(hex);
    t.line = (u) => rgb(u < 0.5 ? mix(ramp[0], ramp[1], u * 2) : mix(ramp[1], ramp[2], u * 2 - 1));
    return t;
  }
  Vis.theme = theme;

  function createMap(hooks = {}) {
    const node = document.createElement("div");
    node.className = "vz-map";
    const base = document.createElement("canvas"), ov = document.createElement("canvas");
    ov.className = "vz-ov";
    base.setAttribute("aria-hidden", "true");
    ov.tabIndex = 0;
    ov.setAttribute("role", "application");
    ov.setAttribute("aria-roledescription", "mapa");
    node.append(base, ov);

    let W = 0, H = 0, dpr = 1, scene = null, tone = theme();
    let view = { cx: 0, cy: 0, u: 60 };          // centre and pixels per unit
    let wanted = [[-2, 2], [-2, 2]];             // ranges that must stay in sight
    let auto = true;                             // the view follows `wanted` until the person pans or zooms


    const X = (x) => W / 2 + (x - view.cx) * view.u, Y = (y) => H / 2 - (y - view.cy) * view.u;
    const ux = (p) => view.cx + (p - W / 2) / view.u, uy = (p) => view.cy - (p - H / 2) / view.u;

    function fit() {
      if (!W || !H) return;
      const [a, b] = wanted[0], [c, d] = wanted[1];
      view = { cx: (a + b) / 2, cy: (c + d) / 2, u: Math.max(1e-6, Math.min(W / Math.max(1e-9, b - a), H / Math.max(1e-9, d - c))) };
    }

    function measure() {
      const r = node.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.round(r.width), h = Math.round(r.height);
      if (w < 2 || h < 2) return false;
      W = w; H = h;
      for (const c of [base, ov]) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
      if (auto) fit();
      return true;
    }

    const api = {
      node,
      get size() { return [W, H]; },
      get auto() { return auto; },
      window: () => [[ux(0), ux(W)], [uy(H), uy(0)]],
      unitsPerPixel: () => 1 / view.u,
      toUnit: (px, py) => [ux(px), uy(py)],
      toPixel: (p) => [X(p[0]), Y(p[1])],
      setWindow(XR, YR) { wanted = [XR, YR]; auto = true; fit(); },
      view: () => ({ ...view }),
      setView(v) { view = { ...v }; auto = false; },
      resize() { const ok = measure(); if (ok) hooks.onView?.("resize"); return ok; },
      draw(next) { scene = next; tone = theme(); paintBase(); paintOverlay(); },
      overlay(patch) { scene = { ...scene, ...patch }; paintOverlay(); },
      theme: () => tone,
      focus() { ov.focus({ preventScroll: true }); },
      setLabel(s) { ov.setAttribute("aria-label", s); },
      snapshot() {
        const c = document.createElement("canvas");
        c.width = base.width; c.height = base.height;
        const g = c.getContext("2d");
        g.fillStyle = tone.sheet;
        g.fillRect(0, 0, c.width, c.height);
        g.drawImage(base, 0, 0);
        g.drawImage(ov, 0, 0);
        return c.toDataURL("image/png");
      },
      destroy() { ro.disconnect(); node.remove(); },
    };

    const ro = new ResizeObserver(() => api.resize());
    ro.observe(node);

    /* ---------- base: fill, level curves, axes ---------- */

    const num = (v) => Vis.text(v, 4);
    const strokeSegments = (c, s) => {
      c.beginPath();
      for (let k = 0; k < s.length; k += 4) { c.moveTo(X(s[k]), Y(s[k + 1])); c.lineTo(X(s[k + 2]), Y(s[k + 3])); }
      c.stroke();
    };

    function label(c, text, x, y) {
      c.lineWidth = 5; c.strokeStyle = tone.sheet; c.lineJoin = "round";
      c.strokeText(text, x, y); c.fillStyle = tone.ink2; c.fillText(text, x, y);
    }

    function paintBase() {
      const c = base.getContext("2d");
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.clearRect(0, 0, W, H);
      if (!scene || !W) return;
      const g = scene.sample;
      if (g && scene.fill !== false) paintFill(c, g, scene.lo, scene.hi);
      if (scene.veil) paintVeil(c, scene.veil);
      paintAxes(c, "lines");
      c.lineCap = "round"; c.lineJoin = "round";
      if (g) {
        const L = scene.levels || [], used = [], n = Math.max(1, L.length - 1);
        c.font = `500 13px ${tone.font}`; c.textAlign = "center"; c.textBaseline = "middle";
        const segs = L.map((l) => Vis.segments(g, l));
        L.forEach((l, i) => { c.strokeStyle = tone.line(i / n); c.lineWidth = 1.4; c.setLineDash([]); strokeSegments(c, segs[i]); });
        L.forEach((l, i) => { if (i % Math.max(1, Math.ceil(L.length / 8)) === 0 || l === 0) placeLabel(c, segs[i], num(l), used); });
        for (const k of scene.studied || []) { c.strokeStyle = tone.ink; c.lineWidth = 2.2; strokeSegments(c, Vis.segments(g, k)); }
      }
      for (const t of scene.thin || []) { c.strokeStyle = tone.ink; c.lineWidth = 1.6; c.setLineDash([6, 5]); strokeSegments(c, t); }
      c.setLineDash([]);
      for (const k of scene.curves || []) {
        c.strokeStyle = k.color === "point" ? tone.red : tone.ink; c.lineWidth = k.width || 3; c.setLineDash(k.dash || []);
        strokeSegments(c, k.segs);
      }
      c.setLineDash([]);
      for (const k of scene.families || []) {
        c.strokeStyle = k.color === "a" ? tone.ink : tone.line(0.5); c.lineWidth = 1.1; c.globalAlpha = 0.75;
        c.beginPath();
        for (const poly of k.lines) poly.forEach((p, i) => (Number.isFinite(p[0]) && Number.isFinite(p[1]) ? c[i && Number.isFinite(poly[i - 1][0]) ? "lineTo" : "moveTo"](X(p[0]), Y(p[1])) : null));
        c.stroke();
        c.globalAlpha = 1;
      }
      paintAxes(c, "text");
    }

    function placeLabel(c, s, text, used) {
      let best = null;
      for (let k = 0; k < s.length; k += 4) {
        const x = X((s[k] + s[k + 2]) / 2), y = Y((s[k + 1] + s[k + 3]) / 2);
        if (x < 30 || x > W - 30 || y < 18 || y > H - 24) continue;
        const d = used.length ? Math.min(...used.map((u) => Math.hypot(u[0] - x, u[1] - y))) : 1e9;
        const flat = Math.abs(s[k + 1] - s[k + 3]) / (Math.abs(s[k] - s[k + 2]) + 1e-12);
        const score = Math.min(d, 120) - 40 * Math.min(flat, 2);
        if (d > 54 && (!best || score > best.score)) best = { x, y, score };
      }
      if (best) { used.push([best.x, best.y]); label(c, text, best.x, best.y); }
    }

    function paintFill(c, g, lo, hi) {
      const { n, m } = g, img = new ImageData(n, m);
      const a = hex(tone.lo), b = hex(tone.sheet);
      for (let j = 0; j < m; j++) for (let i = 0; i < n; i++) {
        const v = g.z[j * n + i], k = ((m - 1 - j) * n + i) * 4;
        if (!Number.isFinite(v)) continue;  // undefined: the ground shows through
        const t = hi > lo ? Math.max(0, Math.min(1, (v - lo) / (hi - lo))) : 0.5;
        for (let q = 0; q < 3; q++) img.data[k + q] = a[q] + (b[q] - a[q]) * t;
        img.data[k + 3] = 255;
      }
      const off = document.createElement("canvas");
      off.width = n; off.height = m;
      off.getContext("2d").putImageData(img, 0, 0);
      c.imageSmoothingQuality = "high";
      const x0 = X(g.X[0]), x1 = X(g.X[1]), y0 = Y(g.Y[1]), y1 = Y(g.Y[0]);
      c.drawImage(off, 0.5, 0.5, n - 1, m - 1, x0, y0, x1 - x0, y1 - y0);
    }

    function paintVeil(c, inside) {
      // Everything outside the set is covered by the ground of the page, softly.
      const n = 4, off = document.createElement("canvas");
      off.width = Math.max(1, Math.ceil(W / n)); off.height = Math.max(1, Math.ceil(H / n));
      const g = off.getContext("2d"), img = g.createImageData(off.width, off.height), b = hex(tone.ground);
      for (let j = 0; j < off.height; j++) for (let i = 0; i < off.width; i++) {
        const k = (j * off.width + i) * 4, inn = inside(ux((i + 0.5) * n), uy((j + 0.5) * n));
        img.data[k] = b[0]; img.data[k + 1] = b[1]; img.data[k + 2] = b[2]; img.data[k + 3] = inn ? 0 : 200;
      }
      g.putImageData(img, 0, 0);
      c.imageSmoothingEnabled = true;
      c.drawImage(off, 0, 0, off.width * n, off.height * n);
    }

    function paintAxes(c, what) {
      const st = Vis.niceStep((ux(W) - ux(0)) / 6), x0 = X(0), y0 = Y(0);
      if (what === "lines") {
        c.strokeStyle = tone.ink; c.lineWidth = 1; c.setLineDash([]); c.globalAlpha = 0.12;
        c.beginPath();
        for (let k = Math.ceil(ux(0) / st); k * st < ux(W); k++) if (k) { c.moveTo(X(k * st), 0); c.lineTo(X(k * st), H); }
        for (let k = Math.ceil(uy(H) / st); k * st < uy(0); k++) if (k) { c.moveTo(0, Y(k * st)); c.lineTo(W, Y(k * st)); }
        c.stroke();
        c.globalAlpha = 0.55; c.beginPath();
        c.moveTo(x0, 0); c.lineTo(x0, H); c.moveTo(0, y0); c.lineTo(W, y0);
        c.stroke(); c.globalAlpha = 1;
        return;
      }
      c.font = `400 13px ${tone.font}`; c.textBaseline = "middle";
      const ax = Math.min(H - 12, Math.max(12, y0)), ay = Math.min(W - 14, Math.max(26, x0));
      for (let k = Math.ceil(ux(0) / st); k * st < ux(W); k++) if (k && X(k * st) > 24 && X(k * st) < W - 24) { c.textAlign = "center"; label(c, num(k * st), X(k * st), ax < H - 24 ? ax + 12 : ax - 2); }
      for (let k = Math.ceil(uy(H) / st); k * st < uy(0); k++) if (k && Y(k * st) > 16 && Y(k * st) < H - 14) { c.textAlign = "right"; label(c, num(k * st), ay - 6, Y(k * st)); }
      c.textAlign = "right"; c.font = `italic 500 14px ${tone.font}`;
      label(c, scene?.axes?.[0] ?? "x", W - 6, Math.min(H - 14, Math.max(14, y0 - 12)));
      c.textAlign = "left"; label(c, scene?.axes?.[1] ?? "y", Math.min(W - 18, x0 + 8), 12);
    }

    /* ---------- overlay: what moves ---------- */

    function poly(c, pts) {
      c.beginPath();
      pts.forEach((p, i) => (Number.isFinite(p[0]) && Number.isFinite(p[1]) ? c[i && Number.isFinite(pts[i - 1][0]) && Number.isFinite(pts[i - 1][1]) ? "lineTo" : "moveTo"](X(p[0]), Y(p[1])) : null));
      c.stroke();
    }

    function paintOverlay() {
      const c = ov.getContext("2d");
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.clearRect(0, 0, W, H);
      if (!scene || !W) return;
      c.lineCap = "round"; c.lineJoin = "round";
      for (const a of scene.areas || []) {
        c.fillStyle = a.color === "point" ? tone.red : tone.ink; c.globalAlpha = 0.16;
        c.beginPath(); a.pts.forEach((p, i) => c[i ? "lineTo" : "moveTo"](X(p[0]), Y(p[1]))); c.closePath(); c.fill();
        c.globalAlpha = 1; c.strokeStyle = tone.ink; c.lineWidth = 2; c.setLineDash(a.dash || []); poly(c, [...a.pts, a.pts[0]]); c.setLineDash([]);
      }
      if (scene.levelAt != null && scene.sample) { c.strokeStyle = tone.red; c.lineWidth = 2; c.setLineDash([]); strokeSegments(c, Vis.segments(scene.sample, scene.levelAt)); }
      (scene.paths || []).forEach((p) => {
        c.strokeStyle = tone.ink; c.lineWidth = 2.2; c.setLineDash(p.dash || []);
        poly(c, p.pts); c.setLineDash([]);
        if (p.label && p.pts.length) labelPath(c, p);
      });
      for (const a of scene.arrows || []) paintArrow(c, a);
      for (const m of scene.marks || []) paintMark(c, m);
      for (const h of scene.handles || []) {
        c.beginPath(); c.arc(X(h.p[0]), Y(h.p[1]), h.r || 6, 0, 7);
        c.fillStyle = h.kind === "point" ? tone.red : tone.ink; c.fill();
        c.lineWidth = 2.5; c.strokeStyle = tone.sheet; c.stroke();
        if (h.label) {
          c.font = `600 14px ${tone.font}`; c.textBaseline = "middle";
          const n = h.away ? Math.hypot(...h.away) : 0;
          if (n > 1e-9) { c.textAlign = "center"; label(c, h.label, X(h.p[0]) - (h.away[0] / n) * 17, Y(h.p[1]) + (h.away[1] / n) * 17); }
          else { c.textAlign = "left"; label(c, h.label, X(h.p[0]) + 11, Y(h.p[1]) - 11); }
        }
      }
    }

    function labelPath(c, p) {
      // At the last point of the path that is inside the window.
      const inside = p.pts.filter((q) => Number.isFinite(q[0]) && Number.isFinite(q[1]) && X(q[0]) > 16 && X(q[0]) < W - 16 && Y(q[1]) > 16 && Y(q[1]) < H - 16);
      const e = inside[inside.length - 1];
      if (!e) return;
      c.font = `600 14px ${tone.font}`; c.textAlign = "center"; c.textBaseline = "middle";
      label(c, p.label, X(e[0]) + 12, Y(e[1]) - 10);
    }

    function paintArrow(c, a) {
      const p = [X(a.from[0]), Y(a.from[1])], n = Math.hypot(a.vec[0], a.vec[1]);
      if (!(n > 1e-12)) return;
      const len = a.px ?? Math.min(90, 26 + n * view.u * 0.25), d = [a.vec[0] / n, -a.vec[1] / n], t = Math.atan2(d[1], d[0]);
      const q = [p[0] + d[0] * len, p[1] + d[1] * len];
      c.strokeStyle = c.fillStyle = a.kind === "point" ? tone.red : tone.ink; c.lineWidth = 2; c.setLineDash([]);
      c.beginPath(); c.moveTo(...p); c.lineTo(q[0] - d[0] * 6, q[1] - d[1] * 6); c.stroke();
      c.beginPath(); c.moveTo(...q);
      c.lineTo(q[0] - 11 * Math.cos(t - 0.42), q[1] - 11 * Math.sin(t - 0.42));
      c.lineTo(q[0] - 11 * Math.cos(t + 0.42), q[1] - 11 * Math.sin(t + 0.42)); c.closePath(); c.fill();
      if (a.label) { c.font = `600 14px ${tone.font}`; c.textAlign = "center"; c.textBaseline = "middle"; label(c, a.label, q[0] + d[0] * 14, q[1] + d[1] * 14); }
    }

    const SHAPES = { mínim: "circle", màxim: "diamond", sella: "cross", degenerat: "square", candidat: "diamond" };
    function paintMark(c, m) {
      const x = X(m.p[0]), y = Y(m.p[1]), r = 6, s = SHAPES[m.kind] || "circle";
      c.strokeStyle = tone.ink; c.fillStyle = tone.sheet; c.lineWidth = 2.2; c.setLineDash([]);
      c.beginPath();
      if (s === "circle") c.arc(x, y, r, 0, 7);
      else if (s === "diamond") { c.moveTo(x, y - r - 1); c.lineTo(x + r + 1, y); c.lineTo(x, y + r + 1); c.lineTo(x - r - 1, y); c.closePath(); }
      else if (s === "square") c.rect(x - r, y - r, 2 * r, 2 * r);
      else { c.moveTo(x - r, y - r); c.lineTo(x + r, y + r); c.moveTo(x - r, y + r); c.lineTo(x + r, y - r); }
      if (s !== "cross") c.fill();
      c.stroke();
      if (m.label) { c.font = `500 13px ${tone.font}`; c.textAlign = "left"; c.textBaseline = "middle"; label(c, m.label, x + 12, y); }
    }

    /* ---------- pointer, touch, keyboard ---------- */

    const pointers = new Map();
    let drag = null, pinch = null, moved = false, start = null;

    const local = (e) => { const r = ov.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    function hit(x, y, touch) {
      const R = touch ? 28 : 14;
      let best = null;
      for (const h of scene?.handles || []) {
        if (h.fixed) continue;
        const d = Math.hypot(X(h.p[0]) - x, Y(h.p[1]) - y);
        if (d < R && (!best || d < best.d)) best = { id: h.id, d };
      }
      return best?.id ?? null;
    }

    ov.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      ov.setPointerCapture(e.pointerId);
      const p = local(e);
      pointers.set(e.pointerId, p);
      if (pointers.size === 2) {
        const [a, b] = [...pointers.values()];
        if (drag?.id) hooks.onDrag?.(drag.id, drag.last, "end");
        drag = null;
        pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), u: view.u, mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] };
        return;
      }
      moved = false; start = p;
      const id = hit(...p, e.pointerType !== "mouse");
      drag = { id, pan: !id, from: { ...view }, at: p, last: null };
      if (id) hooks.onDrag?.(id, [ux(p[0]), uy(p[1])], "start");
      ov.style.cursor = id ? "grabbing" : "move";
    });
    ov.addEventListener("pointermove", (e) => {
      const p = local(e);
      if (!pointers.has(e.pointerId)) { ov.style.cursor = hit(...p, e.pointerType !== "mouse") ? "grab" : "crosshair"; return; }
      pointers.set(e.pointerId, p);
      if (pinch && pointers.size === 2) {
        const [a, b] = [...pointers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        const k = Math.max(0.2, Math.min(5, d / (pinch.d || 1)));
        zoomAt(pinch.mid, pinch.u * k, true);
        return;
      }
      if (!drag) return;
      if (!moved && Math.hypot(p[0] - start[0], p[1] - start[1]) > 4) moved = true;
      if (drag.id) { drag.last = [ux(p[0]), uy(p[1])]; hooks.onDrag?.(drag.id, drag.last, "move"); return; }
      if (moved) {
        view.cx = drag.from.cx - (p[0] - drag.at[0]) / view.u; view.cy = drag.from.cy + (p[1] - drag.at[1]) / view.u;
        auto = false;
        hooks.onView?.("pan");
      }
    });
    const up = (e) => {
      const p = local(e);
      const wasPinch = !!pinch;
      pointers.delete(e.pointerId);
      if (pinch) { if (pointers.size < 2) pinch = null; hooks.onView?.("settle"); return; }
      if (!drag) return;
      if (drag.id) hooks.onDrag?.(drag.id, [ux(p[0]), uy(p[1])], "end");
      else if (!moved && !wasPinch) hooks.onPick?.([ux(p[0]), uy(p[1])]);
      else if (moved) hooks.onView?.("settle");
      drag = null;
      ov.style.cursor = "crosshair";
    };
    ov.addEventListener("pointerup", up);
    ov.addEventListener("pointercancel", (e) => { pointers.delete(e.pointerId); pinch = null; drag = null; });

    function zoomAt([mx, my], u, silent) {
      const a = [ux(mx), uy(my)];
      view.u = Math.max(0.02, Math.min(1e6, u));
      view.cx = a[0] - (mx - W / 2) / view.u; view.cy = a[1] + (my - H / 2) / view.u;
      auto = false;
      hooks.onView?.(silent ? "pan" : "settle");
    }
    let wheelTimer = 0;
    ov.addEventListener("wheel", (e) => {
      // The page keeps its scroll: the wheel zooms only with a modifier or when the map has the focus.
      if (!(e.ctrlKey || e.metaKey || document.activeElement === ov)) return;
      e.preventDefault();
      zoomAt(local(e), view.u * Math.exp(-e.deltaY * 0.0015), true);
      clearTimeout(wheelTimer);
      wheelTimer = setTimeout(() => hooks.onView?.("settle"), 120);
    }, { passive: false });
    ov.addEventListener("keydown", (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "+" || e.key === "=") zoomAt([W / 2, H / 2], view.u * 1.25);
      else if (e.key === "-") zoomAt([W / 2, H / 2], view.u / 1.25);
      else if (e.key === "0") { auto = true; fit(); hooks.onView?.("settle"); }
      else { hooks.onKey?.(e); return; }
      e.preventDefault();
    });

    return api;
  }

  Vis.createMap = createMap;
})();
