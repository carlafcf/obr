from django.contrib import messages
from django.db.models import ProtectedError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import DeleteView, ListView

from core.mixins import AdminRequeridoMixin
from core.views_formset import CriarComFormsets, EditarComFormsets
from core.views_lista import AlternarAtivoView, ListaPorAnoMixin
from entrevistas.forms import DuplicarForm

from .forms import ComponenteFormSet, DesempateFormSet, RegraForm, TipoDesempateForm
from .models import RegraNotaFinal


class RegraLista(AdminRequeridoMixin, ListaPorAnoMixin, ListView):
    model = RegraNotaFinal
    queryset = RegraNotaFinal.objects.prefetch_related("componentes", "desempates__tipo")
    template_name = "pontuacao/regra_lista.html"


class _RegraBase(AdminRequeridoMixin):
    model = RegraNotaFinal
    form_class = RegraForm
    template_name = "pontuacao/regra_form.html"
    formsets = {"componentes": ComponenteFormSet, "desempates": DesempateFormSet}
    mensagem_sucesso = "Regra salva."

    def get_success_url(self):
        # Renumera componentes e critérios 1, 2, 3... na ordem escolhida.
        for itens in (self.object.componentes, self.object.desempates):
            for i, item in enumerate(itens.order_by("ordem", "id"), start=1):
                if item.ordem != i:
                    item.ordem = i
                    item.save(update_fields=["ordem"])
        return reverse("pontuacao:editar", args=[self.object.pk])


class RegraCriar(_RegraBase, CriarComFormsets):
    pass


class RegraEditar(_RegraBase, EditarComFormsets):
    pass


class RegraDuplicar(AdminRequeridoMixin, View):
    def post(self, request, pk):
        original = get_object_or_404(RegraNotaFinal, pk=pk)
        form = DuplicarForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Informe um nome para a cópia.")
            return redirect("pontuacao:lista")
        copia = original.duplicar(form.cleaned_data["nome"])
        messages.success(request, f"Cópia “{copia.nome}” criada.")
        return redirect("pontuacao:editar", copia.pk)


class RegraAlternarAtivo(AdminRequeridoMixin, AlternarAtivoView):
    model = RegraNotaFinal
    url_lista = reverse_lazy("pontuacao:lista")
    genero = "a"


class TipoDesempateCriar(AdminRequeridoMixin, View):
    """Cria um tipo de critério de desempate (chamado pelo editor da regra) e devolve JSON."""

    def post(self, request):
        form = TipoDesempateForm(request.POST)
        if not form.is_valid():
            erros = [e for lista in form.errors.values() for e in lista]
            return JsonResponse({"erro": " ".join(erros)}, status=400)
        tipo = form.save()
        return JsonResponse({"id": tipo.pk, "nome": tipo.nome, "modalidades": tipo.modalidades})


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
