// Editor da regra de nota final: componentes, critérios de desempate e novos tipos de critério.
(function () {
  const form = document.getElementById("form-regra");
  const modalidade = niveisPorModalidade(form);

  // ---------- Opções que dependem da modalidade (fonte do componente, tipo de desempate)
  function filtrarOpcoes(select) {
    const m = modalidade.value;
    let selecionadaValida = true;
    [...select.options].forEach((o) => {
      if (!o.dataset.modalidades) return;
      const ok = !m || o.dataset.modalidades.split(" ").includes(m);
      o.hidden = !ok;
      o.disabled = !ok;
      if (o.selected && !ok) selecionadaValida = false;
    });
    if (!selecionadaValida) select.value = "";
  }
  function filtrarTudo() {
    form.querySelectorAll(".js-fonte, .js-tipo").forEach(filtrarOpcoes);
    form.querySelectorAll("#componentes .js-item").forEach(aplicarComponente);
    formula();
  }

  // ---------- Componentes
  const fmt = (n) => (parseFloat(n) || 0).toLocaleString("pt-BR", { maximumFractionDigits: 3 });
  const COM_N = ["soma_melhores", "media_melhores"];
  function aplicarComponente(item) {
    const fonte = item.querySelector(".js-fonte").value;
    item.querySelector(".js-so-outro").classList.toggle("d-none", fonte !== "outro");
    item.querySelector(".js-so-n").classList.toggle("d-none", !COM_N.includes(item.querySelector(".js-agregacao").value));
  }
  function descrever(item) {
    const fonteSel = item.querySelector(".js-fonte");
    if (!fonteSel.value) return null;
    const nomeFonte = fonteSel.value === "outro"
      ? (item.querySelector(".js-fonte-nome").value.trim() || "Outro")
      : fonteSel.options[fonteSel.selectedIndex].text;
    const agSel = item.querySelector(".js-agregacao");
    let ag = agSel.options[agSel.selectedIndex].text.toLowerCase();
    if (COM_N.includes(agSel.value)) ag = ag.replace(" n ", " " + (item.querySelector(".js-n").value || "N") + " ");
    const escala = item.querySelector("[name$=normalizar_100]").checked ? " em 0–100" : "";
    return `${fmt(item.querySelector(".js-peso").value)} × ${ag} (${nomeFonte}${escala})`;
  }
  let componentes = null;
  function formula() {
    if (!componentes) return;
    const partes = componentes.ativos().map(descrever).filter(Boolean);
    form.querySelector(".js-formula").textContent = partes.join("  +  ") || "adicione componentes";
  }
  componentes = EditorItens(document.getElementById("componentes"), {
    aoIniciar: (item) => {
      filtrarOpcoes(item.querySelector(".js-fonte"));
      aplicarComponente(item);
      const peso = item.querySelector(".js-peso");
      if (peso.value !== "") peso.value = (parseFloat(peso.value) || 0).toFixed(2);
    },
    aoMudar: () => formula(),
  });
  const listaComp = document.getElementById("componentes");
  listaComp.addEventListener("change", (ev) => {
    const item = ev.target.closest(".js-item");
    if (!item) return;
    aplicarComponente(item);
    if (ev.target.classList.contains("js-peso") && ev.target.value !== "") ev.target.value = (parseFloat(ev.target.value) || 0).toFixed(2);
    if (ev.target.classList.contains("js-fonte") && ev.target.value === "outro") item.querySelector(".js-fonte-nome").focus();
    formula();
  });
  listaComp.addEventListener("input", formula);

  // ---------- Critérios de desempate
  const desempates = EditorItens(document.getElementById("desempates"), {
    aoIniciar: (item) => filtrarOpcoes(item.querySelector(".js-tipo")),
  });

  // ---------- Botões "Adicionar"
  document.querySelectorAll(".js-add").forEach((b) => b.addEventListener("click", () => {
    (b.dataset.lista === "componentes" ? componentes : desempates).adicionar();
  }));

  modalidade.addEventListener("change", filtrarTudo);
  filtrarTudo();

  // ---------- Novo tipo de critério de desempate
  const modalTipo = document.getElementById("modal-tipo");
  const formTipo = document.getElementById("form-tipo");
  const erroTipo = formTipo.querySelector(".js-erro-tipo");
  document.querySelector(".js-novo-tipo").addEventListener("click", () => {
    formTipo.reset();
    erroTipo.textContent = "";
    const m = modalidade.value;
    formTipo.querySelectorAll("[name=modalidades]").forEach((c) => { c.checked = !m || c.value === m; });
    bootstrap.Modal.getOrCreateInstance(modalTipo).show();
    modalTipo.addEventListener("shown.bs.modal", () => formTipo.querySelector("#tipo-nome").focus(), { once: true });
  });
  formTipo.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    erroTipo.textContent = "";
    if (!formTipo.querySelector("[name=modalidades]:checked")) { erroTipo.textContent = "Marque ao menos uma modalidade."; return; }
    const dados = new FormData(formTipo);
    dados.append("csrfmiddlewaretoken", form.querySelector("[name=csrfmiddlewaretoken]").value);
    const resp = await fetch(formTipo.dataset.url, { method: "POST", body: dados, headers: { "X-Requested-With": "fetch" } });
    const json = await resp.json().catch(() => ({ erro: "Não foi possível criar o critério." }));
    if (!resp.ok) { erroTipo.textContent = json.erro || "Não foi possível criar o critério."; return; }
    // A nova opção entra em todos os selects (e no modelo de novas linhas).
    const novaOpcao = () => {
      const o = new Option(json.nome, json.id);
      o.dataset.modalidades = json.modalidades.join(" ");
      return o;
    };
    desempates.modelo.content.querySelector(".js-tipo").append(novaOpcao());
    form.querySelectorAll(".js-tipo").forEach((s) => { s.append(novaOpcao()); filtrarOpcoes(s); });
    bootstrap.Modal.getInstance(modalTipo).hide();
    // Se o critério vale para a modalidade da regra, já entra na lista.
    if (!modalidade.value || json.modalidades.includes(modalidade.value)) {
      const item = desempates.adicionar();
      item.querySelector(".js-tipo").value = String(json.id);
    }
  });

  avisoNaoSalvo(form);
})();
