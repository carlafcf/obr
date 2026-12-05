from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from eventos.mixins import ModalidadeMixin

from .forms import ConfirmarImportacaoForm, EquipeForm, ImportarForm
from .models import Equipe
from .planilha import ErroPlanilha, gerar_modelo, ler_planilha, nome_normalizado

CAMPOS_EQUIPE = ["nome", "escola", "cidade", "uf", "tecnico", "email", "integrantes"]


class EquipeLista(ModalidadeMixin, ListView):
    template_name = "equipes/equipe_lista.html"

    def get_queryset(self):
        return self.modalidade.equipes.all()


class _EquipeBase(ModalidadeMixin):
    model = Equipe
    form_class = EquipeForm
    template_name = "core/form_generico.html"

    def get_queryset(self):
        return self.modalidade.equipes.all()

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "modalidade": self.modalidade}

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["voltar_url"] = reverse("equipes:lista", args=[self.evento.pk, self.modalidade.pk])
        ctx["voltar_texto"] = f"Equipes · {self.modalidade}"
        return ctx

    def get_success_url(self):
        return reverse("equipes:lista", args=[self.evento.pk, self.modalidade.pk])


class EquipeCriar(_EquipeBase, CreateView):
    extra_context = {"titulo": "Nova equipe"}

    def form_valid(self, form):
        form.instance.modalidade_evento = self.modalidade
        messages.success(self.request, "Equipe cadastrada.")
        return super().form_valid(form)


class EquipeEditar(_EquipeBase, UpdateView):
    extra_context = {"titulo": "Editar equipe"}


class EquipeExcluir(_EquipeBase, DeleteView):
    template_name = "core/confirmar_exclusao.html"


class ModeloPlanilha(ModalidadeMixin, View):
    def get(self, request, *args, **kwargs):
        resposta = HttpResponse(
            gerar_modelo(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        nome = f"modelo_equipes_{self.modalidade.modalidade}_n{self.modalidade.nivel}.xlsx"
        resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        return resposta


def _chave_sessao(modalidade):
    return f"importacao_equipes_{modalidade.pk}"


def _analisar(modalidade, linhas):
    """Classifica as linhas da planilha em novas, existentes e em conflito com outra modalidade."""
    existentes = {nome_normalizado(e.nome): e for e in modalidade.equipes.all()}
    outras = {
        nome_normalizado(e.nome): e
        for e in Equipe.objects.filter(modalidade_evento__evento=modalidade.evento)
        .exclude(modalidade_evento=modalidade)
        .select_related("modalidade_evento")
    }
    novas, atualizar, conflitos = [], [], []
    for linha in linhas:
        chave = nome_normalizado(linha["nome"])
        if chave in outras:
            conflitos.append({**linha, "outra": str(outras[chave].modalidade_evento)})
        elif chave in existentes:
            atualizar.append({**linha, "pk": existentes[chave].pk})
        else:
            novas.append(linha)
    nomes_planilha = {nome_normalizado(l["nome"]) for l in linhas}
    ausentes = [e for k, e in existentes.items() if k not in nomes_planilha]
    return {"novas": novas, "atualizar": atualizar, "conflitos": conflitos, "ausentes": ausentes}


class ImportarEquipes(ModalidadeMixin, View):
    """Passo 1: upload e pré-visualização. Passo 2 (POST com 'confirmar'): grava."""

    template_name = "equipes/importar.html"

    def get(self, request, *args, **kwargs):
        request.session.pop(_chave_sessao(self.modalidade), None)
        return self._render(ImportarForm())

    def post(self, request, *args, **kwargs):
        if "confirmar" in request.POST:
            return self._confirmar()
        form = ImportarForm(request.POST, request.FILES)
        if not form.is_valid():
            return self._render(form)
        try:
            linhas, erros = ler_planilha(form.cleaned_data["arquivo"])
        except ErroPlanilha as exc:
            form.add_error("arquivo", str(exc))
            return self._render(form)
        request.session[_chave_sessao(self.modalidade)] = linhas
        return self._render(
            None,
            analise=_analisar(self.modalidade, linhas),
            erros=erros,
            confirmar_form=ConfirmarImportacaoForm(),
        )

    def _confirmar(self):
        linhas = self.request.session.get(_chave_sessao(self.modalidade))
        if linhas is None:
            messages.error(self.request, "A pré-visualização expirou. Envie a planilha novamente.")
            return redirect(self.request.path)
        opcoes = ConfirmarImportacaoForm(self.request.POST)
        opcoes.is_valid()
        analise = _analisar(self.modalidade, linhas)
        with transaction.atomic():
            for l in analise["novas"]:
                Equipe.objects.create(modalidade_evento=self.modalidade, **{c: l.get(c, "") for c in CAMPOS_EQUIPE})
            n_atualizadas = 0
            if opcoes.cleaned_data.get("atualizar_existentes"):
                for l in analise["atualizar"]:
                    Equipe.objects.filter(pk=l["pk"]).update(**{c: l.get(c, "") for c in CAMPOS_EQUIPE})
                    n_atualizadas += 1
            n_removidas = 0
            if opcoes.cleaned_data.get("remover_ausentes"):
                n_removidas = len(analise["ausentes"])
                Equipe.objects.filter(pk__in=[e.pk for e in analise["ausentes"]]).delete()
        self.request.session.pop(_chave_sessao(self.modalidade), None)
        resumo = f"{len(analise['novas'])} equipe(s) criada(s), {n_atualizadas} atualizada(s)"
        if n_removidas:
            resumo += f", {n_removidas} removida(s)"
        if analise["conflitos"]:
            resumo += f". {len(analise['conflitos'])} ignorada(s) por já estarem em outra modalidade"
        messages.success(self.request, resumo + ".")
        return redirect("equipes:lista", self.evento.pk, self.modalidade.pk)

    def _render(self, form, **extra):
        return render(
            self.request,
            self.template_name,
            {"evento": self.evento, "modalidade": self.modalidade, "form": form, **extra},
        )
