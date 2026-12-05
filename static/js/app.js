// Comportamentos gerais da interface.
(function () {
  // ---- Menu lateral no celular
  document.addEventListener("click", function (ev) {
    if (ev.target.closest(".js-abrir-menu")) document.querySelector(".sidebar").classList.add("aberta");
    if (ev.target.closest(".sidebar-fundo")) document.querySelector(".sidebar").classList.remove("aberta");
  });

  // ---- Selects com busca (Tom Select)
  function iniciarSelects(raiz) {
    if (typeof TomSelect === "undefined") return;
    raiz.querySelectorAll("select[data-tom]").forEach(function (el) {
      if (el.tomselect) return;
      const multi = el.dataset.tom === "multi";
      new TomSelect(el, {
        plugins: multi ? ["remove_button"] : [],
        maxOptions: null,
        allowEmptyOption: false,
        placeholder: el.dataset.placeholder || (multi ? "Buscar e adicionar…" : "Buscar…"),
        render: { no_results: function () { return '<div class="no-results">Nada encontrado</div>'; } },
      });
    });
  }
  window.iniciarSelects = iniciarSelects;
  document.addEventListener("DOMContentLoaded", function () { iniciarSelects(document); });

  // ---- Formsets: adicionar linha
  document.addEventListener("click", function (ev) {
    const botao = ev.target.closest(".js-add-linha");
    if (!botao) return;
    const card = botao.closest(".formset");
    const prefixo = card.dataset.prefix;
    const total = card.querySelector("#id_" + prefixo + "-TOTAL_FORMS");
    const indice = parseInt(total.value, 10);
    const html = card.querySelector(".js-modelo").innerHTML.replace(/__prefix__/g, indice);
    const corpo = card.querySelector(".js-linhas");
    corpo.insertAdjacentHTML("beforeend", html);
    total.value = indice + 1;
    iniciarSelects(corpo.lastElementChild);
  });

  // ---- Excluir linha de formset (ícone de lixeira). Linhas novas somem; as salvas ficam marcadas.
  document.addEventListener("click", function (ev) {
    const item = ev.target.closest(".formset .js-item");
    if (!item) return;
    if (ev.target.closest(".js-excluir")) {
      if (item.dataset.novo) { item.remove(); return; }
      item.querySelector("[name$=DELETE]").checked = true;
      item.classList.add("excluido");
    }
    if (ev.target.closest(".js-desfazer")) {
      item.querySelector("[name$=DELETE]").checked = false;
      item.classList.remove("excluido");
    }
  });

  // ---- Filtros que se aplicam sozinhos
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("form.filtros").forEach(function (f) {
      let t;
      f.addEventListener("change", function () { f.requestSubmit(); });
      // Não manda filtros vazios na URL.
      f.addEventListener("submit", function () {
        f.querySelectorAll("input, select").forEach(function (c) { if (!c.value) c.disabled = true; });
      });
      f.addEventListener("input", function (ev) {
        if (ev.target.type !== "search") return;
        clearTimeout(t);
        t = setTimeout(function () { f.requestSubmit(); }, 450);
      });
      const busca = f.querySelector("input[type=search]");
      if (busca && busca.value) { busca.focus(); busca.setSelectionRange(busca.value.length, busca.value.length); }
    });
  });

  // ---- Linhas de tabela clicáveis
  document.addEventListener("click", function (ev) {
    const linha = ev.target.closest("tr[data-href]");
    if (!linha || ev.target.closest("a, button, input, select, label")) return;
    window.location = linha.dataset.href;
  });

  // ---- Fechar mensagens automaticamente
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".toasts .alert-success").forEach(function (el) {
      setTimeout(function () { el.classList.remove("show"); setTimeout(function () { el.remove(); }, 200); }, 5000);
    });
  });
})();
