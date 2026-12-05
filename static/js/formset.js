// Adiciona linhas a formsets do Django (ver templates/core/_formset.html).
document.addEventListener("click", function (ev) {
  const botao = ev.target.closest(".js-add-linha");
  if (!botao) return;
  const card = botao.closest(".formset");
  const prefixo = card.dataset.prefix;
  const total = card.querySelector(`#id_${prefixo}-TOTAL_FORMS`);
  const indice = parseInt(total.value, 10);
  const html = card.querySelector(".js-modelo").innerHTML.replace(/__prefix__/g, indice);
  card.querySelector(".js-linhas").insertAdjacentHTML("beforeend", html);
  total.value = indice + 1;
});
