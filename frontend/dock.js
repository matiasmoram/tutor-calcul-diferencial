"use strict";

/* The dock: a panel of tabs beside the sheet of a workspace (plot, theory, professor's panel). On a wide screen it is a
   column whose width the person drags and the browser remembers; under DRAWER_MAX it is a drawer at the bottom.

   const dock = createDock({ host, tabs: [{ id, label, mount(panel) -> cleanup | undefined }], storageKey, openTab });
   dock.open("teoria");  dock.close();  dock.isOpen();  dock.setTabs(tabs);  dock.destroy();

   `host` is the workspace (a grid with the sheet in it): it gets the class `dock-open` while the dock is open
   and a `dockchange` event ({ open, tab, drawer }) at every change. A tab is mounted the first time it is shown and
   stays mounted, hidden, until it is removed or the dock is destroyed; then its cleanup runs. */

const DOCK_DRAWER = "(max-width: 900px)";  // the same breakpoint as the drawer's rules in style.css
const DOCK_MIN = 400;
const DOCK_SHEET_MIN = 420;  // the sheet never gets narrower than this
const DOCK_STEP = 24;
let dockCount = 0;

function createDock({ host, tabs = [], storageKey = "", openTab = null }) {
  const uid = `dock${++dockCount}`;
  const drawer = matchMedia(DOCK_DRAWER);
  const mounted = new Map();  // tab -> { panel, cleanup, scroll }
  let current = null;
  let opener = null;

  const grip = el("div", { class: "dock-grip", role: "separator", tabindex: "0", "aria-orientation": "vertical",
    "aria-label": "Amplada del panell" });
  const list = el("div", { class: "tabs", role: "tablist" });
  const closeBtn = el("button", { type: "button", class: "icon-btn", "aria-label": "Tanca el panell", text: "×" });
  const body = el("div", { class: "dock-body" });
  const node = el("aside", { class: "dock hidden", id: uid }, grip,
    el("div", { class: "dock-head" }, list, closeBtn), body);
  host.append(node);

  /* ---------- width ---------- */

  // Columns marked data-beside (the list of the topic) also take room from the sheet.
  const beside = () => [...host.querySelectorAll(":scope > [data-beside]")].reduce((w, c) => w + c.offsetWidth, 0);
  const widthMax = () => Math.max(DOCK_MIN, host.clientWidth - beside() - DOCK_SHEET_MIN);

  function setWidth(px) {
    const w = Math.round(Math.min(widthMax(), Math.max(DOCK_MIN, px)));
    host.style.setProperty("--dock-w", `${w}px`);
    grip.setAttribute("aria-valuemin", String(DOCK_MIN));
    grip.setAttribute("aria-valuemax", String(widthMax()));
    grip.setAttribute("aria-valuenow", String(w));
    return w;
  }

  // A share of the workspace, not pixels: the same choice fits another window.
  let share = 0.46;
  try { share = Number(localStorage.getItem(storageKey)) || share; } catch { /* storage unavailable */ }

  function restoreWidth() { setWidth(host.clientWidth * share); }

  function rememberWidth() {
    if (!host.clientWidth) return;
    share = node.offsetWidth / host.clientWidth;
    if (!storageKey) return;
    try { localStorage.setItem(storageKey, share.toFixed(3)); } catch { /* storage unavailable */ }
  }

  // Plotly (and anything that measures its box) redraws on the window's resize event.
  let resizeFrame = 0;
  function resized() {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
  }

  grip.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    grip.setPointerCapture(e.pointerId);
    host.classList.add("dock-dragging");
    const right = host.getBoundingClientRect().right;
    const move = (ev) => { setWidth(right - ev.clientX); resized(); };
    const end = () => {
      grip.removeEventListener("pointermove", move);
      host.classList.remove("dock-dragging");
      rememberWidth();
    };
    grip.addEventListener("pointermove", move);
    grip.addEventListener("lostpointercapture", end, { once: true });
  });
  grip.addEventListener("keydown", (e) => {
    const w = node.offsetWidth, step = e.shiftKey ? DOCK_STEP * 4 : DOCK_STEP;
    const target = { ArrowLeft: w + step, ArrowRight: w - step, Home: widthMax(), End: DOCK_MIN }[e.key];
    if (target == null) return;
    e.preventDefault();
    setWidth(target);
    rememberWidth();
    resized();
  });
  // The window got narrower: the share stays, the limits change. Our own resize events change nothing here.
  let hostWidth = 0;
  const onResize = () => {
    if (!isOpen() || drawer.matches || host.clientWidth === hostWidth) return;
    hostWidth = host.clientWidth;
    restoreWidth();
  };
  window.addEventListener("resize", onResize);

  /* ---------- tabs ---------- */

  const tabId = (t) => `${uid}-tab-${t.id}`;
  const panelId = (t) => `${uid}-panel-${t.id}`;

  function unmount(t) {
    const m = mounted.get(t);
    if (!m) return;
    mounted.delete(t);
    if (typeof m.cleanup === "function") m.cleanup();
    m.panel.remove();
  }

  function setTabs(next) {
    for (const t of [...mounted.keys()]) if (!next.includes(t)) unmount(t);
    tabs = next;
    list.replaceChildren(...tabs.map((t) => {
      const b = el("button", { type: "button", role: "tab", id: tabId(t), "aria-controls": panelId(t), "data-tab": t.id, text: t.label });
      b.addEventListener("click", () => select(t));
      return b;
    }));
    if (current && !tabs.includes(current)) {
      current = null;
      if (isOpen()) tabs.length ? select(tabs[0]) : close();
    } else paintTabs();
  }

  function paintTabs() {
    for (const b of list.children) {
      const on = b.dataset.tab === current?.id;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    }
    for (const [t, m] of mounted) m.panel.hidden = t !== current;
  }

  // The tabs share one scroller: each keeps its own place in it.
  function keepScroll() {
    if (isOpen() && mounted.has(current)) mounted.get(current).scroll = body.scrollTop;
  }

  function select(t) {
    keepScroll();
    show(t);
  }

  function show(t) {
    current = t;
    if (!mounted.has(t)) {
      const panel = el("div", { class: "dock-panel", role: "tabpanel", id: panelId(t), "aria-labelledby": tabId(t), tabindex: "-1" });
      body.append(panel);  // attached first: what a tab draws can measure its box
      const m = { panel, cleanup: undefined, scroll: 0 };
      mounted.set(t, m);
      m.cleanup = t.mount(panel);
    }
    paintTabs();
    node.setAttribute("aria-label", t.label);
    body.scrollTop = mounted.get(t).scroll;
    resized();
    changed();
  }

  list.addEventListener("keydown", (e) => {
    const i = tabs.indexOf(current);
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to == null) return;
    e.preventDefault();
    const t = tabs[(to + tabs.length) % tabs.length];
    select(t);
    list.querySelector(`[data-tab="${t.id}"]`).focus();
  });

  /* ---------- open and close ---------- */

  function isOpen() { return host.classList.contains("dock-open"); }

  function changed() {
    host.dispatchEvent(new CustomEvent("dockchange", { detail: { open: isOpen(), tab: isOpen() ? current?.id : null, drawer: drawer.matches } }));
  }

  function open(id, { focus = true, top = false } = {}) {  // top: from its start, not where it was left
    const t = tabs.find((x) => x.id === id) || tabs[0];
    if (!t) return;
    // Where the focus goes back to. A button inside the dock is not an opener.
    const active = document.activeElement;
    if (active && active !== document.body && !node.contains(active)) opener = active;
    keepScroll();  // closed, the scroller has no place to read: close() kept it
    host.classList.add("dock-open");
    node.classList.remove("hidden");
    if (!drawer.matches) { hostWidth = host.clientWidth; restoreWidth(); }
    show(t);
    if (top) body.scrollTop = 0;
    if (focus) list.querySelector(`[data-tab="${t.id}"]`).focus({ preventScroll: true });
  }

  function close({ focus = true } = {}) {
    if (!isOpen()) return;
    const back = focus && (node.contains(document.activeElement) || document.activeElement === document.body);
    keepScroll();
    host.classList.remove("dock-open");
    node.classList.add("hidden");
    changed();
    resized();
    if (back && opener?.isConnected) opener.focus({ preventScroll: true });
    opener = null;
  }

  closeBtn.addEventListener("click", () => close());
  node.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !drawer.matches || e.defaultPrevented) return;
    e.preventDefault();
    close();
  });
  const onMode = () => { if (isOpen()) { if (!drawer.matches) restoreWidth(); resized(); changed(); } };
  drawer.addEventListener("change", onMode);

  function destroy() {
    window.removeEventListener("resize", onResize);
    drawer.removeEventListener("change", onMode);
    cancelAnimationFrame(resizeFrame);
    for (const t of [...mounted.keys()]) unmount(t);
    host.classList.remove("dock-open", "dock-dragging");
    host.style.removeProperty("--dock-w");
    node.remove();
  }

  setTabs(tabs);
  if (openTab) open(openTab, { focus: false });
  return { open, close, isOpen, setTabs, destroy };
}
