"use strict";

/* Mathematics of the Visualitzador: formulas as a student types them, fast evaluation with exact derivatives, level
   curves and the numerical study of limits, critical points and extrema. No DOM and no libraries: the tests in
   scripts/frontend/visual-core.test.mjs load this file in Node. Everything hangs from Vis.

   Every study is numerical: it returns a state ("the paths I tried disagree", "unstable"), never a proof, and says
   "I do not know" when the numbers do not settle. */

const Vis = (() => {
  /* ---------- formulas ---------- */

  const FN = { arcsin: "asin", arccos: "acos", arctan: "atan", arctg: "atan", asin: "asin", acos: "acos", atan: "atan",
    sinh: "sinh", cosh: "cosh", tanh: "tanh", sin: "sin", sen: "sin", cos: "cos", tan: "tan", tg: "tan", sec: "sec",
    csc: "csc", cot: "cot", exp: "exp", log: "log", ln: "log", sqrt: "sqrt", cbrt: "cbrt", abs: "abs", max: "max",
    min: "min", sign: "sign", sgn: "sign", floor: "floor", nthroot: "nthRoot" };
  const FN_NAMES = Object.keys(FN).sort((a, b) => b.length - a.length);
  const ARITY = { max: [2, 9], min: [2, 9], nthRoot: [2, 2], log: [1, 2] };
  const SUP = { "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-", "⁺": "+" };

  class ParseError extends Error {
    constructor(message, pos = 0) { super(message); this.pos = pos; }
  }

  function prepare(src) {
    let s = String(src).trim();
    s = s.replace(/^\s*(?:[a-zA-Z]\s*\(\s*[a-zA-Zα-ωϕ]\s*,\s*[a-zA-Zα-ωϕ]\s*\)|[zf])\s*=(?!=)\s*/, "");  // "f(x,y) =", "z ="
    s = s.replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+/g, (m) => `^(${[...m].map((c) => SUP[c]).join("")})`);
    return s.replace(/\*\*/g, "^").replace(/[·⋅×∗]/g, "*").replace(/[−–—]/g, "-").replace(/÷/g, "/")
      .replace(/π/g, " pi ").replace(/√/g, " sqrt").replace(/∛/g, " cbrt").replace(/½/g, "(1/2)").replace(/¼/g, "(1/4)")
      .replace(/[[{]/g, "(").replace(/[\]}]/g, ")").replace(/‖/g, "|");
  }

  const WORD = /^[a-zA-Zα-ωϕ]+/;

  function tokenize(s, vars, params) {
    const out = [], call = [];
    for (let i = 0; i < s.length;) {
      const c = s[i];
      if (/\s/.test(c)) { i++; continue; }
      const num = /^(?:\d+(?:\.\d+)?|\.\d+)/.exec(s.slice(i));
      if (num) {
        let v = num[0];
        i += v.length;
        // Decimal comma only outside parentheses: "1,5x", but max(1,5) and (1,5) keep their comma.
        const dec = /^,(\d+)/.exec(s.slice(i));
        if (dec && !v.includes(".") && !call.length) { v += `.${dec[1]}`; i += dec[0].length; }
        out.push({ t: "num", v: Number(v), p: i });
        continue;
      }
      const word = WORD.exec(s.slice(i));
      if (word) {
        const w = word[0], start = i;
        for (let k = 0; k < w.length;) {
          const rest = w.slice(k), low = rest.toLowerCase();
          const f = FN_NAMES.find((n) => low.startsWith(n));
          if (f) { out.push({ t: "fn", v: FN[f], raw: f, p: start + k }); k += f.length; continue; }
          if (low.startsWith("pi")) { out.push({ t: "con", v: "pi", p: start + k }); k += 2; continue; }
          const ch = rest[0];
          if (vars.includes(ch)) out.push({ t: "var", v: ch, p: start + k });
          else if (ch === "e" || (ch === "E" && !params)) out.push({ t: "con", v: "e", p: start + k });  // sympy writes e as E
          else if (params) out.push({ t: "par", v: ch, p: start + k });
          else throw new ParseError(`«${rest}» no és cap variable. ${vars.length ? `Fes servir ${listText(vars)}` : "Aquí hi va un nombre"}.`, start + k);
          k++;
        }
        i += w.length;
        continue;
      }
      if ("+-*/^(),|".includes(c)) {
        if (c === "(") call.push(out[out.length - 1]?.t === "fn");
        if (c === ")") call.pop();
        out.push({ t: "op", v: c, p: i });
        i++;
        continue;
      }
      throw new ParseError(`No s'entén «${c}».`, i);
    }
    return out;
  }

  const listText = (v) => (v.length < 2 ? v.join("") : `${v.slice(0, -1).join(", ")} i ${v[v.length - 1]}`);
  const num = (v) => ({ k: "num", v });
  const bin = (op, a, b) => ({ k: "bin", op, a, b });
  const isOp = (tok, v) => tok?.t === "op" && tok.v === v;

  function parse(src, { vars = ["x", "y"], params = true } = {}) {
    // -> { ast, params }. Throws ParseError with a Catalan message and a position in the (prepared) text.
    if (typeof src === "object" && src?.ast) return src;
    const s = prepare(src);
    if (!s) throw new ParseError("Escriu una fórmula.");
    const rel = s.search(/[=<>≤≥]/);
    if (rel >= 0) throw new ParseError("Això és una equació: escriu només la fórmula, o posa-la a les restriccions.", rel);
    if (s.includes("\\")) throw new ParseError("Escriu la fórmula sense ordres de LaTeX.", s.indexOf("\\"));
    const T = tokenize(s, vars, params), used = new Set();
    let i = 0, bars = 0;
    const end = () => i >= T.length;
    const fail = (msg) => { throw new ParseError(msg, T[i]?.p ?? s.length); };
    const starts = () => !end() && (["num", "var", "con", "par", "fn"].includes(T[i].t) || isOp(T[i], "(") || (isOp(T[i], "|") && bars === 0));

    function sum() {
      let a = term();
      while (isOp(T[i], "+") || isOp(T[i], "-")) { const op = T[i++].v; a = bin(op, a, term()); }
      return a;
    }
    function term() {
      let a = factor();
      for (;;) {
        if (isOp(T[i], "*") || isOp(T[i], "/")) { const op = T[i++].v; a = bin(op, a, factor()); }
        else if (starts()) a = bin("*", a, power());
        else return a;
      }
    }
    function factor() {
      if (isOp(T[i], "-")) { i++; return { k: "neg", a: factor() }; }
      if (isOp(T[i], "+")) { i++; return factor(); }
      return power();
    }
    function power() {
      const a = atom();
      if (!isOp(T[i], "^")) return a;
      i++;
      return bin("^", a, exponent());
    }
    function exponent() {
      if (isOp(T[i], "-")) { i++; return { k: "neg", a: exponent() }; }
      return power();
    }
    function atom() {
      if (end()) fail("La fórmula no està acabada.");
      const tok = T[i];
      if (tok.t === "num") { i++; return num(tok.v); }
      if (tok.t === "var" || tok.t === "con") { i++; return { k: tok.t, n: tok.v }; }
      if (tok.t === "par") { i++; used.add(tok.v); return { k: "par", n: tok.v }; }
      if (isOp(tok, "(")) {
        i++;
        const saved = bars;
        bars = 0;  // inside parentheses a bar opens again
        const a = sum();
        bars = saved;
        if (!isOp(T[i], ")")) fail("Falta un parèntesi «)».");
        i++;
        return a;
      }
      if (isOp(tok, "|")) {
        i++; bars++;
        const a = sum();
        if (!isOp(T[i], "|")) fail("Falta tancar el valor absolut «|».");
        i++; bars--;
        return { k: "fn", n: "abs", args: [a] };
      }
      if (tok.t === "fn") return call();
      return fail(`No s'esperava «${tok.v}».`);
    }
    function call() {
      const f = T[i++];
      let pow = null;
      if (isOp(T[i], "^")) {
        i++;
        pow = exponent();
        if (constant(pow) === -1) throw new ParseError(`Per a la inversa escriu arc${f.raw}.`, f.p);
      }
      let args;
      if (isOp(T[i], "(")) {
        i++;
        const saved = bars;
        bars = 0;
        args = [sum()];
        while (isOp(T[i], ",")) { i++; args.push(sum()); }
        bars = saved;
        if (!isOp(T[i], ")")) fail("Falta un parèntesi «)».");
        i++;
      } else {
        // Without parentheses, the product that follows; roots take one factor (√x y is √x times y).
        let arg = power();
        while (f.v !== "sqrt" && f.v !== "cbrt" && starts() && T[i].t !== "fn") arg = bin("*", arg, power());
        args = [arg];
      }
      const [lo, hi] = ARITY[f.v] || [1, 1];
      if (args.length < lo || args.length > hi) throw new ParseError(`«${f.raw}» no té ${args.length} arguments.`, f.p);
      const node = { k: "fn", n: f.v, args };
      return pow ? bin("^", node, pow) : node;
    }
    const ast = sum();
    if (!end()) fail(isOp(T[i], ")") ? "Sobra un parèntesi «)»." : isOp(T[i], ",") ? "Sobra una coma." : `No s'esperava «${T[i].v}».`);
    return { ast, params: [...used].sort() };
  }

  function constant(a) {
    // Value of a constant tree, or null.
    if (a.k === "num") return a.v;
    if (a.k === "neg") { const v = constant(a.a); return v == null ? null : -v; }
    if (a.k === "con") return a.n === "e" ? Math.E : Math.PI;
    if (a.k === "bin") {
      const u = constant(a.a), v = constant(a.b);
      if (u == null || v == null) return null;
      return { "+": u + v, "-": u - v, "*": u * v, "/": u / v, "^": u ** v }[a.op];
    }
    return null;
  }

  /* ---------- evaluation: value, and value with first and second derivatives (forward mode) ---------- */

  const JS = { sin: Math.sin, cos: Math.cos, tan: Math.tan, asin: Math.asin, acos: Math.acos, atan: Math.atan, sinh: Math.sinh,
    cosh: Math.cosh, tanh: Math.tanh, exp: Math.exp, abs: Math.abs, sqrt: Math.sqrt, cbrt: Math.cbrt, log: Math.log, sign: Math.sign, floor: Math.floor,
    sec: (x) => 1 / Math.cos(x), csc: (x) => 1 / Math.sin(x), cot: (x) => 1 / Math.tan(x) };
  const gcd = (a, b) => (b ? gcd(b, a % b) : a);

  function ratio(a) {
    // A constant exponent as a reduced fraction p/q, or null: x^0.2 is a fifth root, like x^(1/5).
    if (a.k === "num") {
      const [, decimals = ""] = String(a.v).split("."), q = 10 ** decimals.length;
      return reduced(Math.round(a.v * q), q);
    }
    if (a.k === "neg") { const r = ratio(a.a); return r && [-r[0], r[1]]; }
    if (a.k !== "bin") return null;
    const u = ratio(a.a), v = ratio(a.b);
    if (!u || !v) return null;
    if (a.op === "+") return reduced(u[0] * v[1] + v[0] * u[1], u[1] * v[1]);
    if (a.op === "-") return reduced(u[0] * v[1] - v[0] * u[1], u[1] * v[1]);
    if (a.op === "*") return reduced(u[0] * v[0], u[1] * v[1]);
    return a.op === "/" ? reduced(u[0] * v[1], u[1] * v[0]) : null;
  }

  function reduced(p, q) {
    if (!q || !Number.isSafeInteger(p) || !Number.isSafeInteger(q)) return null;
    const g = gcd(Math.abs(p), Math.abs(q)) || 1;
    return [(p / g) * Math.sign(q), Math.abs(q) / g];
  }

  function oddRootPow(p, q) {
    // u^(p/q) with q odd is the real root, as a student (and the counterexample checker) reads it.
    const e = p / q, odd = Math.abs(p) % 2 === 1;
    return {
      f: (u) => (u < 0 ? (odd ? -1 : 1) * (-u) ** e : u ** e),
      d1: (u) => (u < 0 ? (odd ? 1 : -1) : 1) * e * Math.abs(u) ** (e - 1),
      d2: (u) => (u < 0 ? (odd ? -1 : 1) : 1) * e * (e - 1) * Math.abs(u) ** (e - 2),
    };
  }

  // Scalar function with its first two derivatives. At a corner or a jump there is none: NaN, never the slope of one side.
  const DERIVS = {
    sin: [Math.sin, Math.cos, (u) => -Math.sin(u)], cos: [Math.cos, (u) => -Math.sin(u), (u) => -Math.cos(u)],
    tan: [Math.tan, (u) => 1 / Math.cos(u) ** 2, (u) => 2 * Math.tan(u) / Math.cos(u) ** 2],
    asin: [Math.asin, (u) => 1 / Math.sqrt(1 - u * u), (u) => u / (1 - u * u) ** 1.5],
    acos: [Math.acos, (u) => -1 / Math.sqrt(1 - u * u), (u) => -u / (1 - u * u) ** 1.5],
    atan: [Math.atan, (u) => 1 / (1 + u * u), (u) => -2 * u / (1 + u * u) ** 2],
    sinh: [Math.sinh, Math.cosh, Math.sinh], cosh: [Math.cosh, Math.sinh, Math.cosh],
    tanh: [Math.tanh, (u) => 1 - Math.tanh(u) ** 2, (u) => -2 * Math.tanh(u) * (1 - Math.tanh(u) ** 2)],
    exp: [Math.exp, Math.exp, Math.exp], log: [Math.log, (u) => 1 / u, (u) => -1 / (u * u)],
    sqrt: [Math.sqrt, (u) => 0.5 / Math.sqrt(u), (u) => -0.25 / u ** 1.5],
    cbrt: [Math.cbrt, (u) => 1 / (3 * Math.cbrt(u) ** 2), (u) => -2 / (9 * Math.cbrt(u) ** 5)],
    abs: [Math.abs, (u) => Math.sign(u) || NaN, (u) => (u ? 0 : NaN)], sign: [Math.sign, (u) => (u ? 0 : NaN), (u) => (u ? 0 : NaN)],
    floor: [Math.floor, (u) => (Number.isInteger(u) ? NaN : 0), (u) => (Number.isInteger(u) ? NaN : 0)],
    sec: [JS.sec, (u) => Math.sin(u) / Math.cos(u) ** 2, (u) => (1 + Math.sin(u) ** 2) / Math.cos(u) ** 3],
    csc: [JS.csc, (u) => -Math.cos(u) / Math.sin(u) ** 2, (u) => (1 + Math.cos(u) ** 2) / Math.sin(u) ** 3],
    cot: [JS.cot, (u) => -1 / Math.sin(u) ** 2, (u) => 2 * Math.cos(u) / Math.sin(u) ** 3],
  };

  function compile(ast, vars, P) {
    // Closures: f(a, b) with a, b the values of vars[0] and vars[1]. P holds the live values of the parameters.
    const c = (n) => compile(n, vars, P);
    switch (ast.k) {
      case "num": { const v = ast.v; return () => v; }
      case "con": { const v = ast.n === "e" ? Math.E : Math.PI; return () => v; }
      case "var": return vars.indexOf(ast.n) === 0 ? (a) => a : (a, b) => b;
      case "par": { const n = ast.n; return () => P[n]; }
      case "neg": { const f = c(ast.a); return (a, b) => -f(a, b); }
      case "fn": {
        const g = ast.args.map(c), n = ast.n;
        if (n === "max") return (a, b) => Math.max(...g.map((f) => f(a, b)));
        if (n === "min") return (a, b) => Math.min(...g.map((f) => f(a, b)));
        if (n === "log" && g.length === 2) return (a, b) => Math.log(g[0](a, b)) / Math.log(g[1](a, b));
        if (n === "nthRoot") { const q = constant(ast.args[1]); return nthRoot(q, g[0], g[1]); }
        const f = JS[n], u = g[0];
        return (a, b) => f(u(a, b));
      }
      default: break;
    }
    const f = c(ast.a), g = c(ast.b);
    switch (ast.op) {
      case "+": return (a, b) => f(a, b) + g(a, b);
      case "-": return (a, b) => f(a, b) - g(a, b);
      case "*": return (a, b) => f(a, b) * g(a, b);
      case "/": return (a, b) => f(a, b) / g(a, b);
      default: {
        const r = ratio(ast.b);
        if (r) {
          const [p, q] = r;
          if (q === 1 && p === 2) return (a, b) => { const u = f(a, b); return u * u; };
          if (q === 1 && p === 3) return (a, b) => { const u = f(a, b); return u * u * u; };
          if (q === 1) return (a, b) => f(a, b) ** p;
          if (q % 2 === 1) { const root = oddRootPow(p, q); return (a, b) => root.f(f(a, b)); }
        }
        return (a, b) => f(a, b) ** g(a, b);
      }
    }
  }

  function nthRoot(q, u, n) {
    if (q != null && Number.isInteger(q) && q % 2) return (a, b) => { const v = u(a, b); return Math.sign(v) * Math.abs(v) ** (1 / q); };
    return (a, b) => { const v = u(a, b), k = n(a, b); return v < 0 ? NaN : v ** (1 / k); };
  }

  // Value with derivatives: [v, ∂₀, ∂₁, ∂₀₀, ∂₀₁, ∂₁₁].
  const chain = (u, f, d1, d2) => {
    const a = d1(u[0]), b = d2(u[0]);
    return [f(u[0]), a * u[1], a * u[2], b * u[1] * u[1] + a * u[3], b * u[1] * u[2] + a * u[4], b * u[2] * u[2] + a * u[5]];
  };
  const addJ = (u, w, s) => u.map((v, i) => v + s * w[i]);
  const mulJ = (u, w) => [u[0] * w[0], u[1] * w[0] + u[0] * w[1], u[2] * w[0] + u[0] * w[2],
    u[3] * w[0] + 2 * u[1] * w[1] + u[0] * w[3], u[4] * w[0] + u[1] * w[2] + u[2] * w[1] + u[0] * w[4], u[5] * w[0] + 2 * u[2] * w[2] + u[0] * w[5]];
  const recJ = (u) => chain(u, (v) => 1 / v, (v) => -1 / (v * v), (v) => 2 / (v * v * v));

  function compileJ(ast, vars, P) {
    const c = (n) => compileJ(n, vars, P);
    const k = (v) => [v, 0, 0, 0, 0, 0];
    switch (ast.k) {
      case "num": { const v = k(ast.v); return () => v; }
      case "con": { const v = k(ast.n === "e" ? Math.E : Math.PI); return () => v; }
      case "par": { const n = ast.n; return () => k(P[n]); }
      case "var": return vars.indexOf(ast.n) === 0 ? (a) => [a, 1, 0, 0, 0, 0] : (a, b) => [b, 0, 1, 0, 0, 0];
      case "neg": { const f = c(ast.a); return (a, b) => f(a, b).map((v) => -v); }
      case "fn": {
        const g = ast.args.map(c), n = ast.n;
        if (n === "max" || n === "min") {
          const s = n === "max" ? 1 : -1;
          // On a tie the branches must have the same derivatives, or the maximum has a corner there.
          return (a, b) => g.map((f) => f(a, b)).reduce((m, w) => (w[0] === m[0] ? m.map((v, i) => (v === w[i] ? v : NaN)) : s * w[0] > s * m[0] ? w : m));
        }
        if (n === "log" && g.length === 2) {
          return (a, b) => mulJ(chain(g[0](a, b), ...DERIVS.log), recJ(chain(g[1](a, b), ...DERIVS.log)));
        }
        if (n === "nthRoot") {
          const q = constant(ast.args[1]);
          const pow = q != null && Number.isInteger(q) && q % 2
            ? oddRootPow(1, q) : { f: (u) => u ** (1 / (q ?? 2)), d1: (u) => (u ** (1 / (q ?? 2) - 1)) / (q ?? 2), d2: (u) => (1 / q) * (1 / q - 1) * u ** (1 / q - 2) };
          return (a, b) => chain(g[0](a, b), pow.f, pow.d1, pow.d2);
        }
        const d = DERIVS[n], u = g[0];
        return (a, b) => chain(u(a, b), ...d);
      }
      default: break;
    }
    const f = c(ast.a), g = c(ast.b);
    switch (ast.op) {
      case "+": return (a, b) => addJ(f(a, b), g(a, b), 1);
      case "-": return (a, b) => addJ(f(a, b), g(a, b), -1);
      case "*": return (a, b) => mulJ(f(a, b), g(a, b));
      case "/": return (a, b) => mulJ(f(a, b), recJ(g(a, b)));
      default: {
        const r = ratio(ast.b);
        if (r) {
          const [p, q] = r;
          const pw = q === 1
            ? { f: (u) => u ** p, d1: (u) => (p === 0 ? 0 : p * u ** (p - 1)), d2: (u) => (p === 0 || p === 1 ? 0 : p * (p - 1) * u ** (p - 2)) }
            : q % 2 === 1 ? oddRootPow(p, q)
              : { f: (u) => u ** (p / q), d1: (u) => (p / q) * u ** (p / q - 1), d2: (u) => (p / q) * (p / q - 1) * u ** (p / q - 2) };
          return (a, b) => chain(f(a, b), pw.f, pw.d1, pw.d2);
        }
        // u^v = exp(v log u)
        return (a, b) => {
          const u = f(a, b), v = g(a, b), p = v[0];
          // A parameter as exponent is a constant: x^p has derivatives for x < 0 too.
          if (v.slice(1).every((d) => d === 0)) return chain(u, (t) => t ** p, (t) => (p === 0 ? 0 : p * t ** (p - 1)), (t) => (p === 0 || p === 1 ? 0 : p * (p - 1) * t ** (p - 2)));
          return chain(mulJ(v, chain(u, ...DERIVS.log)), Math.exp, Math.exp, Math.exp);
        };
      }
    }
  }

  /* ---------- printers ---------- */

  const PREC = { "+": 1, "-": 1, "*": 2, "/": 2, neg: 2, "^": 4 };
  const prec = (a) => (a.k === "neg" ? PREC.neg : a.k === "bin" ? PREC[a.op] : 5);
  const numText = (v) => {
    const s = String(v);
    return s.includes("e") ? v.toFixed(12).replace(/0+$/, "").replace(/\.$/, "") : s;
  };

  function print(ast, style) {
    // style: { pow, fn: name -> name, mul: between two factors }
    const wrap = (a, p, strict = false) => {
      const s = print(a, style);
      return prec(a) < p || (strict && prec(a) === p) ? `(${s})` : s;
    };
    switch (ast.k) {
      case "num": return numText(ast.v);
      case "con": return style.exp && ast.n === "e" ? "exp(1)" : ast.n;
      case "var": case "par": return ast.n;
      case "neg": return `-${wrap(ast.a, 3)}`;
      case "fn": {
        const name = style.fn(ast.n, ast.args);
        if (name === "nthRoot") return `(${wrap(ast.args[0], 5)})${style.pow}(1/(${print(ast.args[1], style)}))`;
        return `${name}(${ast.args.map((a) => print(a, style)).join(",")})`;
      }
      default: break;
    }
    if (ast.op === "^") {
      const e = ast.b;
      const exp = prec(e) >= 5 && e.k !== "fn" ? print(e, style) : `(${print(e, style)})`;
      if (style.exp && ast.a.k === "con" && ast.a.n === "e") return `exp(${print(e, style)})`;
      return `${wrap(ast.a, 5)}${style.pow}${exp}`;
    }
    if (ast.op === "*") return `${wrap(ast.a, 2)}*${wrap(ast.b, 2, true)}`;
    if (ast.op === "/") return `${wrap(ast.a, 2)}/${wrap(ast.b, 2, true)}`;
    return `${wrap(ast.a, 1)}${ast.op}${wrap(ast.b, 1, ast.op === "-")}`;
  }

  const toExpr = (ast) => print(ast, { pow: "^", fn: (n) => n });
  const SYM = { asin: "asin", acos: "acos", atan: "atan", abs: "Abs", log: "log", sqrt: "sqrt", cbrt: "cbrt", max: "Max", min: "Min", sign: "sign", floor: "floor" };
  const toSympy = (ast) => print(ast, { pow: "**", exp: true, fn: (n) => (n === "nthRoot" ? "nthRoot" : SYM[n] || n) });

  function toTex(ast) {
    const t = (a) => toTex(a);
    const w = (a, p, strict = false) => (prec(a) < p || (strict && prec(a) === p) ? `\\left(${t(a)}\\right)` : t(a));
    switch (ast.k) {
      case "num": return numText(ast.v).replace(".", "{,}");
      case "var": case "con": case "par": return GREEK[ast.n] || ast.n;
      case "neg": return `-${w(ast.a, 3)}`;
      case "fn": {
        const a = ast.args[0];
        if (ast.n === "abs") return `\\left|${t(a)}\\right|`;
        if (ast.n === "sqrt") return `\\sqrt{${t(a)}}`;
        if (ast.n === "cbrt") return `\\sqrt[3]{${t(a)}}`;
        if (ast.n === "nthRoot") return `\\sqrt[${t(ast.args[1])}]{${t(a)}}`;
        if (ast.n === "max" || ast.n === "min") return `\\${ast.n}\\left(${ast.args.map(t).join(",\\,")}\\right)`;
        const name = TEXFN[ast.n] || `\\operatorname{${ast.n}}`;
        return ast.args.length === 1 && prec(a) > 2 && a.k !== "fn" && a.k !== "num" ? `${name} ${t(a)}` : `${name}\\left(${ast.args.map(t).join(",\\,")}\\right)`;
      }
      default: break;
    }
    if (ast.op === "/") return `\\frac{${t(ast.a)}}{${t(ast.b)}}`;
    if (ast.op === "^") {
      if (ast.a.k === "fn" && TEXFN[ast.a.n] && constant(ast.b) > 0 && ast.a.args.length === 1) {
        const [b] = ast.a.args;
        return `${TEXFN[ast.a.n]}^{${t(ast.b)}}${prec(b) > 2 && b.k !== "fn" && b.k !== "num" ? ` ${t(b)}` : `\\left(${t(b)}\\right)`}`;
      }
      return `${ast.a.k === "fn" && ast.a.n !== "abs" ? `\\left(${t(ast.a)}\\right)` : w(ast.a, 5)}^{${t(ast.b)}}`;
    }
    if (ast.op === "*") {
      const a = w(ast.a, 2), b = w(ast.b, 2, true);
      // 2·3 needs a dot; 4xy does not, and neither does 2(x + y).
      const startsNum = (n) => (n.k === "num" ? true : n.k === "bin" && ["*", "^"].includes(n.op) ? startsNum(n.a) : false);
      return startsNum(ast.b) ? `${a}\\cdot ${b}` : `${a}${/[a-zA-Z]$/.test(a) && /^[a-zA-Z]/.test(b) && a.startsWith("\\") ? "\\," : ""}${b}`;
    }
    return `${w(ast.a, 1)}${ast.op}${w(ast.b, 1, ast.op === "-")}`;
  }
  const TEXFN = { sin: "\\sin", cos: "\\cos", tan: "\\tan", asin: "\\arcsin", acos: "\\arccos", atan: "\\arctan", sinh: "\\sinh",
    cosh: "\\cosh", tanh: "\\tanh", exp: "\\exp", log: "\\ln", sec: "\\sec", csc: "\\csc", cot: "\\cot" };
  const GREEK = { pi: "\\pi", α: "\\alpha", β: "\\beta", γ: "\\gamma", δ: "\\delta", ε: "\\varepsilon", θ: "\\theta", φ: "\\varphi", ϕ: "\\varphi", λ: "\\lambda", ρ: "\\rho", ω: "\\omega", μ: "\\mu", σ: "\\sigma" };

  /* ---------- functions ---------- */

  function fn(src, { vars = ["x", "y"], params = {}, allow = true } = {}) {
    // A real function of vars[0], vars[1] (or of one variable). Throws ParseError.
    const { ast, params: names } = parse(src, { vars, params: allow });
    const P = {};
    for (const n of names) P[n] = params[n] ?? 1;
    const value = compile(ast, vars, P), jet = compileJ(ast, vars, P);
    const fin = (v) => (Number.isFinite(v) ? v : NaN);
    return {
      ast, vars, params: names, P,
      f: (a, b) => fin(value(a, b)),
      regular: () => true,
      jet,
      grad: (a, b) => { const j = jet(a, b); return [j[1], j[2]]; },
      hess: (a, b) => { const j = jet(a, b); return [[j[3], j[4]], [j[4], j[5]]]; },
      tex: () => toTex(ast), expr: () => toExpr(ast), sympy: () => toSympy(ast),
    };
  }

  function piecewise(pieces, opts = {}) {
    // [{ f, when: ["y < x^2", …] }, …, { f }]: the first piece whose conditions hold. The last one, without `when`, is the rest.
    const parts = pieces.map((p) => ({ ...fn(p.f, opts), when: (p.when || []).map((c) => relation(c, opts)) }));
    const pick = (a, b) => parts.find((p) => p.when.every((c) => (c.eq ? c.on(a, b) : c.holds(a, b)))) || null;
    const run = (name) => (a, b) => { const p = pick(a, b); return p ? p[name](a, b) : NaN; };
    // Does the formula of the piece hold all around the point, and not only at it? Its derivatives are those of f only then.
    const regular = (a, b) => {
      const at = pick(a, b), d = 1e-7 * (1 + Math.abs(a) + Math.abs(b));
      return !!at && !at.when.some((c) => c.eq) && Array.from({ length: 16 }, (_, k) => (Math.PI * k) / 8).every((t) => pick(a + d * Math.cos(t), b + d * Math.sin(t)) === at)
        && !parts.some((p) => p !== at && p.when.length && p.when.every((c) => (c.eq ? c.holds(a, b) : c.h(a, b) <= 0)));
    };
    return { ...parts[parts.length - 1], parts, regular, f: (a, b) => { const p = pick(a, b); return p ? p.f(a, b) : NaN; }, jet: run("jet"),
      grad: (a, b) => { const p = pick(a, b); return p ? p.grad(a, b) : [NaN, NaN]; },
      hess: (a, b) => { const p = pick(a, b); return p ? p.hess(a, b) : [[NaN, NaN], [NaN, NaN]]; },
      tex: () => parts.map((p) => p.tex()).join(",\\ "), piecewise: true };
  }

  /* ---------- relations: x² + y² ≤ 1, y = x, 0 < y ---------- */

  function relation(src, opts = {}) {
    const m = /^(.*?)(<=|>=|=|<|>|≤|≥)(.*)$/.exec(String(src).trim());
    if (!m) throw new ParseError(`«${String(src).trim()}»: falta =, <=, <, >= o >.`);
    const op = { "≤": "<=", "≥": ">=" }[m[2]] || m[2], strict = op === "<" || op === ">";
    const L = fn(m[1], opts), R = fn(m[3], opts);
    const g = fn({ ast: bin("-", L.ast, R.ast), params: [...new Set([...L.params, ...R.params])] }, opts);
    const sign = op === ">=" || op === ">" ? -1 : 1, eq = op === "=";
    // g = lhs - rhs; inside: h = sign·g <= 0 (< 0 if strict), or g = 0.
    const h = (a, b) => sign * g.f(a, b);
    const tol = (a, b) => 1e-9 * (1 + Math.abs(a) + Math.abs(b));
    const holds = (a, b) => { const v = h(a, b); return eq ? Math.abs(v) <= tol(a, b) : strict ? v < 0 : v <= 0; };
    // On the curve up to rounding only: a piece with its own value there must not reach the paths that touch the curve.
    const on = (a, b) => Math.abs(g.f(a, b)) <= 1e-14 * (Math.abs(a) + Math.abs(b) + Math.abs(L.f(a, b)) + Math.abs(R.f(a, b)));
    return { src: String(src).trim(), op, eq, strict, g, h, holds, on, tex: `${L.tex()} ${{ "=": "=", "<=": "\\le", "<": "<", ">=": "\\ge", ">": ">" }[op]} ${R.tex()}` };
  }

  /* ---------- sampling and level curves ---------- */

  const linspace = (a, b, n) => Array.from({ length: n }, (_, i) => a + ((b - a) * i) / (n - 1));

  function grid(f, [x0, x1], [y0, y1], n = 71, m = n) {
    // z[j][i] = f(xs[i], ys[j]), missing values are NaN.
    const xs = linspace(x0, x1, n), ys = linspace(y0, y1, m);
    return { xs, ys, z: ys.map((y) => xs.map((x) => { const v = f(x, y); return Number.isFinite(v) ? v : NaN; })) };
  }

  function contourLines(g, level) {
    // Polylines [[x, y], …] of {z = level}, by marching squares with linear interpolation.
    const { xs, ys, z } = g, nx = xs.length, ny = ys.length;
    const pts = new Map(), adj = new Map();
    const edge = (i, j, vertical) => (j * nx + i) * 2 + (vertical ? 1 : 0);
    const cross = (key, x0, y0, a, x1, y1, b) => {
      if (!pts.has(key)) { const t = a / (a - b); pts.set(key, [x0 + t * (x1 - x0), y0 + t * (y1 - y0)]); }
      return key;
    };
    const link = (p, q) => { for (const [u, w] of [[p, q], [q, p]]) { if (!adj.has(u)) adj.set(u, []); adj.get(u).push(w); } };
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const a = z[j][i] - level, b = z[j][i + 1] - level, c = z[j + 1][i + 1] - level, d = z[j + 1][i] - level;
      if (!Number.isFinite(a + b + c + d)) continue;
      const e = [];
      if ((a > 0) !== (b > 0)) e.push(cross(edge(i, j, false), xs[i], ys[j], a, xs[i + 1], ys[j], b));
      if ((b > 0) !== (c > 0)) e.push(cross(edge(i + 1, j, true), xs[i + 1], ys[j], b, xs[i + 1], ys[j + 1], c));
      if ((d > 0) !== (c > 0)) e.push(cross(edge(i, j + 1, false), xs[i], ys[j + 1], d, xs[i + 1], ys[j + 1], c));
      if ((a > 0) !== (d > 0)) e.push(cross(edge(i, j, true), xs[i], ys[j], a, xs[i], ys[j + 1], d));
      if (e.length === 2) link(e[0], e[1]);
      else if (e.length === 4) {
        if (((a + b + c + d) / 4 > 0) === (a > 0)) { link(e[0], e[1]); link(e[2], e[3]); } else { link(e[0], e[3]); link(e[1], e[2]); }
      }
    }
    const seen = new Set(), lines = [];
    const walk = (start) => {
      const line = [start];
      seen.add(start);
      for (let cur = start; ;) {
        const next = (adj.get(cur) || []).find((k) => !seen.has(k));
        if (next == null) return line;
        seen.add(next); line.push(next); cur = next;
      }
    };
    for (const k of adj.keys()) if (!seen.has(k) && adj.get(k).length === 1) lines.push(walk(k));
    for (const k of adj.keys()) {
      if (seen.has(k)) continue;
      const line = walk(k);
      if ((adj.get(line[line.length - 1]) || []).includes(k)) line.push(k);
      lines.push(line);
    }
    return lines.map((l) => l.map((k) => pts.get(k))).filter((l) => l.length > 1);
  }

  function sample(f, X, Y, n = 121, m = n) {
    // Typed grid for drawing: one array, rows from y = Y[0].
    const z = new Float64Array(n * m), dx = (X[1] - X[0]) / (n - 1), dy = (Y[1] - Y[0]) / (m - 1);
    for (let j = 0; j < m; j++) { const y = Y[0] + j * dy; for (let i = 0; i < n; i++) z[j * n + i] = f(X[0] + i * dx, y); }
    return { z, n, m, X, Y, dx, dy, f };
  }

  function crossing(f, level, x0, y0, a, x1, y1, b) {
    /* Where f crosses `level` on the edge from (x0, y0) to (x1, y1), with a and b the values minus the level at its ends.
       null when f jumps over the level without taking it (the two sides of a pole): no level curve passes there. */
    const p = (t) => [x0 + t * (x1 - x0), y0 + t * (y1 - y0)], size = Math.min(Math.abs(a), Math.abs(b));
    const t = a / (a - b), v = f(...p(t)) - level;
    if (Math.abs(v) <= 0.1 * size) return p(t);
    // Far from the straight line: halve the edge, keeping the change of sign, and see whether the values close in on the level.
    let lo = 0, hi = 1, u = a, w = b;  // u and w: the values at lo and hi
    for (let k = 0; k < 40; k++) {
      const m = (lo + hi) / 2, v = f(...p(m)) - level;
      if (!Number.isFinite(v)) return null;
      if (Math.abs(v) <= 0.01 * size) return p(m);
      if ((v > 0) === (a > 0)) { lo = m; u = v; } else { hi = m; w = v; }
    }
    // An end on the curve itself is off it only by rounding, and nothing gets closer than that: there the two sides have
    // met. At a jump or a pole they are still apart.
    return Math.abs(u - w) <= 1e-3 * Math.max(Math.abs(a), Math.abs(b)) ? p((lo + hi) / 2) : null;
  }

  function segments(g, level) {
    // Flat [x0, y0, x1, y1, …]: cheaper than polylines when the curve is only stroked.
    const { z, n, m, X, Y, dx, dy, f } = g, out = [], pts = [];
    const cut = (x0, y0, a, x1, y1, b) => { const p = crossing(f, level, x0, y0, a, x1, y1, b); if (p) pts.push(p[0], p[1]); else pts.push(NaN, NaN); };
    const stroke = (i, j) => { const s = [pts[i], pts[i + 1], pts[j], pts[j + 1]]; if (s.every(Number.isFinite)) out.push(...s); };
    for (let j = 0; j < m - 1; j++) {
      const y0 = Y[0] + j * dy;
      for (let i = 0; i < n - 1; i++) {
        const k = j * n + i, a = z[k] - level, b = z[k + 1] - level, c = z[k + n + 1] - level, d = z[k + n] - level;
        const s = (a > 0) + (b > 0) + (c > 0) + (d > 0);
        if (s === 0 || s === 4 || !Number.isFinite(a + b + c + d)) continue;
        const x0 = X[0] + i * dx;
        pts.length = 0;
        if (a > 0 !== b > 0) cut(x0, y0, a, x0 + dx, y0, b);
        if (b > 0 !== c > 0) cut(x0 + dx, y0, b, x0 + dx, y0 + dy, c);
        if (d > 0 !== c > 0) cut(x0, y0 + dy, d, x0 + dx, y0 + dy, c);
        if (a > 0 !== d > 0) cut(x0, y0, a, x0, y0 + dy, d);
        if (pts.length === 4) stroke(0, 2);
        else if ((a + b + c + d > 0) === (a > 0)) { stroke(0, 2); stroke(4, 6); }
        else { stroke(0, 6); stroke(2, 4); }
      }
    }
    return out;
  }

  function niceStep(raw) {
    const p = 10 ** Math.floor(Math.log10(raw)), m = raw / p;
    return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
  }

  function levels(g, target = 11) {
    // Uniform levels, so that close curves mean a steep surface; 0 is one of them when it is in range.
    const v = Array.from(g.z).filter(Number.isFinite).sort((a, b) => a - b);
    if (!v.length) return { list: [], step: 1, lo: -1, hi: 1 };
    const q = (t) => v[Math.round(t * (v.length - 1))];
    const lo = q(0.02), hi = q(0.98);
    if (!(hi - lo > 1e-12 * (1 + Math.abs(hi)))) return { list: [lo], step: 1, lo: lo - 1, hi: lo + 1 };
    const step = niceStep((hi - lo) / target), list = [];
    for (let k = Math.ceil(lo / step - 1e-9); k * step <= hi + 1e-9 * step; k++) list.push(+(k * step).toPrecision(12) || 0);
    return { list, step, lo, hi };
  }

  /* ---------- linear algebra ---------- */

  function solve(A, b) {
    const n = b.length, m = A.map((r, i) => [...r, b[i]]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(m[r][c]) > Math.abs(m[p][c])) p = r;
      if (!(Math.abs(m[p][c]) > 1e-14)) return null;
      [m[c], m[p]] = [m[p], m[c]];
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const k = m[r][c] / m[c][c];
        for (let q = c; q <= n; q++) m[r][q] -= k * m[c][q];
      }
    }
    return m.map((r, i) => r[n] / r[i]);
  }

  function newton(F, x0, { iters = 40, tol = 1e-10, h = 1e-7 } = {}) {
    let x = x0.slice();
    for (let it = 0; it < iters; it++) {
      const fx = F(x);
      if (fx.some((v) => !Number.isFinite(v))) return null;
      if (Math.hypot(...fx) < tol) return x;
      const J = fx.map((_, i) => x.map((_v, j) => { const p = x.slice(); p[j] += h; return (F(p)[i] - fx[i]) / h; }));
      const dx = solve(J, fx.map((v) => -v));
      if (!dx) return null;
      x = x.map((v, i) => v + dx[i]);
    }
    return Math.hypot(...F(x)) < 1e-7 ? x : null;
  }

  function eig(H) {
    const m = (H[0][0] + H[1][1]) / 2, r = Math.hypot((H[0][0] - H[1][1]) / 2, H[0][1]);
    return [m - r, m + r];
  }

  /* ---------- limits ---------- */

  const SCALES = [2, 3, 4, 5, 6, 7, 8].map((e) => 10 ** -e);
  const TOL = 1e-3;
  const near = (u, v, k = 1) => Math.abs(u - v) <= k * TOL * (1 + Math.max(Math.abs(u), Math.abs(v)));

  function paths() {
    // Lines first: when two paths disagree, the simplest pair is the one that is found.
    const out = [];
    for (let k = 0; k < 16; k++) { const t = Math.PI * k / 16; out.push({ at: (s) => [s * Math.cos(t), s * Math.sin(t)] }); }
    // Curves tangent to the axes, y = m·xᵏ and x = m·yᵏ. The parameter is the fast variable, so that they approach at the
    // speed of t; the wide range of m covers what y = m·√x would add.
    for (const [k, ms] of [[2, [1 / 16, 0.25, 0.5, 1, 2, 4, 16]], [3, [1 / 64, 0.25, 1, 4, 64]]]) for (const m of ms) for (const s of [1, -1]) {
      out.push({ at: (t) => [t, s * m * t ** k] }, { at: (t) => [s * m * t ** k, t] });
    }
    // Curves tangent to oblique lines: they decide a quotient whose denominator vanishes on the line, as (x² + y²)/(x + y).
    for (const slope of [1, -1, 2, -2, 0.5, -0.5]) for (const m of [1, -1, 4, -4]) out.push({ at: (t) => [t, slope * t + m * t * t] });
    return out;
  }

  function settle(values) {
    // The value a sequence of samples at 1e-2 … 1e-8 settles at: two steps in a row that agree.
    if (values.filter(Number.isFinite).length < 4) return { state: "nodef" };
    for (let j = 0; j + 2 < values.length; j++) {
      const [a, b, c] = [values[j], values[j + 1], values[j + 2]];
      if ([a, b, c].every(Number.isFinite) && near(a, b) && near(b, c)) return { state: "ok", value: c };
    }
    const tail = values.filter(Number.isFinite).slice(-3);
    return { state: Math.abs(tail[2]) > 1e3 && Math.abs(tail[2]) > 5 * Math.abs(tail[0]) ? "creix" : "inestable" };
  }

  const alongPath = (F, a, path, side = 1) => settle(SCALES.map((t) => { const q = path.at(side * t); return F(a[0] + q[0], a[1] + q[1]); }));

  function circle(F, a, L, r, n = 1440) {
    // Largest |F - L| on the circle of radius r, over the defined points. null if there is none.
    let best = null;
    for (let k = 0; k < n; k++) {
      const th = 2 * Math.PI * k / n, v = F(a[0] + r * Math.cos(th), a[1] + r * Math.sin(th));
      if (Number.isFinite(v) && (best == null || Math.abs(v - L) > best.m)) best = { m: Math.abs(v - L), th };
    }
    return best;
  }

  function limit(F, a, fa = null) {
    /* Numerical study of the limit of F at a. F must not be read at a itself.
       states: "camins"   two paths settle at two different values;
               "existeix" the paths agree on L, the largest distance to L on circles shrinks, and f(a) = L (cont true), or
                          there is no f(a) (cont null);
               "evitable" the same, and f(a) is defined but different from L;
               "dubtos"   the paths agree but the circles do not shrink, or too many paths do not settle;
               "inestable" no path settles;  "nodef" too few defined points. */
    const rows = [];
    for (const p of paths()) for (const s of [1, -1]) rows.push({ p, s, ...alongPath(F, a, p, s) });
    const defined = rows.filter((r) => r.state !== "nodef"), ok = rows.filter((r) => r.state === "ok");
    if (defined.length < 8) return { state: "nodef" };
    if (!ok.length) return { state: "inestable", creix: rows.some((r) => r.state === "creix") };
    const other = ok.find((r) => !near(r.value, ok[0].value, 3));
    if (other) return { state: "camins", values: [ok[0].value, other.value] };
    const L = ok.map((r) => r.value).sort((u, v) => u - v)[ok.length >> 1];
    // A path that does not settle weakens the claim: the limit is confirmed only if most of them do.
    if (defined.length - ok.length > 0.25 * defined.length) return { state: "dubtos", L, why: "camins" };
    const sup = [1e-1, 1e-2, 1e-3, 1e-4, 1e-5, 1e-6].map((r) => circle(F, a, L, r)).map((c) => (c ? c.m : NaN));
    const s = sup.filter(Number.isFinite);
    if (s.length < 4) return { state: "nodef" };
    const last = s[s.length - 1], scale = 1 + Math.abs(L);
    if (!(last <= TOL * scale || (last < 0.6 * s[Math.max(0, s.length - 4)] && last <= 0.05 * scale))) return { state: "dubtos", L, why: "cercles", sup };
    if (fa != null && Number.isFinite(fa)) return near(fa, L, 3) ? { state: "existeix", L, sup, cont: true } : { state: "evitable", L, fa, sup };
    return { state: "existeix", L, sup, cont: null };
  }

  /* ---------- derivatives at a point ---------- */

  function directional(F, a, fa, u) {
    // Quotients (f(a + tu) - f(a)) / t from both sides; a number only when they settle.
    const q = (t) => (F(a[0] + t * u[0], a[1] + t * u[1]) - fa) / t;
    const r = settle([1e-2, 1e-3, 1e-4, 1e-5, 1e-6].map((t) => q(t)));
    const l = settle([1e-2, 1e-3, 1e-4, 1e-5, 1e-6].map((t) => q(-t)));
    return { plus: r.state === "ok" ? r.value : NaN, minus: l.state === "ok" ? l.value : NaN,
      value: r.state === "ok" && l.state === "ok" && near(r.value, l.value, 3) ? (r.value + l.value) / 2 : NaN };
  }

  function partials(F, a, fa) { return [directional(F, a, fa, [1, 0]).value, directional(F, a, fa, [0, 1]).value]; }

  function gradient(F, jet, a) {
    /* The gradient of F at a. The exact derivatives of the formula when they exist there; otherwise (a value given apart, a
       curve where the formula changes, a corner) the limits of the quotients, NaN where they do not settle.
       jet = null when the formula does not hold around a. */
    const g = jet ? jet(...a) : null;
    if (g && Number.isFinite(g[1]) && Number.isFinite(g[2])) return [g[1], g[2]];
    const fa = F(...a);
    return Number.isFinite(fa) ? partials(F, a, fa) : [NaN, NaN];
  }

  function planeError(F, a, fa, grad, r, n = 720) {
    // sup |f(a + h) - f(a) - grad·h| / r over |h| = r.
    const G = (x, y) => (F(x, y) - fa - grad[0] * (x - a[0]) - grad[1] * (y - a[1])) / r;
    const c = circle(G, a, 0, r, n);
    return c ? c.m : NaN;
  }

  /* ---------- critical points ---------- */

  function kindOf(F, p, span) {
    // Hessian eigenvalues against their own variation close to p: a point where they are mostly noise is degenerate.
    const e = eig(F.hess(...p)), d = 1e-3 * span;
    let wob = 0;
    for (const [a, b] of [[d, 0], [-d, 0], [0, d], [0, -d]]) {
      const k = eig(F.hess(p[0] + a, p[1] + b));
      for (const i of [0, 1]) if (Number.isFinite(k[i])) wob = Math.max(wob, Math.abs(k[i] - e[i]));
    }
    if (!e.every(Number.isFinite) || !(Math.min(Math.abs(e[0]), Math.abs(e[1])) > 1.5 * wob)) return "degenerat";
    return e[0] > 0 ? "mínim" : e[1] < 0 ? "màxim" : "sella";
  }

  function collinear(points) {
    // Three or more points on one line.
    for (let i = 0; i < points.length; i++) for (let j = i + 1; j < points.length; j++) {
      const [a, b] = [points[i], points[j]], len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      if (points.filter((c) => Math.abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / len < 1e-3 * (1 + len)).length >= 3) return true;
    }
    return false;
  }

  function onCurve(F, p, span) {
    // Does a curve of critical points pass through p? Then |∇f| vanishes somewhere on every small circle around it.
    const size = (r, th) => { const j = F.jet(p[0] + r * Math.cos(th), p[1] + r * Math.sin(th)); return Math.hypot(j[1], j[2]); };
    return [0.02 * span, 0.007 * span].every((r) => {
      const n = 720, v = Array.from({ length: n }, (_, k) => size(r, (2 * Math.PI * k) / n)), top = Math.max(...v.filter(Number.isFinite));
      if (!(top > 0)) return true;  // ∇f = 0 all around
      return v.some((w, k) => {
        if (!(w <= v[(k + 1) % n] && w <= v[(k + n - 1) % n])) return false;
        let lo = (2 * Math.PI * (k - 1)) / n, hi = (2 * Math.PI * (k + 1)) / n;
        for (let i = 0; i < 60; i++) { const a = lo + (hi - lo) / 3, b = hi - (hi - lo) / 3; if (size(r, a) < size(r, b)) hi = b; else lo = a; }
        return size(r, (lo + hi) / 2) <= 1e-9 * top;
      });
    });
  }

  function critical(F, X, Y, { seeds = 16, budget = 400 } = {}) {
    /* Critical points inside the window by Newton from a grid of seeds. { points: [{ p, v, kind }], many } where `many`
       means they do not look isolated (a curve of them): the list is then not a list of points to classify. */
    const found = [], t0 = now(), span = Math.max(X[1] - X[0], Y[1] - Y[0]);
    for (const x0 of linspace(X[0], X[1], seeds)) for (const y0 of linspace(Y[0], Y[1], seeds)) {
      if (now() - t0 > budget) break;
      let x = x0, y = y0;
      for (let it = 0; it < 40; it++) {
        const j = F.jet(x, y), n = Math.hypot(j[1], j[2]);
        if (!Number.isFinite(n)) break;
        if (n < 1e-12) { found.push([x, y]); break; }
        const D = j[3] * j[5] - j[4] * j[4], tr = j[3] + j[5], h2 = j[3] * j[3] + 2 * j[4] * j[4] + j[5] * j[5];
        if (!Number.isFinite(D) || !(h2 > 0)) break;
        if (Math.abs(D) < 1e-12 * h2) {
          // Rank one, as for (x − y)²: the shortest step to the line of critical points (H⁺ = H / tr²).
          x -= (j[3] * j[1] + j[4] * j[2]) / (tr * tr);
          y -= (j[4] * j[1] + j[5] * j[2]) / (tr * tr);
        } else {
          x -= (j[1] * j[5] - j[2] * j[4]) / D;
          y -= (j[2] * j[3] - j[1] * j[4]) / D;
        }
        if (Math.abs(x) > 1e3 || Math.abs(y) > 1e3) break;
      }
    }
    const inside = (p) => p[0] >= X[0] - 1e-9 && p[0] <= X[1] + 1e-9 && p[1] >= Y[0] - 1e-9 && p[1] <= Y[1] + 1e-9;
    const pts = [];
    for (const p of found) {
      if (inside(p) && !pts.some((q) => Math.hypot(q[0] - p[0], q[1] - p[1]) < 6e-3 * span)) pts.push(p.map((v) => (Math.abs(v) < 1e-9 ? 0 : v)));
    }
    const points = pts.map((p) => ({ p, v: F.f(...p), kind: kindOf(F, p, span) })).filter((q) => Number.isFinite(q.v) || q.kind === "degenerat");
    const deg = points.filter((q) => q.kind === "degenerat").map((q) => q.p);
    const many = deg.length > 8 || (deg.length >= 3 && collinear(deg)) || deg.some((p) => onCurve(F, p, span));
    return { points: many ? points.filter((q) => q.kind !== "degenerat") : points, many };
  }

  const now = () => (typeof performance !== "undefined" ? performance.now() : Date.now());

  /* ---------- extrema on a region ---------- */

  function feasible(cons, p, tol = 1e-7) {
    return cons.every((c) => (c.eq ? Math.abs(c.g.f(...p)) < 1e-6 : c.h(...p) <= tol));
  }

  function leavesWindow(cons, X, Y) {
    // Does the set meet the edge of a window three times as large? A set that does is not contained in the drawing.
    const cx = (X[0] + X[1]) / 2, cy = (Y[0] + Y[1]) / 2, rx = (X[1] - X[0]) / 2 * 3, ry = (Y[1] - Y[0]) / 2 * 3;
    const BX = [cx - rx, cx + rx], BY = [cy - ry, cy + ry];
    const eqs = cons.filter((c) => c.eq);
    if (eqs.length) {
      const rest = cons.filter((c) => !c.eq);
      return eqs.some((c) => contourLines(grid(c.g.f, BX, BY, 181), 0).some((l) => l.some((p) =>
        rest.every((k) => k.h(...p) <= 0) && (Math.abs(p[0] - cx) > rx * 0.985 || Math.abs(p[1] - cy) > ry * 0.985))));
    }
    const n = 61, xs = linspace(BX[0], BX[1], n), ys = linspace(BY[0], BY[1], n);
    const inside = (x, y) => cons.every((c) => c.h(x, y) <= 0);
    return xs.some((x) => inside(x, BY[0]) || inside(x, BY[1])) || ys.some((y) => inside(BX[0], y) || inside(BX[1], y));
  }

  function isOpen(cons, lines) {
    // A strict inequality opens the set only if its boundary meets the closure of the rest.
    return cons.some((c, i) => c.strict && lines[i].some((l) => l.some((p) => cons.every((k, j) => j === i || (k.eq ? Math.abs(k.g.f(...p)) < 1e-4 : k.h(...p) <= 1e-7)))));
  }

  function candidates(F, cons, X, Y) {
    /* Where can f have its extrema on the set? Interior critical points, Lagrange points on each boundary curve,
       corners and singular points of a constraint. Numerical, so it may miss some: an extremum is labelled only when no
       sampled point of the set does better. */
    const eqs = cons.filter((c) => c.eq), span = Math.max(X[1] - X[0], Y[1] - Y[0]);
    const inWin = (p) => p[0] >= X[0] - 1e-9 && p[0] <= X[1] + 1e-9 && p[1] >= Y[0] - 1e-9 && p[1] <= Y[1] + 1e-9;
    const lines = cons.map((c) => contourLines(grid(c.g.f, X, Y, 181), 0));
    const out = [], constantOn = [];
    let many = false;
    if (!eqs.length) {
      const cr = critical(F, X, Y);
      many = cr.many;
      for (const q of cr.points) if (cons.every((c) => c.h(...q.p) < -1e-9)) out.push({ p: q.p, type: "interior" });
    }
    cons.forEach((c, i) => {
      const rest = cons.filter((_, j) => j !== i);
      const ok = (p) => rest.every((k) => (k.eq ? Math.abs(k.g.f(...p)) < 1e-4 : k.h(...p) <= 1e-7));
      const cross = (p) => { const a = F.grad(...p), b = c.g.grad(...p), s = Math.hypot(...a) * Math.hypot(...b) || 1; return (a[0] * b[1] - a[1] * b[0]) / s; };
      const pts = lines[i].flat().filter(ok);
      if (pts.length > 4 && pts.every((p) => Math.abs(cross(p)) < 1e-5)) {
        // ∇f parallel to the normal along the whole curve: f is constant on it.
        const p = pts[0];
        constantOn.push({ src: c.src, tex: c.tex, value: F.f(...p) });
        return;
      }
      const start = (p) => {
        const gs = c.g.grad(...p), fs = F.grad(...p), l0 = (fs[0] * gs[0] + fs[1] * gs[1]) / (gs[0] * gs[0] + gs[1] * gs[1] || 1);
        return newton(([x, y, l]) => { const a = F.grad(x, y), b = c.g.grad(x, y); return [a[0] - l * b[0], a[1] - l * b[1], c.g.f(x, y)]; }, [...p, l0]);
      };
      for (const l of lines[i]) {
        for (let k = 0; k < l.length - 1; k++) {
          const u = cross(l[k]), v = cross(l[k + 1]);
          if (!(u * v <= 0)) continue;
          const r = start(l[k]);
          if (r && inWin(r) && feasible(cons, r.slice(0, 2), 1e-6)) out.push({ p: r.slice(0, 2), lam: r[2], type: "lagrange", src: c.src, tex: c.tex });
        }
        for (const p of l) if (Math.hypot(...c.g.grad(...p)) < 0.05) {
          const r = newton(([x, y]) => c.g.grad(x, y), p);
          if (r && Math.abs(c.g.f(...r)) < 1e-8 && feasible(cons, r, 1e-6)) out.push({ p: r, type: "singular", src: c.src, tex: c.tex });
        }
      }
    });
    for (let i = 0; i < cons.length; i++) for (let j = i + 1; j < cons.length; j++) {
      for (const x0 of linspace(X[0], X[1], 12)) for (const y0 of linspace(Y[0], Y[1], 12)) {
        const r = newton(([x, y]) => [cons[i].g.f(x, y), cons[j].g.f(x, y)], [x0, y0], { iters: 20 });
        if (r && inWin(r) && feasible(cons, r, 1e-6)) out.push({ p: r, type: "cantonada" });
      }
    }
    const cands = [];
    for (const q of out) {
      if (!cands.some((w) => Math.hypot(w.p[0] - q.p[0], w.p[1] - q.p[1]) < 1e-4 * span)) cands.push({ ...q, p: q.p.map((v) => (Math.abs(v) < 1e-9 ? 0 : v)), v: F.f(...q.p) });
    }
    const list = cands.filter((q) => Number.isFinite(q.v));
    const bounded = !leavesWindow(cons, X, Y), open = isOpen(cons, lines);
    // Values of f on the set itself: the curves of the equalities, or a grid of the interior plus the boundary.
    const seen = [];
    if (eqs.length) for (const [i, c] of cons.entries()) if (c.eq) for (const p of lines[i].flat()) if (feasible(cons.filter((k) => !k.eq), p, 1e-6) && Number.isFinite(F.f(...p))) seen.push(F.f(...p));
    if (!eqs.length) {
      for (const x of linspace(X[0], X[1], 61)) for (const y of linspace(Y[0], Y[1], 61)) if (cons.every((c) => c.h(x, y) <= 0)) { const v = F.f(x, y); if (Number.isFinite(v)) seen.push(v); }
      for (const [i, c] of cons.entries()) for (const p of lines[i].flat()) if (cons.every((k, j) => j === i || k.h(...p) <= 0) && Number.isFinite(F.f(...p))) seen.push(F.f(...p));
      for (const q of list) seen.push(q.v);
    }
    let best = { max: -Infinity, min: Infinity };
    for (const v of seen) { best.max = Math.max(best.max, v); best.min = Math.min(best.min, v); }
    for (const q of list) {
      const strict = cons.some((k) => k.strict && Math.abs(k.g.f(...q.p)) < 1e-6);
      q.open = strict;
      const top = q.v >= best.max - 1e-7 * (1 + Math.abs(best.max)), bottom = q.v <= best.min + 1e-7 * (1 + Math.abs(best.min));
      q.ext = top && bottom && list.length === 1 && constantOn.length === 0 && best.max - best.min > 1e-6 ? "" : top && !bottom ? (strict ? "suprem" : "màxim") : bottom && !top ? (strict ? "ínfim" : "mínim") : "";
    }
    // Constants: every point of the set is both.
    const constant = constantOn.length === 1 && cons.length === 1 && eqs.length === 1;
    return { cands: list, many, constant: constant ? constantOn[0] : null, constantOn, bounded, closed: !open, compact: bounded && !open, window: { X, Y }, best };
  }

  /* ---------- windows ---------- */

  function frame(points, { min = 1, max = 12, pad = 1.35 } = {}) {
    // Window [-R, R]² about the origin of the problem that contains the points, with round numbers.
    const r = Math.max(1e-9, ...points.flat().map(Math.abs)) * pad;
    const nice = [1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20].find((v) => v >= Math.max(min, r));
    const R = Math.min(max, nice ?? max);
    return [[-R, R], [-R, R]];
  }

  function landmarks(curve, rest) {
    /* Where to look on a curve that has no end: the point nearest the origin, the crossings with the axes and the points
       where it turns back (a vertex, an end of an ellipse). At most the eight nearest: a wave has infinitely many. */
    const out = [], X = [-12, 12], size = (p) => Math.hypot(...p);
    let first = null;
    for (const l of contourLines(grid(curve.g.f, X, X, 241), 0)) l.forEach((p, k) => {
      if (!rest.every((c) => (c.eq ? true : c.h(...p) <= 1e-7))) return;
      if (!first || size(p) < size(first)) first = p;
      const q = l[k + 1], o = l[k - 1];
      if (q) for (const i of [0, 1]) if (p[i] > 0 !== q[i] > 0) out.push(p);
      if (q && o) for (const i of [0, 1]) if ((p[i] - o[i]) * (q[i] - p[i]) < 0) out.push(p);
    });
    return first ? [first, ...out.sort((p, q) => size(p) - size(q)).slice(0, 8)] : [];
  }

  function autoWindow(F, cons = [], points = [], curves = []) {
    /* Where to look: the points of the problem, the region if it is bounded and what identifies it if it is not, the curves,
       and the isolated critical points (found silently: they choose the size of the window, they are not shown).
       [-2, 2]² if there is nothing. */
    const pts = points.slice(), marks = points.length ? [] : curves.flatMap((c) => landmarks(c, []));
    if (cons.length) {
      for (const R of [2, 4, 8, 14]) {
        const X = [-R, R];
        if (leavesWindow(cons, X.map((v) => v / 3), X.map((v) => v / 3))) continue;
        const box = regionBox(cons, X);
        if (box) {
          const pad = 0.2 * Math.max(box[1] - box[0], box[3] - box[2], 0.5);
          const r = (v) => Math.round(v * 100) / 100;
          return [[r(box[0] - pad), r(box[1] + pad)], [r(box[2] - pad), r(box[3] + pad)]];
        }
        break;
      }
      // A question about a point is studied around it, however long the curve is.
      if (!points.length) cons.forEach((c, i) => marks.push(...landmarks(c, cons.filter((_, j) => j !== i))));
    }
    if (F) {
      try {
        const cr = critical(F, [-3, 3], [-3, 3], { seeds: 9, budget: 60 });
        if (!cr.many) for (const q of cr.points) if (q.kind !== "degenerat") pts.push(q.p);
      } catch { /* a function that Newton cannot follow: the default window */ }
    }
    const inside = pts.filter((p) => p.every(Number.isFinite));
    const [a, b] = [inside.length ? frame(inside, { min: 2, pad: 1.4 })[0][1] : 2, marks.length ? frame(marks, { min: 2, pad: 1.15 })[0][1] : 2], R = Math.max(a, b);
    return [[-R, R], [-R, R]];
  }

  function regionBox(cons, X) {
    const eqs = cons.filter((c) => c.eq), axis = linspace(...X, 121), pts = [];
    if (eqs.length) for (const c of eqs) for (const l of contourLines(grid(c.g.f, X, X, 121), 0)) for (const p of l) if (feasible(cons.filter((k) => !k.eq), p, 1e-6)) pts.push(p);
    if (!eqs.length) for (const x of axis) for (const y of axis) if (cons.every((c) => c.h(x, y) <= 0)) pts.push([x, y]);
    if (!pts.length) return null;
    const a = pts.map((p) => p[0]), b = pts.map((p) => p[1]);
    return [Math.min(...a), Math.max(...a), Math.min(...b), Math.max(...b)];
  }

  /* ---------- numbers for people ---------- */

  function text(v, d = 3) {
    if (!Number.isFinite(v)) return "—";
    const r = Math.abs(v) < 10 ** -d / 2 ? 0 : +v.toFixed(d);
    return String(r).replace(".", ",").replace("-", "−");
  }
  function plain(v, d = 2) {
    // Machine syntax: what goes to the composer or to a formula.
    const r = Math.abs(v) < 10 ** -d / 2 ? 0 : +v.toFixed(d);
    return String(r);
  }

  return { ParseError, parse, fn, piecewise, relation, toExpr, toSympy, toTex, constant, linspace, grid, contourLines, sample, segments,
    levels, niceStep, newton, eig, solve, limit, alongPath, settle, circle, directional, partials, gradient, planeError, critical, candidates,
    leavesWindow, isOpen, autoWindow, frame, text, plain };
})();

if (typeof globalThis !== "undefined") globalThis.Vis = Vis;
