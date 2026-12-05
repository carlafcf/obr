from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import DeleteView, ListView

from core.mixins import AdminRequeridoMixin
from core.views_formset import CriarComFormsets, EditarComFormsets

from .forms import ComponenteFormSet, DesempateFormSet, RegraForm
from .models import RegraNotaFinal


class RegraLista(AdminRequeridoMixin, ListView):
    model = RegraNotaFinal
    template_name = "pontuacao/regra_lista.html"

    def get_queryset(self):
        return super().get_queryset().prefetch_related("componentes", "desempates")


class _RegraBase(AdminRequeridoMixin):
    model = RegraNotaFinal
    form_class = RegraForm
    template_name = "pontuacao/regra_form.html"
    formsets = {"componentes": ComponenteFormSet, "desempates": DesempateFormSet}
    success_url = reverse_lazy("pontuacao:lista")
    mensagem_sucesso = "Regra salva."


class RegraCriar(_RegraBase, CriarComFormsets):
    pass


class RegraEditar(_RegraBase, EditarComFormsets):
    pass


class RegraExcluir(AdminRequeridoMixin, DeleteView):
    model = RegraNotaFinal
    template_name = "core/confirmar_exclusao.html"
    success_url = reverse_lazy("pontuacao:lista")

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, "Esta regra está em uso por algum evento e não pode ser excluída.")
            return redirect(self.success_url)
