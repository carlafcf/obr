"""Cadastro aberto, pedidos de acesso e marcação de avaliadores."""
from django.contrib import messages
from django.contrib.auth import login
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import FormView

from .forms import CadastroForm, MarcarAvaliadoresForm
from .mixins import OrganizadorRequeridoMixin
from .models import Usuario


class Cadastro(FormView):
    template_name = "core/cadastro.html"
    form_class = CadastroForm

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("core:inicio")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        usuario = form.save()
        login(self.request, usuario, backend="django.contrib.auth.backends.ModelBackend")
        if usuario.pedido == Usuario.Pedido.ORGANIZADOR:
            aviso = "Seu pedido para ser organizador(a) foi enviado ao administrador."
        elif usuario.pedido == Usuario.Pedido.AVALIADOR:
            aviso = "Seu pedido para ser avaliador(a) foi enviado aos organizadores."
        else:
            aviso = "Quando um organizador liberar seu acesso, as funções aparecem aqui."
        messages.success(self.request, f"Conta criada! {aviso}")
        return redirect("core:inicio")


def _voltar(request, padrao):
    destino = request.POST.get("next", "")
    return destino if destino.startswith("/") and not destino.startswith("//") else padrao


class ResponderPedido(OrganizadorRequeridoMixin, View):
    """Aprova ou recusa um pedido de acesso.

    Pedido de organizador: só o administrador responde. Pedido de avaliador: qualquer organizador.
    """

    def post(self, request, pk, acao):
        usuario = get_object_or_404(Usuario, pk=pk)
        if not usuario.pedido:
            messages.info(request, f"{usuario} não tem pedido pendente.")
            return redirect(_voltar(request, reverse("core:inicio")))
        if usuario.pedido == Usuario.Pedido.ORGANIZADOR and not request.user.eh_admin:
            raise PermissionDenied
        tipo = usuario.get_pedido_display().lower()
        if acao == "aprovar":
            if usuario.pedido == Usuario.Pedido.ORGANIZADOR:
                usuario.definir_papel(Usuario.Papel.ORGANIZADOR)
            else:
                usuario.marcar_avaliador(request.user)
            messages.success(request, f"Pedido de {usuario} aprovado.")
        else:
            usuario.pedido = ""
            usuario.save(update_fields=["pedido"])
            messages.success(request, f"Pedido de {usuario} para {tipo} recusado.")
        padrao = reverse("core:usuarios") if request.user.eh_admin else reverse("core:avaliadores")
        return redirect(_voltar(request, padrao))


class Avaliadores(OrganizadorRequeridoMixin, View):
    """Organizadores marcam quem pode ser colocado nas salas de entrevista."""

    template_name = "core/avaliadores.html"

    def get(self, request, form=None):
        q = request.GET.get("q", "").strip()
        avaliadores = Usuario.objects.filter(avaliador=True).select_related("avaliador_marcado_por")
        if q:
            from django.db.models import Q

            avaliadores = avaliadores.filter(
                Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) | Q(email__icontains=q)
            )
        return render(request, self.template_name, {
            "avaliadores": avaliadores,
            "pedidos": Usuario.objects.filter(pedido=Usuario.Pedido.AVALIADOR, avaliador=False, is_active=True)
            .order_by("pedido_em"),
            "form": form or MarcarAvaliadoresForm(),
            "q": q,
            "total": Usuario.objects.filter(avaliador=True).count(),
        })

    def post(self, request):
        form = MarcarAvaliadoresForm(request.POST)
        if not form.is_valid():
            return self.get(request, form=form)
        for usuario in form.cleaned_data["usuarios"]:
            usuario.marcar_avaliador(request.user)
        n = len(form.cleaned_data["usuarios"])
        messages.success(request, f"{n} pessoa{'s' if n > 1 else ''} marcada{'s' if n > 1 else ''} como avaliador(a).")
        return redirect("core:avaliadores")


class RemoverAvaliador(OrganizadorRequeridoMixin, View):
    def post(self, request, pk):
        usuario = get_object_or_404(Usuario, pk=pk)
        usuario.desmarcar_avaliador()
        messages.success(request, f"{usuario} não é mais avaliador(a). Quem já está em salas continua nelas até ser retirado.")
        return redirect(_voltar(request, reverse("core:avaliadores")))
