// Editor de perguntas do formulário de entrevista.
(function () {
  const form = document.getElementById("form-formulario");
  const lista = document.getElementById("perguntas");
  const prefixo = lista.dataset.prefix;
  const total = form.querySelector("#id_" + prefixo + "-TOTAL_FORMS");
  const fmt = (n) => n.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  const ativas = () => [...lista.querySelectorAll(".pergunta")].filter((c) => !c.classList.contains("excluido"));

  // ---------- Ordem
  function renumerar() {
    ativas().forEach((c, i) => { c.querySelector(".js-ordem").value = i + 1; });
    resumo();
  }
  function moverPara(card, posicao) {
    const outras = ativas().filter((c) => c !== card);
    posicao = Math.max(1, Math.min(posicao, outras.length + 1));
    const alvo = outras[posicao - 1];
    if (alvo) lista.insertBefore(card, alvo); else lista.appendChild(card);
    renumerar();
    card.classList.remove("destaque"); void card.offsetWidth; card.classList.add("destaque");
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
  lista.addEventListener("change", (ev) => {
    if (ev.target.classList.contains("js-ordem")) {
      const n = parseInt(ev.target.value, 10);
      moverPara(ev.target.closest(".pergunta"), isNaN(n) ? 1 : n);
    }
  });
  lista.addEventListener("keydown", (ev) => {
    if (ev.target.classList.contains("js-ordem") && ev.key === "Enter") { ev.preventDefault(); ev.target.blur(); }
  });
  new Sortable(lista, { handle: ".alca", animation: 160, ghostClass: "arrastando", onEnd: () => { renumerar(); sujo(); } });

  // ---------- Tipo da pergunta
  function aplicarTipo(card) {
    const tipo = card.querySelector(".js-tipo").value;
    card.querySelectorAll("[data-para]").forEach((el) => el.classList.toggle("d-none", el.dataset.para !== tipo));
    card.querySelector(".peso-campo").classList.toggle("invisible", tipo === "texto");
    calcular(card);
  }

  // ---------- Opções (múltipla escolha) sincronizadas com o textarea "texto|pontos"
  function linhaOpcao(texto, pontos) {
    const div = document.createElement("div");
    div.className = "opcao";
    div.innerHTML = '<i class="bi bi-circle"></i><input class="form-control form-control-sm js-op-texto" placeholder="Texto da opção">' +
      '<input type="number" step="0.01" class="form-control form-control-sm js-op-pontos" placeholder="Pontos">' +
      '<button type="button" class="btn-icone btn-texto-perigo js-op-remover" title="Remover opção"><i class="bi bi-x-lg"></i></button>';
    div.querySelector(".js-op-texto").value = texto || "";
    div.querySelector(".js-op-pontos").value = pontos ?? "";
    return div;
  }
  function iniciarOpcoes(card) {
    const area = card.querySelector(".js-opcoes"), alvo = card.querySelector(".js-opcoes-lista");
    alvo.innerHTML = "";
    area.value.split("\n").map((l) => l.trim()).filter(Boolean).forEach((l) => {
      const i = l.lastIndexOf("|");
      alvo.appendChild(i >= 0 ? linhaOpcao(l.slice(0, i).trim(), l.slice(i + 1).trim().replace(",", ".")) : linhaOpcao(l, ""));
    });
    if (!alvo.children.length) { alvo.appendChild(linhaOpcao("", "")); alvo.appendChild(linhaOpcao("", "")); }
  }
  function sincronizarOpcoes(card) {
    const linhas = [...card.querySelectorAll(".opcao")]
      .map((o) => [o.querySelector(".js-op-texto").value.trim(), o.querySelector(".js-op-pontos").value.trim()])
      .filter(([t, p]) => t || p)
      .map(([t, p]) => t + "|" + (p || "0"));
    card.querySelector(".js-opcoes").value = linhas.join("\n");
  }

  // ---------- Pontuação máxima
  function maximo(card) {
    if (card.classList.contains("excluido")) return 0;
    const tipo = card.querySelector(".js-tipo").value;
    const peso = parseFloat(card.querySelector(".js-peso").value) || 0;
    let bruto = 0;
    if (tipo === "escala") bruto = parseFloat(card.querySelector("[name$=escala_max]").value) || 0;
    else if (tipo === "sim_nao") bruto = 1;
    else if (tipo === "multipla") bruto = Math.max(0, ...[...card.querySelectorAll(".js-op-pontos")].map((i) => parseFloat(i.value) || 0));
    return bruto * peso;
  }
  function calcular(card) { card.querySelector(".js-max").textContent = fmt(maximo(card)); resumo(); }
  function resumo() {
    const cards = ativas();
    document.querySelector(".js-total-perguntas").textContent = cards.length;
    document.querySelector(".js-total-pontos").textContent = fmt(cards.reduce((s, c) => s + maximo(c), 0));
    lista.classList.toggle("vazia", cards.length === 0);
  }

  // ---------- Textareas que crescem com o texto
  function autoAltura(el) { el.style.height = "auto"; el.style.height = el.scrollHeight + 2 + "px"; }

  // ---------- Inicialização de um cartão
  function iniciar(card) {
    iniciarOpcoes(card);
    aplicarTipo(card);
    card.querySelectorAll(".js-autoaltura").forEach(autoAltura);
    const peso = card.querySelector(".js-peso");
    if (peso.value !== "") peso.value = (parseFloat(peso.value) || 0).toFixed(2);
  }
  // Ao voltar com erro de validação, as perguntas vêm na ordem do formset: reordena pela posição digitada.
  [...lista.querySelectorAll(".pergunta")]
    .map((c, i) => ({ c, i, n: parseInt(c.querySelector(".js-ordem").value, 10) || 0 }))
    .sort((a, b) => a.n - b.n || a.i - b.i)
    .forEach(({ c }) => lista.appendChild(c));
  lista.querySelectorAll(".pergunta").forEach(iniciar);
  renumerar();
  // Recalcula as alturas quando a fonte terminar de carregar.
  window.addEventListener("load", () => lista.querySelectorAll(".js-autoaltura").forEach(autoAltura));

  // ---------- Eventos dentro dos cartões
  lista.addEventListener("input", (ev) => {
    const card = ev.target.closest(".pergunta");
    if (!card) return;
    if (ev.target.classList.contains("js-autoaltura")) autoAltura(ev.target);
    if (ev.target.closest(".opcao")) sincronizarOpcoes(card);
    calcular(card);
  });
  lista.addEventListener("change", (ev) => {
    const card = ev.target.closest(".pergunta");
    if (!card) return;
    if (ev.target.classList.contains("js-tipo")) aplicarTipo(card);
    if (ev.target.classList.contains("js-peso") && ev.target.value !== "") ev.target.value = (parseFloat(ev.target.value) || 0).toFixed(2);
  });
  lista.addEventListener("click", (ev) => {
    const card = ev.target.closest(".pergunta");
    if (!card) return;
    if (ev.target.closest(".js-add-opcao")) {
      const nova = linhaOpcao("", "");
      card.querySelector(".js-opcoes-lista").appendChild(nova);
      nova.querySelector("input").focus();
    }
    if (ev.target.closest(".js-op-remover")) {
      ev.target.closest(".opcao").remove();
      sincronizarOpcoes(card); calcular(card); sujo();
    }
    if (ev.target.closest(".js-excluir")) {
      card.querySelector("[name$=DELETE]").checked = true;
      card.classList.add("excluido");
      if (card.dataset.novo) card.classList.add("removido");
      renumerar(); sujo();
    }
    if (ev.target.closest(".js-desfazer")) {
      card.querySelector("[name$=DELETE]").checked = false;
      card.classList.remove("excluido");
      renumerar(); calcular(card);
    }
  });

  // ---------- Adicionar pergunta
  document.querySelector(".js-add-pergunta").addEventListener("click", () => {
    const i = parseInt(total.value, 10);
    const html = document.getElementById("modelo-pergunta").innerHTML.replace(/__prefix__/g, i);
    lista.insertAdjacentHTML("beforeend", html);
    total.value = i + 1;
    const card = lista.lastElementChild;
    iniciar(card);
    renumerar();
    card.classList.add("destaque");
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.querySelector("textarea").focus({ preventScroll: true });
    sujo();
  });

  // ---------- Níveis conforme a modalidade
  const modalidade = form.querySelector("[name=modalidade]");
  const NIVEIS = { artistica: ["1", "2"], resgate: ["0", "1", "2"] };
  function aplicarNiveis(marcarTodos) {
    const validos = NIVEIS[modalidade.value] || [];
    document.querySelectorAll(".js-niveis [data-nivel]").forEach((s) => {
      const ok = validos.includes(s.dataset.nivel);
      s.classList.toggle("d-none", !ok);
      const cb = s.querySelector("input");
      if (!ok) cb.checked = false;
      else if (marcarTodos) cb.checked = true;
    });
  }
  modalidade.addEventListener("change", () => aplicarNiveis(true));
  aplicarNiveis(false);

  // ---------- Aviso de alterações não salvas
  let alterado = false, enviando = false;
  function sujo() { alterado = true; form.classList.add("alterado"); }
  form.addEventListener("input", sujo);
  form.addEventListener("change", sujo);
  form.addEventListener("submit", () => {
    enviando = true;
    lista.querySelectorAll(".pergunta").forEach(sincronizarOpcoes);
  });
  window.addEventListener("beforeunload", (ev) => { if (alterado && !enviando) { ev.preventDefault(); ev.returnValue = ""; } });
  document.querySelector(".barra-salvar a").addEventListener("click", () => { alterado = false; });
})();
