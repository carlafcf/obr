from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from .models import Evento, ModalidadeEvento


class EventoMixin(LoginRequiredMixin):
    """Carrega `self.evento` (kwarg `evento_pk`) e exige permissão de gestão."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.evento = get_object_or_404(Evento, pk=kwargs["evento_pk"])
        if not self.evento.pode_gerenciar(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["evento"] = self.evento
        return ctx


class ModalidadeMixin(EventoMixin):
    """Além do evento, carrega `self.modalidade` (kwarg `modalidade_pk`)."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            self.modalidade = get_object_or_404(
                ModalidadeEvento, pk=kwargs["modalidade_pk"], evento_id=kwargs["evento_pk"]
            )
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["modalidade"] = self.modalidade
        return ctx
