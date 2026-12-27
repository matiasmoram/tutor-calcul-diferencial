"use strict";

/* Reads the statement of an exercise (LaTeX) so that the plot can open with its functions: f(x,y)=…, limits at a point,
   maps F=(F₁,F₂), functions by cases, regions {(x,y) | …}, curves, parameters, points and directions.
   Anything it cannot read is skipped, never guessed: better no plot than the plot of another function.
   Pure functions, no DOM. Adds Vis.latex = { toExpr, read }. Loads after visual-core.js. */

(() => {
  const MACROS = {
    sin: "sin", cos: "cos", tan: "tan", tg: "tan", exp: "exp", log: "log", ln: "log", arcsin: "arcsin", arccos: "arccos",
    arctan: "arctan", arctg: "arctan", sinh: "sinh", cosh: "cosh", tanh: "tanh", sec: "sec", csc: "csc", cot: "cot",
    pi: "pi", cdot: "*", times: "*", max: "max", min: "min", alpha: "α", beta: "β", gamma: "γ", delta: "δ", theta: "θ",
    varphi: "φ", phi: "φ", lambda: "λ", rho: "ρ", omega: "ω", mu: "μ",
    lvert: "|", rvert: "|", e: "e",
  };
  const SPACE = /^(?:left|right|displaystyle|textstyle|big|Big|bigg|Bigg|bigl|bigr|quad|qquad|limits|,|;|:|!|middle)$/;

  function group(s, i) {
    // s[i] === "{": [content, index after the closing brace].
    let depth = 0;
    for (let k = i; k < s.length; k++) {
      if (s[k] === "{" && s[k - 1] !== "\\") depth++;
      else if (s[k] === "}" && s[k - 1] !== "\\" && --depth === 0) return [s.slice(i + 1, k), k + 1];
    }
    throw new Error("claus desaparellades");
  }

  function argument(s, i) {
    while (s[i] === " ") i++;
    if (s[i] === "{") return group(s, i);
    if (s[i] === "\\") { const m = /^\\[a-zA-Z]+/.exec(s.slice(i)); if (m) return [m[0], i + m[0].length]; }
    if (s[i] == null) throw new Error("falta un argument");
    return [s[i], i + 1];
  }

  function structure(s) {
    // LaTeX -> the text a student would type (Vis.parse() reads implicit products, |x| and functions without parentheses).
    let out = "";
    for (let i = 0; i < s.length;) {
      const c = s[i];
      if (c === "\\") {
        const m = /^\\([a-zA-Z]+)/.exec(s.slice(i));
        if (!m) { if (!/^\\[,;:! ]/.test(s.slice(i))) throw new Error("no és una fórmula"); i += 2; out += " "; continue; }
        const name = m[1];
        i += m[0].length;
        if (name === "frac" || name === "dfrac" || name === "tfrac") {
          const [a, j] = argument(s, i), [b, k] = argument(s, j);
          out += `((${structure(a)})/(${structure(b)}))`; i = k;
        } else if (name === "sqrt") {
          let n = null;
          if (s[i] === "[") { const e = s.indexOf("]", i); n = s.slice(i + 1, e); i = e + 1; }
          const [a, j] = argument(s, i);
          out += n ? ` nthRoot(${structure(a)},${structure(n)})` : ` sqrt(${structure(a)})`; i = j;
        } else if (["mathrm", "operatorname", "mathit", "mathbf"].includes(name)) {
          const [a, j] = argument(s, i), w = a.trim();
          if (!Object.hasOwn(MACROS, w)) throw new Error(`no sé llegir \\${name}{${w}}`);
          out += ` ${MACROS[w]} `; i = j;
        } else if (name in MACROS) out += ` ${MACROS[name]} `;
        else if (SPACE.test(name)) out += " ";
        else throw new Error(`no sé llegir \\${name}`);
      } else if (c === "^") {
        const [a, j] = argument(s, i + 1);
        out += `^(${structure(a)})`; i = j;
      } else if (c === "_" || c === "&" || c === "'" || c === "∈") throw new Error("no és una fórmula");
      else if (c === "{") { const [a, j] = group(s, i); out += `(${structure(a)})`; i = j; }
      else { out += c; i++; }
    }
    return out;
  }

  const FORBIDDEN = /\\(?:int|sum|prod|lim|infty|in|mid|begin|to|mapsto|neq|ne|le|ge|leq|geq|leqslant|geqslant|partial|nabla|mathbb|mathcal|circ|det|text)(?![a-zA-Z])/;

  // Letters a statement may use as parameters. f, g, h… are functions: a formula with one of them is abstract.
  const PARAMS = new Set([..."abckmnpqλαβ"]);

  function toExpr(src, vars = ["x", "y"]) {
    // A formula in LaTeX -> the same formula in app syntax. Throws when it is not a formula in `vars`.
    let s = src.replace(/\\(?:displaystyle|textstyle)(?![a-zA-Z])/g, "").replace(/\\[,;:!]/g, " ").replace(/[.,;]\s*$/, "").trim();
    s = s.replace(/^\\left\((.*)\\right\)$/s, (m, a) => (balanced(a) ? `(${a})` : m));
    if (!s || FORBIDDEN.test(s)) throw new Error("no és una fórmula");
    const typed = structure(s);
    if (/[=<>]/.test(typed)) throw new Error("no és una fórmula");
    const { ast, params } = Vis.parse(typed, { vars });
    for (const p of params) if (!PARAMS.has(p)) throw new Error(`no sé què és «${p}»`);
    return { expr: Vis.toExpr(ast), params, ast };
  }

  function balanced(s) {
    let d = 0;
    for (const c of s) { if (c === "(") d++; else if (c === ")" && --d < 0) return false; }
    return d === 0;
  }

  function number(src) {
    // A constant in LaTeX, e.g. 1, -\frac12, \pi/2. NaN if it is not one.
    try { const { ast, params } = toExpr(src, []); const v = params.length ? null : Vis.constant(ast); return v == null ? NaN : v; } catch { return NaN; }
  }

  function splitTop(s, sep) {
    // Split at the characters of `sep` that are outside (), {}, [], and outside \begin…\end.
    const parts = [];
    let depth = 0, env = 0, last = 0;
    for (let i = 0; i < s.length; i++) {
      if (s.startsWith("\\begin", i)) { env++; i += 5; continue; }
      if (s.startsWith("\\end", i)) { env--; i += 3; continue; }
      const c = s[i];
      if (s[i - 1] === "\\" && /[,;:!]/.test(c)) continue;  // a space of LaTeX, not a separator
      if (s[i - 1] !== "\\" && "({[".includes(c)) depth++;
      else if (s[i - 1] !== "\\" && ")}]".includes(c)) depth--;
      else if (depth === 0 && env === 0 && sep.includes(c)) { parts.push(s.slice(last, i)); last = i + 1; }
    }
    parts.push(s.slice(last));
    return parts;
  }

  function segments(text) {
    const out = [], re = /\$\$([\s\S]+?)\$\$|\$([^$]+)\$/g;
    let m;
    while ((m = re.exec(text))) out.push({ tex: (m[1] ?? m[2]).trim(), before: text.slice(Math.max(0, m.index - 120), m.index), end: re.lastIndex });
    return out;
  }

  /* ---------- relations: x^2+y^2\le 1, 0<y<x ---------- */

  const REL = /\\leqslant(?![a-zA-Z])|\\geqslant(?![a-zA-Z])|\\leq(?![a-zA-Z])|\\geq(?![a-zA-Z])|\\le(?![a-zA-Z])|\\ge(?![a-zA-Z])|<|>|=/;
  const OP = { "\\leqslant": "<=", "\\geqslant": ">=", "\\leq": "<=", "\\geq": ">=", "\\le": "<=", "\\ge": ">=", "<": "<", ">": ">", "=": "=" };

  function relations(src, vars) {
    // "0 < y \le x" -> ["0 < y", "y <= x"]. [] when some part is not a formula in vars.
    const parts = [], ops = [];
    let rest = src;
    for (;;) {
      const m = REL.exec(rest);
      if (!m) { parts.push(rest); break; }
      parts.push(rest.slice(0, m.index));
      ops.push(OP[m[0]]);
      rest = rest.slice(m.index + m[0].length);
    }
    if (!ops.length || ops.length > 2) return [];
    try {
      const e = parts.map((p) => toExpr(p, vars)), out = [];
      for (let i = 0; i < ops.length; i++) {
        const a = e[i], b = e[i + 1];
        const touches = usesVars(a.ast) || usesVars(b.ast);
        if (touches) out.push(`${a.expr} ${ops[i]} ${b.expr}`);
      }
      return out.length === ops.length || ops.length === 1 ? out : [];
    } catch { return []; }
  }

  function usesVars(ast) {
    if (ast.k === "var") return true;
    return ["a", "b"].some((k) => ast[k]?.k && usesVars(ast[k])) || (ast.args || []).some(usesVars);
  }

  /* ---------- definitions ---------- */

  // Pairs of real variables the collection uses; d(m,n) is a distance on the integers, not a function to plot.
  const PAIRS = new Set(["x,y", "s,t", "u,v", "r,φ", "r,θ", "x,t", "z,u"]);
  const VAR = "(?:[a-zA-Z]|\\\\varphi|\\\\phi|\\\\theta|\\\\rho|\\\\lambda)";
  const DEF = new RegExp(`([A-Za-z]|\\\\varphi|\\\\phi)(?:_\\{?([12])\\}?)?\\s*\\(\\s*(${VAR})\\s*,\\s*(${VAR})\\s*(,\\s*${VAR}\\s*)?\\)\\s*=(?!=)`, "g");
  const letter = (v) => MACROS[v.slice(1)] || v;

  function definitions(tex) {
    // Every "f(x,y) = …" of a formula, in order, with its right side (up to the next one).
    const found = [];
    let m;
    DEF.lastIndex = 0;
    while ((m = DEF.exec(tex))) {
      if (inEnv(tex, m.index)) continue;
      found.push({ name: m[1], index: m[2] ? Number(m[2]) : 0, vars: [letter(m[3]), letter(m[4])], third: !!m[5], at: m.index, start: DEF.lastIndex });
    }
    return found.map((d, i) => {
      let rhs = tex.slice(d.start, found[i + 1]?.at ?? tex.length);
      rhs = rhs.replace(/(?:[.,;]?\s*\\q?quad\s*)+$/, "").replace(/[,;]\s*$/, "").trim();
      return { ...d, rhs };
    });
  }

  function inEnv(tex, i) {
    return (tex.slice(0, i).match(/\\begin/g) || []).length > (tex.slice(0, i).match(/\\end/g) || []).length;
  }

  function point(src) {
    // "(1, 0)" or "1,0" -> [1, 0] or null
    const p = splitTop(src.trim().replace(/^\\left/, "").replace(/^\(|\)$/g, "").replace(/\\right$/, ""), ",").map(number);
    return p.length === 2 && p.every(Number.isFinite) ? p : null;
  }

  // Coordinates of a point the statement names in prose: "(0,0)", with "=" or "\to" before, or a plain tuple.
  const TUPLE = "\\(\\s*(-?[^(),]+?)\\s*,\\s*(-?[^(),]+?)\\s*\\)";

  function cases(rhs, vars, sets) {
    /* \begin{cases} A & \text{si …} \\ B & … \end{cases}. Returns { main, a, fa, pieces } or null.
       Conditions: (x,y) ≠ p / = p, "altrament", an equation (a curve), inequalities, (x,y) ∈ A (a set of the statement). */
    const m = /\\begin\{cases\}([\s\S]*?)\\end\{cases\}/.exec(rhs);
    if (!m) return null;
    const rows = m[1].split(/\\\\/).map((r) => r.split("&")).filter((r) => r[0].trim()).map(([expr, cond = ""]) => ({ expr: expr.trim(), cond: cond.replace(/[.,;]\s*$/, "").trim() }));
    if (rows.length < 2) return null;
    const tuple = new RegExp(`\\(\\s*${escaped(vars[0])}\\s*,\\s*${escaped(vars[1])}\\s*\\)\\s*(=|\\\\neq|\\\\ne)\\s*${TUPLE}`);
    const out = { main: null, a: null, fa: null, pieces: [], points: [] };
    let special = null;
    for (const r of rows) {
      const t = r.cond.replace(/\\text\{([^}]*)\}/g, (_, w) => (/^\s*(si|en|per|i|quan)\s*$/.test(w) ? " " : ` ${w} `)).trim();
      const value = (() => { try { return toExpr(r.expr, vars).expr; } catch { return null; } })();
      if (value == null) return null;
      const tup = tuple.exec(r.cond);
      if (tup) {
        const p = point(`${tup[2]},${tup[3]}`);
        if (!p) return null;
        if (tup[1] === "=") { out.a = p; out.fa = number(r.expr); out.special = true; } else { out.main = value; out.a ??= p; }
        continue;
      }
      const inSet = /\\in\s*([A-Z])(?![a-zA-Z])/.exec(r.cond);
      if (inSet && sets[inSet[1]]) { out.pieces.push({ f: value, when: sets[inSet[1]] }); continue; }
      if (/altrament|en cas contrari|si no/.test(r.cond) || !r.cond) { special = value; continue; }
      const neq = /^(?:\\text\{\s*(?:si|en|per)\s*\})?\s*(.+?)\s*(?:\\neq|\\ne)\s*(.+)$/.exec(r.cond.replace(/\\text\{\s*(?:si|en|per)\s*\}/g, ""));
      if (neq) { out.main = value; continue; }
      const cond = r.cond.replace(/\\text\{[^}]*\}/g, " ").replace(/\\begin\{[^}]*\}|\\end\{[^}]*\}/g, "").trim();
      const rel = relations(cond, vars);
      if (!rel.length) return null;
      out.pieces.push({ f: value, when: rel });
    }
    // "altrament" is the value at the point or curve when the other row says where, and the main formula otherwise.
    if (special != null) {
      if (out.main == null) out.main = special;
      else if (out.a && out.fa == null) out.fa = number(rows.find((r) => /altrament|en cas contrari|si no/.test(r.cond)).expr);
    }
    if (out.main == null && out.pieces.length) {
      // Every row has its own condition: the last one is the rest, unless it covers a curve only.
      const thin = out.pieces.filter((p) => p.when.every((w) => / = /.test(w)));
      const wide = out.pieces.filter((p) => !thin.includes(p));
      if (wide.length === 1 && !special) { out.main = wide[0].f; out.pieces = thin; } else return null;
    }
    if (out.main == null) return null;
    if (out.fa != null && !Number.isFinite(out.fa)) out.fa = null;
    return out;
  }

  const escaped = (v) => v.replace(/[-/\\^$*+?.()|[\]{}]/g, "\\$&");

  function tupleComponents(rhs) {
    // "(x^2y, xy^2)" -> the two LaTeX components, or null.
    const s = rhs.trim().replace(/[.,;]\s*$/, "").replace(/^\\left\s*/, "").replace(/\\right\s*\)$/, ")").replace(/^\\bigl/, "").trim();
    const m = /^\(([\s\S]*)\)$/.exec(s);
    if (!m || !balancedParens(m[1])) return null;
    const parts = splitTop(m[1], ",").map((p) => p.replace(/^(?:\\[,;:! ]|\s)+/, ""));
    return parts.length === 2 ? parts : parts.length > 2 ? "massa" : null;
  }

  function balancedParens(s) { return balanced(s.replace(/\\left|\\right/g, "")); }

  function definition(d, sets) {
    // One definition -> { name, vars, f, a, fa, map, pieces, params } or null.
    const [u, v] = d.vars;
    if (!PAIRS.has(`${u},${v}`)) return null;
    const vars = [u, v];
    let rhs = d.rhs;
    // "…, \text{si }(x,y)\neq(1,0) \text{ i } f(1,0)=0": the formula, then where it is defined apart.
    let a = null, fa = null;
    const tail = /,?\s*(?:\\q?quad\s*)?\\text\{\s*si[\s\S]*$/.exec(rhs);
    if (tail && !/\\begin\{cases\}/.test(rhs)) {
      const pv = /([A-Za-z])\s*\(([^)]*)\)\s*=\s*(-?[\d.]+)/.exec(tail[0]);
      if (pv) { a = point(pv[2]); fa = Number(pv[3]); }
      rhs = rhs.slice(0, tail.index).trim();
    }
    if (/\\begin\{cases\}/.test(rhs)) {
      const cs = cases(rhs, vars, sets);
      if (!cs) return null;
      const { expr, params } = (() => { try { return toExpr2(cs.main, vars); } catch { return {}; } })();
      if (!expr) return null;
      return { name: d.name, vars, f: expr, a: cs.a ?? a, fa: cs.fa ?? fa, pieces: cs.pieces, params };
    }
    const comps = tupleComponents(rhs);
    if (comps === "massa") return null;
    if (comps) {
      try {
        const e = comps.map((c) => toExpr(c, vars));
        return { name: d.name, vars, map: e.map((q) => q.expr), params: [...new Set(e.flatMap((q) => q.params))] };
      } catch { return null; }
    }
    try {
      const { expr, params, ast } = toExpr(rhs, vars);
      if (!usesVars(ast)) return null;  // "F(x,y) = 0" is an equation of an abstract F
      return { name: d.name, vars, f: expr, a, fa, pieces: [], params };
    } catch { return null; }
  }

  function toExpr2(expr, vars) {
    // `expr` already in app syntax: only checks and reads its parameters.
    const { ast, params } = Vis.parse(expr, { vars });
    return { expr: Vis.toExpr(ast), params };
  }

  /* ---------- sets ---------- */

  function sets(all) {
    // Named sets of the statement: { A: ["0 < y", "y < x^2"] }, and the anonymous ones.
    const out = { named: {}, list: [] };
    for (const seg of all) {
      const re = /(?:([A-Z])\s*=\s*)?\\left?\s*\\?\{|(?:([A-Z])\s*=\s*)?\\\{/g;
      let m;
      while ((m = re.exec(seg.tex))) {
        const name = m[1] || m[2] || null, from = re.lastIndex, rest = seg.tex.slice(from);
        const head = /^\s*\(\s*([a-zA-Z]|\\varphi|\\theta)\s*,\s*([a-zA-Z]|\\varphi|\\theta)\s*\)(?:(?!\\mid|\\middle|\||:)(?:\\in|\\mathbb\{R\}|\^|\{|\}|[2\s]|\\ ))*(?:\\mid|\\middle\s*\||\||:)(?:\s|\\ )*/.exec(rest);
        if (!head) continue;
        const vars = [letter(head[1]), letter(head[2])];
        const body = rest.slice(head[0].length).split(/\\right\s*\\?\}|\\\}/)[0];
        const list = [], except = [];
        let ok = true;
        for (const c of splitTop(body.replace(/\\text\{\s*i\s*\}/g, ",").replace(/\\,|\\;|\\ /g, " "), ",")) {
          const t = c.replace(/(?:\\land|\\wedge)/g, "").trim();
          if (!t) continue;
          const r = relations(t, vars);
          const ne = /^([\s\S]+?)\\neq?(?![a-zA-Z])([\s\S]+)$/.exec(t);
          const hole = ne ? relations(`${ne[1]}=${ne[2]}`, vars) : [];
          if (r.length) list.push(...r); else if (hole.length) except.push(...hole); else ok = false;
        }
        if (!list.length) continue;
        out.list.push({ name, vars, list, except, partial: !ok });
        if (name) out.named[name] = list;
      }
    }
    return out;
  }

  function rectangle(seg, vars) {
    // [a,b]×[c,d], (0,∞)×ℝ
    const m = /([\[(])([^\[\]()]*)([\])])\s*\\times\s*(?:([\[(])([^\[\]()]*)([\])])|(\\mathbb\{R\}))/.exec(seg);
    if (!m) return [];
    const bounds = (txt, open, close, v) => {
      const [lo, hi] = splitTop(txt, ",");
      const expr = (t) => { try { const e = toExpr(t ?? "", []); return e.params.length ? null : e.expr; } catch { return null; } };
      const l = expr(lo), h = expr(hi), out = [];
      if (l != null) out.push(`${l} ${open === "[" ? "<=" : "<"} ${v}`);
      else if (!/\\infty/.test(lo ?? "")) return null;
      if (h != null) out.push(`${v} ${close === "]" ? "<=" : "<"} ${h}`);
      else if (!/\\infty/.test(hi ?? "")) return null;
      return out;
    };
    const u = bounds(m[2], m[1], m[3], vars[0]);
    const w = m[7] ? [] : bounds(m[5], m[4], m[6], vars[1]);
    return u && w ? [...u, ...w] : [];
  }

  const numText = (v) => String(+v.toFixed(6));

  /* ---------- the whole statement ---------- */

  function read(preamble, statement) {
    /* { defs, sets, curves, points: { a, v }, path, levels, params, limit } of an exercise. defs in order of relevance:
       those of the statement before those of the preamble, and the one the statement talks about first. */
    const pre = segments(preamble || ""), own = segments(statement || "");
    const all = [...own, ...pre], text = `${statement || ""}\n${preamble || ""}`;
    const S = sets([...pre, ...own]);
    const out = { defs: [], sets: S, curves: [], a: null, v: null, limit: false, path: null, levels: [] };
    const seen = new Map();  // key -> entry of defs
    let first = true;
    const bySeg = (seg, weight) => {
      // "existeixen α, β amb f(x,y) = αx + βy" is what the statement claims of an abstract f, not its definition.
      if (/existei(?:x|xen|xi|xin)\s[^.]*\s(?:amb|tals? que)\s*$/.test(seg.before)) return;
      // d(x,y) = |x − y| is a distance between two points of a line, not a function of the plane.
      if (/dist[àa]ncia|espai m[eè]tric/i.test(seg.before) && /^\s*d\s*\(/.test(seg.tex)) return;
      for (const d of definitions(seg.tex)) {
        // The first function has three variables: the others (the inner ones of a composition) are not the question.
        if (first && d.third) out.third = true;
        first = false;
        const info = d.third ? null : definition(d, S.named);
        if (!info) continue;
        const key = `${info.name}${d.index || ""}`;
        if (!seen.has(key)) { seen.set(key, { ...info, index: d.index, weight }); out.defs.push(seen.get(key)); }
      }
    };
    own.forEach((s) => bySeg(s, 0));
    pre.forEach((s) => bySeg(s, 1));
    // (r,φ) ↦ (r cos φ, r sin φ)
    for (const s of all) {
      const m = new RegExp(`\\(\\s*(${VAR})\\s*,\\s*(${VAR})\\s*\\)\\s*&?\\s*\\\\mapsto\\s*\\(`).exec(s.tex);
      if (!m) continue;
      const vars = [letter(m[1]), letter(m[2])], open = s.tex.indexOf("(", m.index + m[0].length - 1);
      const rhs = s.tex.slice(open).replace(/\\end\{aligned\}[\s\S]*$/, "").replace(/\$?\s*$/, "").trim();
      const c = tupleComponents(closeParen(rhs));
      if (Array.isArray(c)) {
        try { const e = c.map((q) => toExpr(q, vars)); out.defs.push({ name: "G", index: 0, vars, map: e.map((q) => q.expr), params: [], weight: s.before ? 1 : 0, mapsto: true }); } catch { /* not readable */ }
      }
    }
    // "f(x,y) = … si (x,y) ≠ (0,0) i $f(0,0) = 0$": the value at a point, in its own formula.
    for (const s of all) {
      const m = new RegExp(`^([A-Za-z])\\s*${TUPLE}\\s*=([^=]+?)[.,;]?$`).exec(s.tex), d = m && out.defs.find((q) => q.name === m[1] && q.f && !q.index);
      const p = d && point(`${m[2]},${m[3]}`), v = d ? number(m[4]) : NaN;
      if (!p || !Number.isFinite(v) || d.a || d.pieces.length) continue;
      // Only where the formula has no value: anywhere else it is a condition, not a definition.
      if (!Number.isFinite(Vis.fn(d.f, { vars: d.vars }).f(...p))) { d.a = p; d.fa = v; }
    }
    // F_1 and F_2 on their own are the components of F.
    const f1 = out.defs.find((d) => d.index === 1 && d.f), f2 = out.defs.find((d) => d.index === 2 && d.f);
    if (f1 && f2 && f1.name === f2.name) {
      out.defs = out.defs.filter((d) => !d.index);
      out.defs.unshift({ name: f1.name, index: 0, vars: f1.vars, map: [f1.f, f2.f], params: [...new Set([...(f1.params || []), ...(f2.params || [])])], a: f1.a ?? f2.a, weight: Math.min(f1.weight, f2.weight),
        // The values given apart, at a point or on a curve, are part of each component.
        cases: [f1, f2].some((d) => d.pieces.length || d.fa != null) ? [f1, f2].map(allPieces) : null });
    } else out.defs = out.defs.filter((d) => !d.index);
    // The definition the statement talks about comes first.
    const talked = own.flatMap((s) => [...s.tex.matchAll(/(?<![A-Za-z\\])([fghuvFGH])(?![A-Za-z(_])/g)].map((m) => m[1])).filter((n) => out.defs.some((d) => d.name === n));
    const called = own.flatMap((s) => [...s.tex.matchAll(/(?<![A-Za-z\\])([fghF])\s*\(/g)].map((m) => m[1])).filter((n) => out.defs.some((d) => d.name === n));
    const named = talked[0] || called[0];
    out.defs.sort((a, b) => (a.weight === b.weight && named ? (b.name === named) - (a.name === named) : a.weight - b.weight));
    if (named && !out.defs.some((d) => d.weight === 0)) out.defs.sort((a, b) => (b.name === named) - (a.name === named));
    out.focus = named || null;

    // Limits and the points of the prose.
    for (const s of [...own, ...pre]) {
      const lim = new RegExp(`\\\\lim_\\{?\\s*\\((x|r),\\s*(y|\\\\varphi)\\)\\s*\\\\to\\s*${TUPLE}\\s*\\}?([\\s\\S]*)`).exec(s.tex);
      if (lim) {
        const p = point(`${lim[3]},${lim[4]}`);
        if (p) {
          out.limit = true;
          out.a ??= p;
          const rhs = lim[5].replace(/[.,;]\s*$/, "").trim();
          if (!out.defs.length) {
            try { const { expr, params, ast } = toExpr(rhs, ["x", "y"]); if (usesVars(ast)) out.defs.push({ name: "f", vars: ["x", "y"], f: expr, a: p, fa: null, pieces: [], params, weight: 0, fromLimit: true }); } catch { /* not a formula */ }
          }
        }
      }
      const arrow = new RegExp(`\\(x,\\s*y\\)\\s*\\\\to\\s*${TUPLE}`).exec(s.tex);
      if (arrow && !lim) { const p = point(`${arrow[1]},${arrow[2]}`); if (p) { out.a ??= p; out.limit = true; } }
      const der = /\\partial\s*[xy]\s*\}\s*\(\s*(-?[\d.\/]+)\s*,\s*(-?[\d.\/]+)\s*\)/.exec(s.tex);
      if (der) out.a ??= point(`${der[1]},${der[2]}`);
    }
    const named2 = all.map((s) => /^(?:\\mathbf\{)?([a-z])\}?\s*=\s*\(([^()]*)\)\s*[.,;]?$/.exec(s.tex)).filter(Boolean);
    for (const m of named2) {
      const p = point(m[2]);
      if (!p) continue;
      if (m[1] === "v") out.v ??= p;
      else if (["a", "p", "c", "q"].includes(m[1])) out.a ??= p;
    }
    if (!out.a) {
      for (const s of all) {
        const t = new RegExp(`^${TUPLE}$`).exec(s.tex);
        if (!t || !/(punt|al|en|a|de|el|punts)\s*$/i.test(s.before.trim().split(/\s+/).slice(-2).join(" "))) continue;
        const p = point(`${t[1]},${t[2]}`);
        if (p && p.every((v) => Math.abs(v) <= 20)) { out.a = p; break; }
      }
    }
    // The origin of f∘γ is t = 0, not a point of the plane.
    if (!out.a && /(?<!centrad[ao] )(?:a|en|entorn de) l['’]origen/i.test(text) && !/\\circ(?![a-zA-Z])/.test(statement || "")) out.a = [0, 0];
    // F(2,1) names a point of the domain of a map.
    if (out.defs[0]?.map) {
      const call = own.map((s) => new RegExp(`(?<![A-Za-z\\\\^}])${out.defs[0].name}\\s*${TUPLE}`).exec(s.tex)).find(Boolean);
      const p = call && point(`${call[1]},${call[2]}`);
      if (p) out.a = p;
      // Points of a question about the inverse are points of the image.
      else if (/invers|antiimat/i.test(text)) out.a = null;
    }

    // γ(t) = (t, t)
    for (const s of all) {
      const g = /\\gamma\s*\(t\)\s*=\s*\(([\s\S]*)\)\s*(?:[.,;].*)?$/.exec(s.tex);
      const c = g && tupleComponents(`(${g[1]})`);
      if (Array.isArray(c)) {
        try { const e = c.map((q) => toExpr(q, ["t"])); out.path = { x: e[0].expr, y: e[1].expr }; } catch { /* not a path */ }
      }
    }

    // Curves and constraints: bare relations in the variables of a definition, or of x, y when there is none.
    const vars = out.defs[0]?.vars || ["x", "y"];
    for (const s of own) {
      if (definitions(s.tex).length) continue;
      const bare = s.tex.replace(/\\[a-zA-Z]+/g, (m) => (MACROS[m.slice(1)] || SPACE.test(m.slice(1)) || /^\\(?:d?frac|sqrt)$/.test(m) ? " " : m));
      if (/[A-Za-z]\s*\(|\\mathbb|\\in(?![a-zA-Z])|\\\{|\\to|\\lim|\\partial|\\begin|&/.test(bare)) continue;
      if (!REL.test(s.tex)) continue;
      // "per a qualsevol recta de la forma y = mx": where an abstract f is looked at, not an object of the statement.
      if (!out.defs.length && /(?:per a|qualsevol|cada|tota)[^.;$]*de la forma\s*$/i.test(s.before)) continue;
      const r = relations(s.tex.replace(/[.,;:]\s*$/, ""), vars);
      // "en un entorn de x = √e" is a place, not a curve.
      if (/(?:entorn d[e']|extrem local en|en|a)\s*$/.test(s.before) && r.every((c) => { const [l, q] = c.split(" = "); return vars.includes(l) && q != null && !usesVars(Vis.parse(q, { vars }).ast); })) continue;
      out.curves.push(...r.map((src) => ({ src, vars })));
    }
    for (const s of all) {
      const r = rectangle(s.tex, vars);
      if (r.length) out.box ??= r;
    }
    if (/cercle|disc|bola|circumfer[eè]ncia/i.test(text) && /centrad[ao]? a l'origen/i.test(text)) {
      const rad = /de radi (\d+(?:[.,]\d+)?)/i.exec(text);
      if (rad) {
        const R = Number(rad[1].replace(",", "."));
        out.round = { src: `${vars[0]}^2 + ${vars[1]}^2 ${/disc|cercle|bola/i.test(text) && !/circumfer/i.test(text) ? "<=" : "="} ${numText(R * R)}` };
      }
    }
    // Levels the statement names: "les corbes de nivell 0, 2 i −2".
    if (/corbes de nivell/i.test(text)) {
      const nums = own.map((s) => number(s.tex)).filter(Number.isFinite);
      if (nums.length >= 2) out.levels = nums;
    }
    // Ranges of the parameters: a, b ∈ ℝ⁺.
    out.ranges = {};
    for (const s of all) {
      const m = /^([a-zλ](?:\s*,\s*[a-zλ])*)\s*\\in\s*\\mathbb\{([RN])\}\s*(\^\{?\+\}?)?/.exec(s.tex.replace(/\\lambda/g, "λ"));
      if (m) for (const p of m[1].split(/\s*,\s*/)) out.ranges[p] = m[2] === "N" ? "N" : m[3] ? "R+" : "R";
    }
    return out;
  }

  function allPieces(d) {
    // A definition as the pieces of Vis.piecewise(): the value at a point is one more piece.
    const at = d.a && d.fa != null ? [{ f: numText(d.fa), when: d.vars.map((v, i) => `${v} = ${numText(d.a[i])}`) }] : [];
    return [...at, ...d.pieces, { f: d.f }];
  }

  function closeParen(s) {
    // The text up to the parenthesis that closes the first one.
    let d = 0;
    for (let i = 0; i < s.length; i++) {
      if (s[i] === "(") d++;
      else if (s[i] === ")" && --d === 0) return s.slice(0, i + 1);
    }
    return s;
  }

  /* ---------- options of the plot ---------- */

  const RANGE = { "R+": { min: 0.2, max: 4, step: 0.05 }, N: { min: 0, max: 5, step: 1 }, R: { min: -3, max: 3, step: 0.05 } };

  function forExercise(ex) {
    /* Options of mountVisual() for the statement of an exercise, or null when there is nothing concrete to draw.
       ex = { preambul, enunciat, tema, … }. */
    const r = read(ex.preambul, ex.enunciat), text = `${ex.preambul || ""} ${ex.enunciat || ""}`;
    const tema = Number(ex.tema) || Number(/^t(\d)/.exec(ex.id || "")?.[1]) || 0;
    const main = r.defs.find((d) => d.f || d.map) || null;
    if (r.third) return null;
    const vars = main?.vars || r.sets.list[0]?.vars || ["x", "y"];
    const same = (v) => v[0] === vars[0] && v[1] === vars[1];
    const opts = { labels: vars, constraints: [], curves: [], source: null };
    const sets = r.sets.list.filter((s) => same(s.vars));
    const params = {}, use = (names) => { for (const n of names || []) params[n] ??= { ...RANGE[r.ranges[n] || "R"] }; };
    const region = () => {
      // The set the statement works on: the one it names in its own part, or the box, disc or bare inequalities.
      const own = sets.filter((s) => s.list.length && !s.partial);
      if (own.length) { const s = own[own.length - 1]; opts.constraints.push(...s.list); opts.curves.push(...s.except); }
      else if (r.box) opts.constraints.push(...r.box);
      else if (r.round) opts.constraints.push(r.round.src);
    };
    if (main?.map) {
      opts.map = main.map;
      if (main.cases) opts.mapPieces = main.cases;
      use(main.params);
      opts.mode = "canvi";
      opts.a = r.a;
      region();
      opts.curves.push(...r.curves.filter((c) => same(c.vars)).map((c) => c.src));
    } else if (main) {
      opts.f = main.f;
      use(main.params);
      if (main.pieces?.length) opts.pieces = [...main.pieces, { f: main.f }];
      // A question about continuity or differentiability "everywhere" is decided at the singular point.
      const a = main.a ?? r.a ?? (tema === 3 && /diferenciabilitat|continuïtat/i.test(text) ? [0, 0] : null);
      if (a) { opts.a = a; if (main.fa != null) opts.fa = main.fa; }
      opts.v = r.v;
      const relevant = r.curves.filter((c) => same(c.vars));
      const bare = relevant.filter((c) => !/ = /.test(c.src) || /[<>]/.test(c.src));
      const eqs = relevant.filter((c) => / = /.test(c.src));
      if (tema === 6 || /extrem|màxim|mínim/i.test(text)) { region(); opts.constraints.push(...relevant.map((c) => c.src)); }
      else if (eqs.length && !bare.length) opts.curves.push(...eqs.map((c) => c.src));
      if (!opts.constraints.length && tema === 6) region();
      if (r.path) opts.paths = [{ ...r.path, color: "A", label: "Camí 1" }];
      if (r.v) opts.direction = r.v;
      opts.levels = r.levels;
      opts.mode = modeOf(main, opts, text, tema, r, ex.enunciat || "");
      if (r.defs.filter((d) => d.f && d !== main).length) opts.others = r.defs.filter((d) => d.f && d !== main).map((d) => ({ name: d.name, f: d.f, a: d.a, fa: d.fa, pieces: d.pieces?.length ? [...d.pieces, { f: d.f }] : null }));
      opts.name = main.name;
    } else {
      // A set or curves on their own.
      const rel = r.curves.length ? r.curves.map((c) => c.src) : [];
      if (/cilindre|el·lipsoide|esfera|superf[ií]cie/i.test(text)) return null;
      region();
      if (!opts.constraints.length && !rel.length) return null;
      // "la distància entre les corbes …": two objects, not the set of the points that are on both.
      if (rel.every((c) => / = /.test(c)) && /dist[àa]ncia (?:entre|d[e'’]|m[íi]nima|m[àa]xima)/i.test(text)) opts.curves.push(...rel);
      else opts.constraints.push(...rel);
      opts.mode = "regio";
      use([...new Set([...opts.constraints, ...opts.curves].flatMap((c) => { try { return Vis.relation(c, { vars }).g.params; } catch { return []; } }))]);
      if (r.a) opts.a = r.a;
    }
    if (Object.keys(params).length) {
      opts.params = {};
      Object.entries(params).forEach(([n, spec], i) => { opts.params[n] = { ...spec, value: spec.step === 1 ? Math.min(spec.max, i + 1) : spec.min < 0 ? 0.5 : 1 + (i % 2) }; });
    }
    if (ex.etiqueta || ex.id) opts.source = { label: ex.etiqueta || ex.id };
    opts.constraints = [...new Set(opts.constraints)];
    return valid(opts) ? opts : null;
  }

  function modeOf(d, opts, text, tema, r, statement) {
    const a = opts.a;
    if (opts.constraints.length) return "extrems";
    if (/corb(?:a|es) de nivell/i.test(statement) && !/crític|extrem/i.test(statement)) return "nivells";
    if (r.limit || /l[ií]mit/i.test(text)) return a ? "limit" : "nivells";
    if (/contínu|continuï/i.test(text) && a && tema === 2) return "limit";
    if (/diferenci|direccional|deriva(?:d[ae]|bl)|tangent|parcials|Taylor|polinomi|\\partial/i.test(text)) return /crític|extrem/i.test(text) ? "extrems" : "derivades";
    if (/extrem|crític|hessian|m[àa]xim(?!al)|m[ií]nim|sella/i.test(text)) return "extrems";
    return tema === 5 ? "extrems" : "nivells";
  }

  function valid(opts) {
    // Everything must be a formula of the variables and parameters it declares.
    const o = { vars: opts.labels };
    try {
      const P = Object.fromEntries(Object.entries(opts.params || {}).map(([k, v]) => [k, v.value]));
      if (opts.f) Vis.fn(opts.f, { ...o, params: P });
      for (const m of opts.map || []) Vis.fn(m, { ...o, params: P });
      for (const c of [...opts.constraints, ...opts.curves]) Vis.relation(c, { ...o, params: P });
      for (const p of [...(opts.pieces || []), ...(opts.mapPieces || []).flat()]) for (const w of p.when || []) Vis.relation(w, { ...o, params: P });
      return true;
    } catch { return false; }
  }

  Vis.latex = { toExpr: (src, vars) => toExpr(src, vars).expr, read, relations, number, forExercise };
})();
