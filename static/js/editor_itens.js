// Lista de itens de um formset que podem ser reordenados (arrastando ou digitando a posição),
// excluídos (com desfazer) e adicionados a partir de um <template id="modelo-PREFIXO">.
(function () {
  function EditorItens(lista, opcoes) {
    opcoes = opcoes || {};
    const prefixo = lista.dataset.prefix;
    const form = lista.closest("form");
    const total = form.querySelector("#id_" + prefixo + "-TOTAL_FORMS");
    const modelo = document.getElementById("modelo-" + prefixo);
    const avisar = () => { if (opcoes.aoMudar) opcoes.aoMudar(); };

    const itens = () => [...lista.querySelectorAll(":scope > .js-item")];
    const ativos = () => itens().filter((c) => !c.classList.contains("excluido"));

    function renumerar() {
      ativos().forEach((c, i) => { c.querySelector(".js-ordem").value = i + 1; });
      lista.classList.toggle("vazia", ativos().length === 0);
      avisar();
    }
    function destacar(item) {
      item.classList.remove("destaque"); void item.offsetWidth; item.classList.add("destaque");
    }
    function moverPara(item, posicao) {
      const outros = ativos().filter((c) => c !== item);
      posicao = Math.max(1, Math.min(posicao, outros.length + 1));
      const alvo = outros[posicao - 1];
      if (alvo) lista.insertBefore(item, alvo); else lista.appendChild(item);
      renumerar();
      destacar(item);
      item.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    lista.addEventListener("change", (ev) => {
      if (!ev.target.classList.contains("js-ordem")) return;
      const n = parseInt(ev.target.value, 10);
      moverPara(ev.target.closest(".js-item"), isNaN(n) ? 1 : n);
    });
    lista.addEventListener("keydown", (ev) => {
      if (ev.target.classList.contains("js-ordem") && ev.key === "Enter") { ev.preventDefault(); ev.target.blur(); }
    });
    new Sortable(lista, { handle: ".alca", animation: 160, ghostClass: "arrastando", onEnd: () => { renumerar(); form.dispatchEvent(new Event("change")); } });

    lista.addEventListener("click", (ev) => {
      const item = ev.target.closest(".js-item");
      if (!item) return;
      if (ev.target.closest(".js-excluir")) {
        // Itens novos somem da tela, mas continuam no formulário marcados para exclusão:
        // removê-los deixaria um "buraco" na numeração do formset.
        item.querySelector("[name$=DELETE]").checked = true;
        item.classList.add("excluido");
        if (item.dataset.novo) item.classList.add("removido");
        renumerar(); form.dispatchEvent(new Event("change"));
      }
      if (ev.target.closest(".js-desfazer")) {
        item.querySelector("[name$=DELETE]").checked = false;
        item.classList.remove("excluido");
        renumerar();
      }
    });

    function adicionar() {
      const i = parseInt(total.value, 10);
      lista.insertAdjacentHTML("beforeend", modelo.innerHTML.replace(/__prefix__/g, i));
      total.value = i + 1;
      const item = lista.lastElementChild;
      if (opcoes.aoIniciar) opcoes.aoIniciar(item);
      renumerar();
      destacar(item);
      item.scrollIntoView({ behavior: "smooth", block: "center" });
      const primeiro = item.querySelector("select, input:not([type=hidden]):not(.js-ordem)");
      if (primeiro) primeiro.focus({ preventScroll: true });
      form.dispatchEvent(new Event("change"));
      return item;
    }

    // Ao voltar com erro de validação, os itens vêm na ordem do formset: reordena pela posição digitada.
    itens()
      .map((c, i) => ({ c, i, n: parseInt(c.querySelector(".js-ordem").value, 10) || 0 }))
      .sort((a, b) => a.n - b.n || a.i - b.i)
      .forEach(({ c }) => lista.appendChild(c));
    if (opcoes.aoIniciar) itens().forEach(opcoes.aoIniciar);
    renumerar();
    return { lista, modelo, itens, ativos, adicionar, renumerar };
  }

  // Aviso de alterações não salvas (barra flutuante + confirmação ao sair da página).
  function avisoNaoSalvo(form) {
    let alterado = false, enviando = false;
    const sujo = () => { alterado = true; form.classList.add("alterado"); };
    form.addEventListener("input", sujo);
    form.addEventListener("change", sujo);
    form.addEventListener("submit", () => { enviando = true; });
    window.addEventListener("beforeunload", (ev) => { if (alterado && !enviando) { ev.preventDefault(); ev.returnValue = ""; } });
    const descartar = form.querySelector(".barra-salvar a");
    if (descartar) descartar.addEventListener("click", () => { alterado = false; });
  }

  // Mostra só os níveis válidos da modalidade escolhida (chips com data-nivel).
  const NIVEIS = { artistica: ["1", "2"], resgate: ["0", "1", "2"] };
  function niveisPorModalidade(form) {
    const modalidade = form.querySelector("[name=modalidade]");
    const dica = form.querySelector(".js-dica-niveis");
    function aplicar(marcarTodos) {
      const validos = NIVEIS[modalidade.value] || [];
      form.querySelectorAll(".js-niveis [data-nivel]").forEach((s) => {
        const ok = validos.includes(s.dataset.nivel);
        s.classList.toggle("d-none", !ok);
        const cb = s.querySelector("input");
        if (!ok) cb.checked = false;
        else if (marcarTodos) cb.checked = true;
      });
      if (dica) dica.textContent = validos.length ? "Marque os níveis em que esta regra vale." : "Escolha a modalidade para ver os níveis.";
    }
    modalidade.addEventListener("change", () => aplicar(true));
    aplicar(false);
    return modalidade;
  }

  window.EditorItens = EditorItens;
  window.avisoNaoSalvo = avisoNaoSalvo;
  window.niveisPorModalidade = niveisPorModalidade;
})();
