from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.cache import cache_control
from django.urls import reverse
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from core.mixins import OrganizadorRequeridoMixin
from core.views_formset import CriarComFormsets, EditarComFormsets

from .forms import ArenaFormSet, EventoForm, ModalidadeEventoForm, SalaFormSet
from .mixins import EventoMixin
from .models import Evento, ModalidadeEvento
from .municipios import cidades


class EventoLista(OrganizadorRequeridoMixin, ListView):
    model = Evento
    template_name = "eventos/evento_lista.html"

    def get_queryset(self):
        u = self.request.user
        qs = Evento.objects.all() if u.eh_admin else u.eventos_organizados.all()
        return qs.prefetch_related("modalidades")


class EventoCriar(OrganizadorRequeridoMixin, CreateView):
    model = Evento
    form_class = EventoForm
    template_name = "eventos/evento_form.html"

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "usuario": self.request.user}

    def form_valid(self, form):
        resposta = super().form_valid(form)
        self.object.organizadores.add(self.request.user)
        messages.success(self.request, "Evento criado. Agora cadastre as modalidades.")
        return resposta

    def get_success_url(self):
        return reverse("eventos:detalhe", args=[self.object.pk])


class _EventoDoUsuario(EventoMixin):
    """Para views de Evento com `pk`: reaproveita a checagem de permissão."""

    model = Evento
    pk_url_kwarg = "evento_pk"

    def get_object(self, queryset=None):
        return self.evento


class EventoDetalhe(_EventoDoUsuario, DetailView):
    template_name = "eventos/evento_detalhe.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["dias"] = self.evento.modalidades_por_dia()
        return ctx


class EventoEditar(_EventoDoUsuario, UpdateView):
    form_class = EventoForm
    template_name = "eventos/evento_form.html"

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "usuario": self.request.user}

    def get_success_url(self):
        messages.success(self.request, "Evento atualizado.")
        return reverse("eventos:detalhe", args=[self.evento.pk])


class EventoExcluir(_EventoDoUsuario, DeleteView):
    template_name = "core/confirmar_exclusao.html"

    def get_success_url(self):
        messages.success(self.request, "Evento excluído.")
        return reverse("eventos:lista")


# ---------------------------------------------------------------- Modalidades


class _ModalidadeBase(EventoMixin):
    model = ModalidadeEvento
    form_class = ModalidadeEventoForm
    template_name = "eventos/modalidade_form.html"
    formsets = {"arenas": ArenaFormSet, "salas": SalaFormSet}
    pk_url_kwarg = "modalidade_pk"
    mensagem_sucesso = "Modalidade salva."

    def get_queryset(self):
        return self.evento.modalidades.all()

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "evento": self.evento}

    def get_success_url(self):
        return reverse("eventos:detalhe", args=[self.evento.pk])


class ModalidadeCriar(_ModalidadeBase, CriarComFormsets):
    pass


class ModalidadeEditar(_ModalidadeBase, EditarComFormsets):
    pass


class ModalidadeExcluir(EventoMixin, DeleteView):
    model = ModalidadeEvento
    pk_url_kwarg = "modalidade_pk"
    template_name = "core/confirmar_exclusao.html"

    def get_queryset(self):
        return self.evento.modalidades.all()

    def get_success_url(self):
        messages.success(self.request, "Modalidade excluída.")
        return reverse("eventos:detalhe", args=[self.evento.pk])


@login_required
@cache_control(max_age=86400, private=True)
def municipios(request):
    """Lista de cidades de uma UF, usada pelo select de cidade."""
    return JsonResponse({"cidades": cidades(request.GET.get("uf", "").upper())})
