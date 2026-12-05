"""Peças comuns das listas da administração (formulários de entrevista, regras de nota)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from core.choices import NIVEL_CHOICES, Modalidade


class ListaPorAnoMixin:
    """Lista ordenada do ano mais novo para o mais antigo, com filtros por nome, ano,
    modalidade, nível e situação (ativo/inativo). O modelo precisa de nome, ano,
    modalidade, niveis (lista) e ativo, e do método vale_para(nivel)."""

    campos_filtro = ("q", "ano", "modalidade", "nivel", "situacao")

    def filtros(self):
        g = self.request.GET
        return {c: g.get(c, "").strip() for c in self.campos_filtro}

    def get_queryset(self):
        f = self.filtros()
        qs = super().get_queryset().order_by("-ano", "modalidade", "nome")
        if f["q"]:
            qs = qs.filter(nome__icontains=f["q"])
        if f["ano"].isdigit():
            qs = qs.filter(ano=int(f["ano"]))
        if f["modalidade"] in Modalidade.values:
            qs = qs.filter(modalidade=f["modalidade"])
        if f["situacao"] in ("ativo", "inativo"):
            qs = qs.filter(ativo=f["situacao"] == "ativo")
        if f["nivel"].isdigit():
            # Os níveis ficam numa lista (JSON); filtramos em Python, o volume é pequeno.
            qs = [obj for obj in qs if obj.vale_para(int(f["nivel"]))]
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filtros = self.filtros()
        ctx.update(
            filtros=filtros,
            filtrando=any(filtros.values()),
            total=self.model.objects.count(),
            anos=self.model.objects.order_by("-ano").values_list("ano", flat=True).distinct(),
            modalidades=Modalidade.choices,
            niveis=NIVEL_CHOICES,
        )
        return ctx


class AlternarAtivoView(View):
    """POST: ativa ou inativa o objeto e volta para a página de origem."""

    model = None
    url_lista = None
    genero = "o"  # "o" ou "a", para a mensagem

    def post(self, request, pk):
        obj = get_object_or_404(self.model, pk=pk)
        obj.ativo = not obj.ativo
        obj.save(update_fields=["ativo"])
        estado = ("ativad" if obj.ativo else "inativad") + self.genero
        messages.success(request, f"“{obj.nome}” {estado}.")
        voltar = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(voltar, {request.get_host()}):
            voltar = None
        return redirect(voltar or self.url_lista)
