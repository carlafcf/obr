/* Ficha da rodada: cronômetro (com pausa), parâmetros (marcar / + −), nota pela fórmula e confirmação. */
(function () {
  const form = document.querySelector(".js-ficha");
  if (!form) return;
  const params = JSON.parse(form.querySelector(".js-parametros").textContent);
  const porId = Object.fromEntries(params.map((p) => [String(p.id), p]));
  const tempoMax = parseInt(form.dataset.tempoMax, 10) || 0;
  const formulaTexto = form.dataset.formula || "";
  const chave = form.dataset.chave;
  const editando = !!form.dataset.editando;
  const campoTempo = form.querySelector(".js-tempo");
  const fmtNum = (n) => (Math.round(n * 100) / 100).toLocaleString("pt-BR");
  const fmtTempo = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  // ------------------------------------------------------------ cronômetro
  const crono = {
    acumulado: (parseInt(campoTempo.value, 10) || 0) * 1000, // ms
    inicio: null, // Date.now() quando está correndo
    segundos() { return Math.floor((this.acumulado + (this.inicio ? Date.now() - this.inicio : 0)) / 1000); },
  };
  const visor = form.querySelector(".js-crono-tempo");
  const barra = form.querySelector(".js-crono-barra");
  const caixa = form.querySelector(".js-cronometro");
  const btnIniciar = form.querySelector(".js-crono-iniciar");
  let wakeLock = null;

  async function manterTelaLigada(sim) {
    try {
      if (sim && "wakeLock" in navigator && !wakeLock) wakeLock = await navigator.wakeLock.request("screen");
      if (!sim && wakeLock) { await wakeLock.release(); wakeLock = null; }
    } catch (e) { wakeLock = null; }
  }

  function desenharCrono() {
    const s = crono.segundos();
    visor.textContent = fmtTempo(s);
    campoTempo.value = s;
    barra.style.width = tempoMax ? Math.min(100, (s / tempoMax) * 100) + "%" : "0";
    caixa.classList.toggle("correndo", !!crono.inicio);
    caixa.classList.toggle("perto", tempoMax && s >= tempoMax - 60 && s < tempoMax);
    caixa.classList.toggle("esgotado", tempoMax && s >= tempoMax);
    btnIniciar.innerHTML = crono.inicio
      ? '<i class="bi bi-pause-fill"></i> <span>Pausar</span>'
      : `<i class="bi bi-play-fill"></i> <span>${crono.acumulado ? "Continuar" : "Iniciar"}</span>`;
  }
  btnIniciar.addEventListener("click", () => {
    if (crono.inicio) { crono.acumulado += Date.now() - crono.inicio; crono.inicio = null; manterTelaLigada(false); }
    else { crono.inicio = Date.now(); manterTelaLigada(true); }
    desenharCrono(); guardar(); atualizar();
  });
  form.querySelector(".js-crono-zerar").addEventListener("click", () => {
    if (crono.segundos() && !confirm("Zerar o cronômetro?")) return;
    crono.acumulado = 0; crono.inicio = null; manterTelaLigada(false);
    desenharCrono(); guardar(); atualizar();
  });
  const ajuste = form.querySelector(".js-crono-ajuste");
  const ajusteInput = form.querySelector(".js-ajuste-input");
  visor.addEventListener("click", () => {
    ajuste.hidden = !ajuste.hidden;
    if (!ajuste.hidden) { ajusteInput.value = fmtTempo(crono.segundos()); ajusteInput.focus(); ajusteInput.select(); }
  });
  function aplicarAjuste() {
    const m = ajusteInput.value.trim().match(/^(\d{1,3})(?::([0-5]?\d))?$/);
    if (!m) { ajusteInput.classList.add("is-invalid"); return; }
    ajusteInput.classList.remove("is-invalid");
    const s = parseInt(m[1], 10) * 60 + parseInt(m[2] || "0", 10);
    crono.acumulado = s * 1000;
    if (crono.inicio) crono.inicio = Date.now();
    ajuste.hidden = true;
    desenharCrono(); guardar(); atualizar();
  }
  form.querySelector(".js-ajuste-ok").addEventListener("click", aplicarAjuste);
  ajusteInput.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); aplicarAjuste(); } });
  setInterval(() => { if (crono.inicio) desenharCrono(); }, 250);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && crono.inicio) manterTelaLigada(true); });

  // ------------------------------------------------------------ parâmetros
  const secoes = [...form.querySelectorAll(".param")];
  function qtd(sec) { return parseInt(sec.querySelector(".js-qtd").value, 10) || 0; }
  function definir(sec, n) {
    const p = porId[sec.dataset.id];
    const max = p.tipo === "contador" ? (p.maximo ?? Infinity) : 1;
    n = Math.max(0, Math.min(max, n));
    sec.querySelector(".js-qtd").value = n;
    const valor = sec.querySelector(".js-valor");
    if (valor) {
      valor.textContent = n;
      valor.classList.remove("pulso"); void valor.offsetWidth; valor.classList.add("pulso");
      sec.querySelector(".js-menos").disabled = n <= 0;
      sec.querySelector(".js-mais").disabled = n >= max;
    }
    const marcar = sec.querySelector(".js-marcar");
    if (marcar) {
      marcar.setAttribute("aria-pressed", n ? "true" : "false");
      marcar.querySelector(".js-marcar-texto").textContent = n ? "Completou" : "Não completou";
    }
    sec.classList.toggle("ativo", n > 0);
  }
  form.addEventListener("click", (ev) => {
    const b = ev.target.closest(".js-mais, .js-menos, .js-marcar");
    if (!b) return;
    const sec = b.closest(".param");
    if (b.classList.contains("js-marcar")) definir(sec, qtd(sec) ? 0 : 1);
    else definir(sec, qtd(sec) + (b.classList.contains("js-mais") ? 1 : -1));
    if (navigator.vibrate) navigator.vibrate(12);
    guardar(); atualizar();
  });

  // ------------------------------------------------------------ nota
  function calcular() {
    const valores = { tempo: crono.segundos(), tempo_max: tempoMax };
    let soma = 0;
    const linhas = secoes.map((sec) => {
      const p = porId[sec.dataset.id];
      const n = qtd(sec);
      const pts = Math.round(n * p.pontos * 100) / 100;
      valores[p.codigo] = pts; valores["n_" + p.codigo] = n; soma += pts;
      return { p, n, pts };
    });
    valores.soma = Math.round(soma * 100) / 100;
    let nota = null, erro = null;
    try { nota = Formula.calcular(formulaTexto, valores); } catch (e) { erro = e.message; }
    return { linhas, soma: valores.soma, nota, erro, valores };
  }
  function substituir(texto, valores) {
    return (texto || "soma").replace(/[A-Za-z_][A-Za-z0-9_]*/g, (n) => (n in valores ? fmtNum(valores[n]) : n));
  }
  function htmlCalculo(c) {
    const linhas = c.linhas.map(({ p, n, pts }) => `
      <div class="calculo-linha ${n ? "" : "zero"}"><span class="nome">${esc(p.nome)}</span>
        <span class="conta">${p.tipo === "contador" ? `${n} × ${fmtNum(p.pontos)}` : (n ? '<i class="bi bi-check-circle-fill text-success"></i> completou' : '<i class="bi bi-x-circle text-muted"></i> não completou')}</span>
        <span class="pts">${fmtNum(pts)}</span></div>`).join("");
    const s = crono.segundos();
    return `<div class="calculo"><div class="calculo-linhas">${linhas}
        <div class="calculo-linha soma"><span class="nome">Soma dos parâmetros</span><span class="conta"></span><span class="pts">${fmtNum(c.soma)}</span></div></div>
      <div class="calculo-formula"><div><span class="rotulo">Fórmula</span><code>${esc(formulaTexto || "soma")}</code></div>
        <div><span class="rotulo">Com os valores</span><code>${esc(substituir(formulaTexto, c.valores))}</code></div></div>
      <div class="calculo-total"><span>Nota da rodada</span><strong>${c.erro ? "—" : fmtNum(c.nota)}</strong></div>
      ${c.erro ? `<div class="erro-campo">${esc(c.erro)}</div>` : ""}
      <div class="calculo-meta"><span class="${tempoMax && s > tempoMax ? "text-danger fw-semibold" : ""}"><i class="bi bi-stopwatch"></i> ${fmtTempo(s)} de ${fmtTempo(tempoMax)}</span></div></div>`;
  }
  const aoVivo = form.querySelector(".js-calculo-ao-vivo");
  const detalhes = form.querySelector(".js-ver-calculo");
  function atualizar() {
    const c = calcular();
    form.querySelector(".js-total").textContent = c.erro ? "—" : fmtNum(c.nota);
    const marcados = c.linhas.filter((l) => l.n).length;
    form.querySelector(".js-resumo").textContent = `${marcados} de ${c.linhas.length} itens · ${fmtTempo(crono.segundos())}`;
    secoes.forEach((sec, i) => { sec.querySelector(".js-pts").textContent = fmtNum(c.linhas[i].pts); });
    if (detalhes.open) aoVivo.innerHTML = htmlCalculo(c);
  }
  detalhes.addEventListener("toggle", atualizar);
  setInterval(() => { if (crono.inicio) atualizar(); }, 1000);

  // ------------------------------------------------------------ cópia local (bateria, sinal, recarregar)
  function guardar() {
    try {
      localStorage.setItem(chave, JSON.stringify({
        acumulado: crono.acumulado, inicio: crono.inicio,
        qtds: Object.fromEntries(secoes.map((s) => [s.dataset.id, qtd(s)])),
        obs: form.querySelector("#observacoes").value,
      }));
    } catch (e) { /* sem espaço */ }
  }
  form.querySelector("#observacoes").addEventListener("input", guardar);
  if (!editando) {
    let g = null;
    try { g = JSON.parse(localStorage.getItem(chave) || "null"); } catch (e) { g = null; }
    if (g) {
      crono.acumulado = g.acumulado || 0; crono.inicio = g.inicio || null;
      secoes.forEach((s) => { if (g.qtds && s.dataset.id in g.qtds) s.querySelector(".js-qtd").value = g.qtds[s.dataset.id]; });
      if (g.obs && !form.querySelector("#observacoes").value) form.querySelector("#observacoes").value = g.obs;
      if (crono.inicio) manterTelaLigada(true);
    }
  }

  // ------------------------------------------------------------ salvar
  const modal = document.getElementById("modal-confirmar");
  form.querySelector(".js-salvar").addEventListener("click", () => {
    if (crono.inicio) { crono.acumulado += Date.now() - crono.inicio; crono.inicio = null; manterTelaLigada(false); desenharCrono(); guardar(); }
    const c = calcular();
    if (c.erro) { alert("A fórmula desta ficha tem um problema: " + c.erro + " Avise o administrador."); return; }
    modal.querySelector(".js-calculo-confirmar").innerHTML = htmlCalculo(c);
    bootstrap.Modal.getOrCreateInstance(modal).show();
  });
  let enviando = false;
  form.addEventListener("submit", () => { enviando = true; campoTempo.value = crono.segundos(); });
  window.addEventListener("beforeunload", (ev) => {
    if (enviando || editando) return;
    if (crono.segundos() || secoes.some((s) => qtd(s))) { ev.preventDefault(); ev.returnValue = ""; }
  });

  secoes.forEach((s) => definir(s, qtd(s)));
  desenharCrono();
  atualizar();
})();
