"use strict";

/* The surface z = f(x,y): the only part that uses Plotly (gl3d bundle, loaded the first time a surface is asked for).
   Vis.create3d() -> { node, draw(scene), point(p, z), path(traces), resize(), theme(), destroy() }.
   The point of the map is drawn over the plot as an SVG ring, projected with the camera of the scene: dragging it does not
   redraw Plotly. Browsers allow only a few WebGL contexts: a new surface releases the previous one. */

(() => {
  const PLOTLY = {
    src: "https://cdnjs.cloudflare.com/ajax/libs/plotly.js/3.1.1/plotly-gl3d.min.js",
    integrity: "sha512-r/ncQ754hj3pN+lBAe+gU/fQsIZ7Ku8gBxTQS9PXzIzg4ieyb5WOWye+06HI6fZBfeeChchtpTF+/TeXAzRO/g==",
  };
  let loading = null, live = null;

  function load() {
    // Pinned, with the hash of the file: a changed file on the CDN is refused, not run.
    if (window.Plotly) return Promise.resolve();
    loading ??= new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = PLOTLY.src; s.integrity = PLOTLY.integrity; s.crossOrigin = "anonymous"; s.referrerPolicy = "no-referrer";
      s.onload = resolve;
      s.onerror = () => { loading = null; s.remove(); reject(new Error("No s'ha pogut carregar la superfície. Comprova la connexió.")); };
      document.head.append(s);
    });
    return loading;
  }

  function create3d() {
    const node = document.createElement("div");
    node.className = "vz-3d";
    const plot = document.createElement("div"), svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    plot.className = "vz-3d-plot";
    svg.setAttribute("class", "vz-3d-ring");
    svg.setAttribute("aria-hidden", "true");
    const ring = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    ring.setAttribute("r", "0"); ring.setAttribute("fill", "none"); ring.setAttribute("stroke-width", "2.5");
    svg.append(ring);
    node.append(plot, svg);
    let scene = null, at = null, ready = false, alive = true, hover = null, sized = 0;
    // The plot follows its own box: the box can shrink while the page keeps its size (a panel opens under it).
    const ro = new ResizeObserver(() => { cancelAnimationFrame(sized); sized = requestAnimationFrame(() => api.resize()); });
    ro.observe(node);

    function project(p) {
      // Scene coordinates with the camera that Plotly is using right now.
      const sc = plot._fullLayout?.scene?._scene, cp = sc?.glplot?.cameraParams;
      if (!cp || !sc.dataScale) return null;
      const mul = (m, q) => [0, 1, 2, 3].map((i) => m[i] * q[0] + m[4 + i] * q[1] + m[8 + i] * q[2] + m[12 + i] * q[3]);
      const q = mul(cp.projection, mul(cp.view, mul(cp.model, [...p.map((v, i) => v * sc.dataScale[i]), 1])));
      if (!(q[3] > 0)) return null;
      const r = plot.getBoundingClientRect(), d = sc.fullSceneLayout?.domain || { x: [0, 1], y: [0, 1] };
      return [r.width * (d.x[0] + (d.x[1] - d.x[0]) * 0.5 * (1 + q[0] / q[3])), r.height * (1 - (d.y[0] + (d.y[1] - d.y[0]) * 0.5 * (1 + q[1] / q[3])))];
    }

    function place() {
      const t = Vis.theme();
      const q = ready && at && at.every(Number.isFinite) ? project(at) : null;
      ring.setAttribute("r", q ? "7" : "0");
      if (!q) return;
      ring.setAttribute("cx", String(q[0])); ring.setAttribute("cy", String(q[1])); ring.setAttribute("stroke", t.red);
    }

    function paint() {
      if (!alive || !scene || !ready) return Promise.resolve();
      const t = Vis.theme(), axis = (title, range) => ({ title: { text: title, font: { color: t.ink } }, range, showbackground: false, showspikes: false, gridcolor: t.ink2, gridwidth: 0.4, zeroline: false,
        tickfont: { size: 11, color: t.ink2 }, nticks: 5, color: t.ink2 });
      const { xs, ys, z, lo, hi, step, levels, plane, region } = scene;

      const ramp = [0, 0.25, 0.5, 0.75, 1].map((u) => [u, t.line(u)]);
      const traces = [{ type: "surface", x: xs, y: ys, z, colorscale: ramp, cmin: lo, cmax: hi, showscale: false, opacity: region ? 0.35 : 0.92, hoverinfo: "none",
        contours: { x: { highlight: false }, y: { highlight: false }, z: { show: !!levels.length, start: levels[0], end: levels[levels.length - 1], size: step, color: t.ink, width: 1, highlight: false, usecolormap: false } },
        lighting: { ambient: 0.8, diffuse: 0.4, specular: 0.05, roughness: 1 } }];
      if (region) traces.push({ type: "surface", x: xs, y: ys, z: region, colorscale: ramp, cmin: lo, cmax: hi, showscale: false, opacity: 0.95, hoverinfo: "none", lighting: { ambient: 0.8, diffuse: 0.4, specular: 0.05, roughness: 1 } });
      for (const p of plane || []) traces.push({ type: "surface", x: p.xs, y: p.ys, z: p.z, colorscale: [[0, p.color === "point" ? t.red : t.ink], [1, p.color === "point" ? t.red : t.ink]], showscale: false, opacity: p.opacity ?? 0.3, hoverinfo: "none", lighting: { ambient: 1, diffuse: 0 } });
      for (const c of scene.paths || []) traces.push({ type: "scatter3d", mode: "lines", x: c.x, y: c.y, z: c.z, line: { color: c.color === "point" ? t.red : t.ink, width: 6, dash: c.dash ? "dash" : "solid" }, hoverinfo: "none" });
      const layout = { margin: { l: 0, r: 0, t: 0, b: 0 }, paper_bgcolor: "rgba(0,0,0,0)", showlegend: false, uirevision: scene.key, font: { family: t.font, color: t.ink2 },
        scene: { xaxis: axis(scene.axes?.[0] ?? "x", scene.X), yaxis: axis(scene.axes?.[1] ?? "y", scene.Y), zaxis: axis("", [lo, hi]), dragmode: "turntable", aspectmode: "manual",
          aspectratio: { x: 1, y: Math.min(1.6, Math.max(0.5, (scene.Y[1] - scene.Y[0]) / (scene.X[1] - scene.X[0]))), z: 0.7 },
          camera: { eye: { x: 1.25, y: -1.45, z: 0.85 }, center: { x: 0, y: 0, z: -0.12 } }, uirevision: scene.key } };
      return window.Plotly.react(plot, traces, layout, { displayModeBar: false, responsive: false, doubleClick: "reset" }).then(() => {
        if (!alive) return;
        if (!hover) {
          hover = true;
          plot.on("plotly_relayout", place);
          plot.on("plotly_relayouting", place);
        }
        place();
      });
    }

    const api = {
      node,
      async draw(next) {
        scene = next;
        if (!ready) {
          await load();
          if (!alive) return;
          if (live && live !== api) live.release();
          live = api;
          ready = true;
        }
        await paint();
      },
      point(p, z) { at = [p[0], p[1], z]; place(); },
      resize() { if (ready && alive) window.Plotly.Plots.resize(plot).then(place); },
      release() { if (ready) { window.Plotly.purge(plot); ready = false; hover = null; } ring.setAttribute("r", "0"); },
      theme() { paint(); },
      ready: () => ready,
      snapshot: () => (ready ? window.Plotly.toImage(plot, { format: "png", width: 1000, height: 800 }) : Promise.resolve(null)),
      destroy() { alive = false; ro.disconnect(); cancelAnimationFrame(sized); if (live === api) live = null; api.release(); node.remove(); },
    };
    return api;
  }

  Vis.create3d = create3d;
})();
