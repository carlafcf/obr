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

  // ---- Fechar mensagens automaticamente
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".toasts .alert-success").forEach(function (el) {
      setTimeout(function () { el.classList.remove("show"); setTimeout(function () { el.remove(); }, 200); }, 5000);
    });
  });
})();
