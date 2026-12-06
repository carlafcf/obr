from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import DeleteView, ListView

from core.mixins import AdminRequeridoMixin
from core.views_formset import CriarComFormsets, EditarComFormsets
from core.views_lista import AlternarAtivoView, ListaPorAnoMixin

from . import formula
from .forms import DuplicarFichaForm, FichaForm, ParametroFormSet
from .models import FichaRodada


class FichaLista(AdminRequeridoMixin, ListaPorAnoMixin, ListView):
    model = FichaRodada
    queryset = FichaRodada.objects.prefetch_related("parametros")
    template_name = "rodadas/ficha_lista.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["ano_atual"] = timezone.localdate().year
        return ctx


class FichaAlternarAtivo(AdminRequeridoMixin, AlternarAtivoView):
    model = FichaRodada
    url_lista = reverse_lazy("rodadas:fichas")
    genero = "a"


class _FichaBase(AdminRequeridoMixin):
    model = FichaRodada
    form_class = FichaForm
    template_name = "rodadas/ficha_form.html"
    formsets = {"parametros": ParametroFormSet}
    mensagem_sucesso = "Ficha salva."

    def validar_juntos(self, form, formsets):
        nomes = list(formula.VARIAVEIS_FIXAS)
        for c in formsets["parametros"].codigos:
            nomes += [c, f"n_{c}"]
        erro = formula.validar(form.cleaned_data.get("formula"), nomes)
        if erro:
            form.add_error("formula", erro)
            return False
        return True

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["variaveis_fixas"] = formula.VARIAVEIS_FIXAS
        ctx["ano_atual"] = timezone.localdate().year
        return ctx

    def get_success_url(self):
        for i, p in enumerate(self.object.parametros.order_by("ordem", "id"), start=1):
            if p.ordem != i:
                p.ordem = i
                p.save(update_fields=["ordem"])
        return reverse("rodadas:ficha_editar", args=[self.object.pk])


class FichaCriar(_FichaBase, CriarComFormsets):
    pass


class FichaEditar(_FichaBase, EditarComFormsets):
    pass


class FichaDuplicar(AdminRequeridoMixin, View):
    def post(self, request, pk):
        original = get_object_or_404(FichaRodada, pk=pk)
        form = DuplicarFichaForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Informe um nome e um ano válidos para a cópia.")
            return redirect("rodadas:fichas")
        copia = original.duplicar(form.cleaned_data["nome"], form.cleaned_data.get("ano"))
        messages.success(request, f"Cópia “{copia.nome}” ({copia.ano}) criada com {copia.parametros.count()} parâmetro(s).")
        return redirect("rodadas:ficha_editar", copia.pk)


class FichaExcluir(AdminRequeridoMixin, DeleteView):
    model = FichaRodada
    template_name = "core/confirmar_exclusao.html"
    success_url = reverse_lazy("rodadas:fichas")

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, "Esta ficha já foi usada em algum evento e não pode ser excluída. Você pode inativá-la.")
            return redirect(self.success_url)
