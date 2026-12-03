"use strict";

/* The home page's figure: level curves of a function, with the curve through the pointer and the gradient there.
   SVG, so that the home page does not load Plotly. The curves come from Vis.grid and Vis.contourLines (visual-core.js); the
   colours from the --c* tokens. The function is not in the course's collection: the drawing answers no exercise. */

const FIGURA = {
  f: (x, y) => x ** 3 + y ** 3 - 3 * x * y,
  grad: (x, y) => [3 * x * x - 3 * y, 3 * y * y - 3 * x],
  tex: "f(x,y)=x^3+y^3-3xy",
  src: "x^3 + y^3 - 3*x*y",
  text: "f(x, y) = x³ + y³ − 3xy",
  // [level, class]: strong near the minimum, faint far from it; 0 is the level through the saddle.
  levels: [[-0.9, 1], [-0.55, 1], [0, 0], [0.4, 2], [1, 2], [2, 3], [3.5, 3], [5.5, 3], [8, 4], [12, 4], [18, 5], [26, 5],
    [-2.2, 3], [-5, 4], [-9, 4], [-15, 5], [-24, 5]],
  start: [1.6, 0.5],
};

function figuraCorbes() {
  // Without the plot's files (a blocked download) the home page has no figure.
  if (typeof Vis === "undefined" || typeof Vis.grid !== "function" || typeof Vis.contourLines !== "function") return null;
  const NS = "http://www.w3.org/2000/svg";
  const S = (tag, attrs) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    return n;
  };
  const svg = S("svg", { class: "fig", role: "img", "aria-label": `Corbes de nivell de ${FIGURA.text}` });
  const read = el("span", { class: "fig-read", "aria-hidden": "true" });
  const link = el("a", { href: `#/visual?${new URLSearchParams({ f: FIGURA.src })}`, text: "Obre-la al visualitzador" });
  const node = el("figure", { class: "home-fig" }, svg,
    el("figcaption", {}, el("span", { class: "course" }, tex(FIGURA.tex)), link, read));

  let view = null, point = FIGURA.start, frame = 0;
  const num = (v) => (Math.abs(v) < 0.005 ? "0" : String(+v.toFixed(2)));

  function path(level, g) {
    return Vis.contourLines(g, level).map((l) => "M" + l.map(([x, y]) => `${view.X(x).toFixed(1)} ${view.Y(y).toFixed(1)}`).join("L")).join("");
  }

  function draw() {
    const { width: w, height: h } = svg.getBoundingClientRect();
    if (!w || !h) return;
    const u = Math.min(w, h) / 4, cx = w * 0.4, cy = h * 0.6;
    const xr = [-cx / u, (w - cx) / u], yr = [-(h - cy) / u, cy / u];
    view = { u, cx, cy, X: (x) => cx + x * u, Y: (y) => cy - y * u, g: Vis.grid(FIGURA.f, xr, yr, Math.round(w / 4), Math.round(h / 4)) };
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    view.hover = S("g", {});
    svg.replaceChildren(...FIGURA.levels.map(([lv, k]) => S("path", { class: `cv k${k}`, d: path(lv, view.g) })), view.hover);
    probe();
  }

  function probe() {
    frame = 0;
    const [x, y] = point, [gx, gy] = FIGURA.grad(x, y), n = Math.hypot(gx, gy);
    const px = view.X(x), py = view.Y(y);
    const parts = [S("path", { class: "cv hov", d: path(FIGURA.f(x, y), view.g) })];
    if (n > 1e-3) {
      const len = Math.min(90, 26 + n * 7), ux = gx / n, uy = -gy / n, ax = px + ux * len, ay = py + uy * len;
      parts.push(S("line", { class: "grad", x1: px, y1: py, x2: ax - ux * 8, y2: ay - uy * 8 }),
        S("path", { class: "grad-head", d: `M${ax} ${ay}L${ax - ux * 12 - uy * 5} ${ay - uy * 12 + ux * 5}L${ax - ux * 12 + uy * 5} ${ay - uy * 12 - ux * 5}Z` }));
    }
    parts.push(S("circle", { class: "grad-head", cx: px, cy: py, r: 4.5 }));
    view.hover.replaceChildren(...parts);
    read.replaceChildren(tex(`\\nabla f(${num(x)},\\,${num(y)})=(${num(gx)},\\,${num(gy)})`));
  }

  const pick = (e) => {
    if (!view) return;
    const b = svg.getBoundingClientRect();
    point = [(e.clientX - b.left - view.cx) / view.u, (view.cy - (e.clientY - b.top)) / view.u];
    frame ||= requestAnimationFrame(probe);
  };
  svg.addEventListener("pointermove", pick);
  svg.addEventListener("pointerdown", pick);
  new ResizeObserver(draw).observe(svg);
  return node;
}
