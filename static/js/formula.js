/* Avaliador de fórmulas (mesma linguagem de rodadas/formula.py).
   Formula.calcular(texto, valores) → número; lança Error com mensagem em português. */
(function () {
  const FUNCOES = {
    min: (...a) => Math.min(...a), max: (...a) => Math.max(...a), abs: (x) => Math.abs(x),
    arred: (x, c = 0) => { const f = Math.pow(10, c); return Math.round(x * f) / f; },
    se: (c, s, n = 0) => (c ? s : n),
  };

  function tokens(texto) {
    const t = texto.replace(/×/g, "*").replace(/÷/g, "/").replace(/≥/g, ">=").replace(/≤/g, "<=");
    const re = /\s*(\d+(?:\.\d+)?|[A-Za-z_][A-Za-z0-9_]*|<=|>=|==|!=|&&|\|\||[-+*/(),<>=!])/y;
    const out = [];
    let pos = 0;
    while (pos < t.length) {
      if (/^\s*$/.test(t.slice(pos))) break;
      re.lastIndex = pos;
      const m = re.exec(t);
      if (!m) throw new Error("A fórmula não está bem escrita. Confira parênteses e operadores.");
      out.push(m[1]);
      pos = re.lastIndex;
    }
    return out;
  }

  function analisar(texto, valores) {
    const tk = tokens(texto);
    let i = 0;
    const ver = () => tk[i];
    const pegar = (esperado) => {
      if (esperado !== undefined && tk[i] !== esperado) throw new Error("A fórmula não está bem escrita. Confira parênteses e operadores.");
      return tk[i++];
    };
    function ou() { let v = e(); while (["ou", "or", "||"].includes(ver())) { pegar(); const d = e(); v = (v || d) ? 1 : 0; } return v; }
    function e() { let v = cmp(); while (["e", "and", "&&"].includes(ver())) { pegar(); const d = cmp(); v = (v && d) ? 1 : 0; } return v; }
    function cmp() {
      let v = soma();
      while (["<", "<=", ">", ">=", "==", "!=", "="].includes(ver())) {
        const op = pegar(); const d = soma();
        v = ({ "<": v < d, "<=": v <= d, ">": v > d, ">=": v >= d, "==": v === d, "=": v === d, "!=": v !== d })[op] ? 1 : 0;
      }
      return v;
    }
    function soma() { let v = mult(); while (["+", "-"].includes(ver())) { const op = pegar(); const d = mult(); v = op === "+" ? v + d : v - d; } return v; }
    function mult() { let v = unario(); while (["*", "/"].includes(ver())) { const op = pegar(); const d = unario(); v = op === "*" ? v * d : (d ? v / d : 0); } return v; }
    function unario() {
      if (ver() === "-") { pegar(); return -unario(); }
      if (ver() === "+") { pegar(); return unario(); }
      if (["!", "not", "nao", "não"].includes(ver())) { pegar(); return unario() ? 0 : 1; }
      return primario();
    }
    function primario() {
      const t = ver();
      if (t === undefined) throw new Error("A fórmula terminou antes da hora.");
      if (t === "(") { pegar(); const v = ou(); pegar(")"); return v; }
      if (/^\d/.test(t)) { pegar(); return parseFloat(t); }
      if (/^[A-Za-z_]/.test(t)) {
        pegar();
        if (ver() === "(") {
          if (!FUNCOES[t]) throw new Error(`Função “${t}” não existe. Use min, max, abs, arred ou se.`);
          pegar();
          const args = [];
          if (ver() !== ")") { args.push(ou()); while (ver() === ",") { pegar(); args.push(ou()); } }
          pegar(")");
          return FUNCOES[t](...args);
        }
        if (!(t in valores)) throw new Error(`“${t}” não é um parâmetro desta ficha.`);
        return Number(valores[t]);
      }
      throw new Error("A fórmula não está bem escrita. Confira parênteses e operadores.");
    }
    const v = ou();
    if (i < tk.length) throw new Error("A fórmula não está bem escrita. Confira parênteses e operadores.");
    return v;
  }

  window.Formula = {
    calcular(texto, valores) {
      if (!texto || !texto.trim()) return Number(valores.soma || 0);
      return Math.round(analisar(texto, valores) * 100) / 100;
    },
  };
})();
