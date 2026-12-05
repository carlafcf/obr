from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import DeleteView, ListView

from core.mixins import AdminRequeridoMixin
from core.views_formset import CriarComFormsets, EditarComFormsets

from .forms import FormularioEntrevistaForm, PerguntaFormSet
from .models import FormularioEntrevista


class FormularioLista(AdminRequeridoMixin, ListView):
    model = FormularioEntrevista
    template_name = "entrevistas/formulario_lista.html"

    def get_queryset(self):
        return super().get_queryset().prefetch_related("perguntas")


class _FormularioBase(AdminRequeridoMixin):
    model = FormularioEntrevista
    form_class = FormularioEntrevistaForm
    template_name = "entrevistas/formulario_form.html"
    formsets = {"perguntas": PerguntaFormSet}
    success_url = reverse_lazy("entrevistas:lista")
    mensagem_sucesso = "Formulário salvo."


class FormularioCriar(_FormularioBase, CriarComFormsets):
    pass


class FormularioEditar(_FormularioBase, EditarComFormsets):
    pass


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
