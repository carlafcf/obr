from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import DeleteView, ListView

from core.mixins import AdminRequeridoMixin
from core.views_formset import CriarComFormsets, EditarComFormsets
from core.views_lista import AlternarAtivoView, ListaPorAnoMixin

from .forms import DuplicarForm, FormularioEntrevistaForm, PerguntaFormSet
from .models import FormularioEntrevista


class FormularioLista(AdminRequeridoMixin, ListaPorAnoMixin, ListView):
    model = FormularioEntrevista
    queryset = FormularioEntrevista.objects.prefetch_related("perguntas")
    template_name = "entrevistas/formulario_lista.html"


class FormularioAlternarAtivo(AdminRequeridoMixin, AlternarAtivoView):
    model = FormularioEntrevista
    url_lista = reverse_lazy("entrevistas:lista")


class _FormularioBase(AdminRequeridoMixin):
    model = FormularioEntrevista
    form_class = FormularioEntrevistaForm
    template_name = "entrevistas/formulario_form.html"
    formsets = {"perguntas": PerguntaFormSet}
    mensagem_sucesso = "Formulário salvo."

    def get_success_url(self):
        # Renumera as perguntas 1, 2, 3... na ordem escolhida.
        for i, p in enumerate(self.object.perguntas.order_by("ordem", "id"), start=1):
            if p.ordem != i:
                p.ordem = i
                p.save(update_fields=["ordem"])
        return reverse("entrevistas:editar", args=[self.object.pk])


class FormularioCriar(_FormularioBase, CriarComFormsets):
    pass


class FormularioEditar(_FormularioBase, EditarComFormsets):
    pass


class FormularioDuplicar(AdminRequeridoMixin, View):
    def post(self, request, pk):
        original = get_object_or_404(FormularioEntrevista, pk=pk)
        form = DuplicarForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Informe um nome para a cópia.")
            return redirect("entrevistas:lista")
        copia = original.duplicar(form.cleaned_data["nome"])
        messages.success(request, f"Cópia “{copia.nome}” criada com {copia.perguntas.count()} pergunta(s).")
        return redirect("entrevistas:editar", copia.pk)


class FormularioExcluir(AdminRequeridoMixin, DeleteView):
    model = FormularioEntrevista
    template_name = "core/confirmar_exclusao.html"
    success_url = reverse_lazy("entrevistas:lista")

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, "Este formulário está em uso por algum evento e não pode ser excluído.")
            return redirect(self.success_url)
