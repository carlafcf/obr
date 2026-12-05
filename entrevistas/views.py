from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import DeleteView, ListView

from core.choices import NIVEL_CHOICES, Modalidade
from core.mixins import AdminRequeridoMixin
from core.views_formset import CriarComFormsets, EditarComFormsets

from .forms import DuplicarForm, FormularioEntrevistaForm, PerguntaFormSet
from .models import FormularioEntrevista


class FormularioLista(AdminRequeridoMixin, ListView):
    model = FormularioEntrevista
    template_name = "entrevistas/formulario_lista.html"

    def filtros(self):
        g = self.request.GET
        return {c: g.get(c, "").strip() for c in ("q", "ano", "modalidade", "nivel", "situacao")}

    def get_queryset(self):
        f = self.filtros()
        qs = FormularioEntrevista.objects.prefetch_related("perguntas").order_by("-ano", "modalidade", "nome")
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
            qs = [form for form in qs if form.vale_para(int(f["nivel"]))]
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filtros = self.filtros()
        ctx.update(
            filtros=filtros,
            filtrando=any(filtros.values()),
            total=FormularioEntrevista.objects.count(),
            anos=FormularioEntrevista.objects.order_by("-ano").values_list("ano", flat=True).distinct(),
            modalidades=Modalidade.choices,
            niveis=NIVEL_CHOICES,
        )
        return ctx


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
