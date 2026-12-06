// Editor da ficha de rodada: parâmetros (ordem, tipo, nome na fórmula) e fórmula com conferência ao vivo.
(function () {
  const form = document.getElementById("form-ficha");
  const formula = form.querySelector(".js-formula");
  const status = form.querySelector(".js-formula-status");
  const caixaVars = form.querySelector(".js-variaveis");
  const fixas = caixaVars.dataset.fixas.split(";").map((s) => s.split("|"));
  const RESERVADOS = ["min", "max", "abs", "arred", "se", "soma", "tempo", "tempo_max", "e", "ou", "and", "or", "not", "nao"];

  function gerarCodigo(nome) {
    let s = nome.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
    if (!s) return "";
    if (/^\d/.test(s) || RESERVADOS.includes(s) || s.startsWith("n_")) s = "p_" + s;
    return s.slice(0, 40);
  }

  function aplicarItem(item) {
    const tipo = item.querySelector(".js-tipo").value;
    item.querySelector(".js-so-contador").classList.toggle("d-none", tipo !== "contador");
    item.querySelector(".js-rotulo-pontos").textContent = tipo === "contador" ? "Pontos cada" : "Pontos";
    const nome = item.querySelector(".js-nome"), codigo = item.querySelector(".js-codigo");
    if (!item.dataset.ligado) {
      item.dataset.ligado = "1";
      // O nome na fórmula acompanha o nome do parâmetro até ser editado à mão.
      codigo.dataset.auto = !codigo.value || codigo.value === gerarCodigo(nome.value) ? "1" : "";
      nome.addEventListener("input", () => { if (codigo.dataset.auto) codigo.value = gerarCodigo(nome.value); atualizar(); });
      codigo.addEventListener("input", () => { codigo.dataset.auto = codigo.value ? "" : "1"; atualizar(); });
      item.querySelector(".js-tipo").addEventListener("change", () => aplicarItem(item));
    }
    atualizar();
  }

  function parametros() {
    return [...form.querySelectorAll("#parametros .js-item:not(.excluido)")].map((item) => ({
      nome: item.querySelector(".js-nome").value.trim(),
      codigo: item.querySelector(".js-codigo").value.trim() || gerarCodigo(item.querySelector(".js-nome").value),
      tipo: item.querySelector(".js-tipo").value,
      pontos: parseFloat(item.querySelector(".js-pontos").value) || 0,
    })).filter((p) => p.nome && p.codigo);
  }

  function inserir(texto) {
    const ini = formula.selectionStart ?? formula.value.length, fim = formula.selectionEnd ?? ini;
    const antes = formula.value.slice(0, ini), depois = formula.value.slice(fim);
    const sep = antes && !/[\s(]$/.test(antes) ? " " : "";
    formula.value = antes + sep + texto + depois;
    const pos = (antes + sep + texto).length;
    formula.focus(); formula.setSelectionRange(pos, pos);
    form.dispatchEvent(new Event("change"));
    conferir();
  }

  function atualizar() {
    if (!ed) return;
    const ps = parametros();
    caixaVars.innerHTML = "";
    const chip = (codigo, titulo, classe) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "var-chip " + (classe || ""); b.textContent = codigo; b.title = titulo;
      b.addEventListener("click", () => inserir(codigo));
      caixaVars.appendChild(b);
    };
    ps.forEach((p) => {
      chip(p.codigo, `Pontos de “${p.nome}”`);
      chip("n_" + p.codigo, `Quantidade de “${p.nome}”`, "var-qtd");
    });
    fixas.forEach(([k, v]) => chip(k, v, "var-fixa"));
    conferir();
  }

  function conferir() {
    const ps = parametros();
    const valores = { tempo: 300, tempo_max: 480 };
    let soma = 0;
    // Exemplo: 2 de cada quantidade e todos os "completou" marcados.
    ps.forEach((p) => {
      const n = p.tipo === "contador" ? 2 : 1;
      valores[p.codigo] = n * p.pontos; valores["n_" + p.codigo] = n; soma += n * p.pontos;
    });
    valores.soma = soma;
    try {
      const r = Formula.calcular(formula.value, valores);
      status.className = "formula-status ok js-formula-status";
      status.innerHTML = `<i class="bi bi-check-circle"></i> Fórmula válida. Exemplo (2 de cada quantidade, todos completados, 5:00 de tempo): <strong>${r.toLocaleString("pt-BR")}</strong> pontos.`;
    } catch (e) {
      status.className = "formula-status erro js-formula-status";
      status.innerHTML = `<i class="bi bi-exclamation-triangle"></i> ${e.message}`;
    }
  }

  let ed = null;
  ed = EditorItens(document.getElementById("parametros"), { aoIniciar: aplicarItem, aoMudar: atualizar });
  form.querySelector(".js-add").addEventListener("click", () => ed.adicionar());
  form.addEventListener("input", (ev) => { if (ev.target.classList.contains("js-pontos")) conferir(); });
  formula.addEventListener("input", conferir);
  avisoNaoSalvo(form);
  atualizar();
})();
