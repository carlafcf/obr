from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from eventos.models import Evento

from .forms import UsuarioCriarForm, UsuarioEditarForm
from .mixins import AdminRequeridoMixin
from .models import Usuario


@login_required
def inicio(request):
    usuario = request.user
    if usuario.eh_admin:
        eventos = Evento.objects.all()
    else:
        eventos = usuario.eventos_organizados.all()
    salas = usuario.salas_entrevista.select_related("modalidade_evento__evento")
    return render(request, "core/inicio.html", {"eventos": eventos, "salas": salas})


@login_required
def administracao(request):
    from entrevistas.models import FormularioEntrevista
    from pontuacao.models import RegraNotaFinal

    if not request.user.eh_admin:
        raise PermissionDenied
    return render(
        request,
        "core/administracao.html",
        {
            "n_usuarios": Usuario.objects.count(),
            "n_formularios": FormularioEntrevista.objects.count(),
            "n_regras": RegraNotaFinal.objects.count(),
            "n_eventos": Evento.objects.count(),
        },
    )


class UsuarioLista(AdminRequeridoMixin, ListView):
    model = Usuario
    template_name = "core/usuario_lista.html"
    paginate_by = 50

    def get_queryset(self):
        qs = super().get_queryset()
        papel = self.request.GET.get("papel")
        return qs.filter(papel=papel) if papel else qs


class UsuarioCriar(AdminRequeridoMixin, CreateView):
    model = Usuario
    form_class = UsuarioCriarForm
    template_name = "core/form_generico.html"
    success_url = reverse_lazy("core:usuarios")
    extra_context = {"titulo": "Novo usuário"}

    def form_valid(self, form):
        messages.success(self.request, "Usuário criado.")
        return super().form_valid(form)


class UsuarioEditar(AdminRequeridoMixin, UpdateView):
    model = Usuario
    form_class = UsuarioEditarForm
    template_name = "core/form_generico.html"
    success_url = reverse_lazy("core:usuarios")
    extra_context = {"titulo": "Editar usuário"}

    def form_valid(self, form):
        messages.success(self.request, "Usuário atualizado.")
        return super().form_valid(form)
