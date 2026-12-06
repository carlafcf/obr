/* Formulário de avaliação: soma parcial, limpar resposta, +/- e cópia local das respostas. */
(function () {
  const form = document.querySelector(".js-avaliar");
  if (!form) return;
  const cartoes = [...form.querySelectorAll(".q-cartao")];
  const chave = form.dataset.chave;
  const salvoEm = Number(form.dataset.salvoEm || 0) * 1000;
  let enviando = false;

  const fmt = (n) => (Math.round(n * 100) / 100).toLocaleString("pt-BR");

  function pontosDe(c) {
    const peso = parseFloat(c.dataset.peso) || 1;
    const tipo = c.dataset.tipo;
    if (tipo === "texto") {
      const t = c.querySelector("textarea");
      return { respondida: !!t.value.trim(), pts: 0 };
    }
    const marcado = c.querySelector("input[type=radio]:checked");
    if (marcado) return { respondida: true, pts: parseFloat(marcado.dataset.pts) * peso };
    const num = c.querySelector("input[type=number]");
    if (num && num.value !== "") {
      const v = parseFloat(num.value.replace(",", "."));
      if (!isNaN(v)) return { respondida: true, pts: v * peso };
    }
    return { respondida: false, pts: 0 };
  }

  function atualizar() {
    let total = 0, respondidas = 0;
    cartoes.forEach((c) => {
      const r = pontosDe(c);
      c.classList.toggle("respondida", r.respondida);
      const alvo = c.querySelector(".js-pontos");
      if (alvo) alvo.textContent = r.respondida ? fmt(r.pts) : "–";
      const limpar = c.querySelector(".js-limpar");
      if (limpar) limpar.hidden = !r.respondida;
      if (r.respondida) { respondidas++; c.classList.remove("com-erro"); }
      total += r.pts;
    });
    form.querySelector(".js-total").textContent = fmt(total);
    form.querySelector(".js-respondidas").textContent = `${respondidas} de ${cartoes.length} respondida${cartoes.length === 1 ? "" : "s"}`;
  }

  // ---- cópia local (protege contra bateria acabando / sinal caindo)
  function coletar() {
    const dados = {};
    new FormData(form).forEach((v, k) => { if (k.startsWith("p")) dados[k] = v; });
    return dados;
  }
  function guardar() {
    try { localStorage.setItem(chave, JSON.stringify({ em: Date.now(), dados: coletar() })); } catch (e) { /* sem espaço */ }
  }
  function aplicar(dados) {
    cartoes.forEach((c) => {
      c.querySelectorAll(".js-resp").forEach((el) => {
        const v = dados[el.name];
        if (el.type === "radio") el.checked = v !== undefined && el.value === v;
        else el.value = v ?? "";
      });
    });
    atualizar();
  }
  function iguais(a, b) {
    const ks = new Set([...Object.keys(a), ...Object.keys(b)]);
    return [...ks].every((k) => (a[k] || "") === (b[k] || ""));
  }

  let guardado = null;
  try { guardado = JSON.parse(localStorage.getItem(chave) || "null"); } catch (e) { guardado = null; }
  const aviso = document.querySelector(".js-recuperar");
  if (form.dataset.erros) {
    // Voltou com erro de validação: o que está na tela é o mais recente.
    guardar();
  } else if (guardado && guardado.em > salvoEm && !iguais(guardado.dados, coletar())) {
    aviso.classList.remove("d-none");
    aviso.querySelector(".js-restaurar").addEventListener("click", () => { aplicar(guardado.dados); aviso.classList.add("d-none"); });
    aviso.querySelector(".js-descartar").addEventListener("click", () => { localStorage.removeItem(chave); aviso.classList.add("d-none"); });
  } else if (guardado) {
    localStorage.removeItem(chave);
  }

  // ---- eventos
  form.addEventListener("input", () => { atualizar(); guardar(); });
  form.addEventListener("change", () => { atualizar(); guardar(); });
  form.addEventListener("click", (ev) => {
    const b = ev.target.closest(".js-limpar, .js-mais, .js-menos");
    if (!b) return;
    const c = b.closest(".q-cartao");
    if (b.classList.contains("js-limpar")) {
      c.querySelectorAll("input[type=radio]").forEach((r) => { r.checked = false; });
    } else {
      const n = c.querySelector("input[type=number]");
      const min = parseFloat(n.min), max = parseFloat(n.max);
      const atual = n.value === "" ? (b.classList.contains("js-mais") ? min - 1 : max + 1) : parseFloat(n.value);
      n.value = Math.min(max, Math.max(min, Math.round(atual + (b.classList.contains("js-mais") ? 1 : -1))));
    }
    atualizar(); guardar();
  });

  form.addEventListener("submit", (ev) => {
    const enviar = ev.submitter && ev.submitter.name === "enviar";
    if (enviar) {
      const faltando = cartoes.filter((c) => c.dataset.obrigatoria && !pontosDe(c).respondida);
      if (faltando.length) {
        ev.preventDefault();
        faltando.forEach((c) => c.classList.add("com-erro"));
        faltando[0].scrollIntoView({ behavior: "smooth", block: "center" });
        mostrarAviso(`Falta${faltando.length > 1 ? "m" : ""} ${faltando.length} pergunta${faltando.length > 1 ? "s" : ""} obrigatória${faltando.length > 1 ? "s" : ""}.`);
        return;
      }
    }
    // A cópia local fica guardada até o servidor confirmar: na volta, a data salva é mais nova e ela é apagada.
    enviando = true;
  });

  function mostrarAviso(texto) {
    let el = document.querySelector(".aviso-flutuante");
    if (!el) {
      el = document.createElement("div");
      el.className = "aviso-flutuante";
      document.body.appendChild(el);
    }
    el.textContent = texto;
    el.classList.add("visivel");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("visivel"), 3000);
  }

  window.addEventListener("beforeunload", (ev) => {
    if (enviando) return;
    const g = JSON.parse(localStorage.getItem(chave) || "null");
    if (g && g.em > salvoEm) { ev.preventDefault(); ev.returnValue = ""; }
  });

  atualizar();
})();
