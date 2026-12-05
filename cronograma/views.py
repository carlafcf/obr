from collections import OrderedDict

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView, UpdateView
from django.views import View

from eventos.mixins import EventoMixin, ModalidadeMixin

from .exportar import exportar_xlsx
from .forms import SlotForm
from .gerador import gerar_cronograma, validar
from .models import Slot


def _grade(slots, recursos, attr):
    """Monta linhas {hora: [slot ou None por recurso]} para exibir em tabela."""
    linhas = OrderedDict()
    indice = {r.pk: i for i, r in enumerate(recursos)}
    for s in sorted(slots, key=lambda s: s.inicio):
        hora = timezone.localtime(s.inicio).strftime("%H:%M")
        linha = linhas.setdefault(hora, [None] * len(recursos))
        recurso_id = getattr(s, attr + "_id")
        if recurso_id in indice:
            linha[indice[recurso_id]] = s
    return linhas


class CronogramaModalidade(ModalidadeMixin, TemplateView):
    template_name = "cronograma/modalidade.html"

    def post(self, request, *args, **kwargs):
        plano = gerar_cronograma(self.modalidade)
        if plano.avisos:
            for aviso in plano.avisos:
                messages.warning(request, aviso)
        messages.success(
            request,
            f"Cronograma gerado: {len(plano.rodadas)} {self.modalidade.nome_rodada.lower()}(s) e "
            f"{len(plano.entrevistas)} entrevista(s).",
        )
        return redirect(request.path)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        m = self.modalidade
        slots = list(m.slots.select_related("equipe", "arena", "sala"))
        arenas, salas = list(m.arenas.all()), list(m.salas.prefetch_related("avaliadores"))
        por_equipe = OrderedDict((e, []) for e in m.equipes.all())
        for s in sorted(slots, key=lambda s: s.inicio):
            por_equipe.setdefault(s.equipe, []).append(s)
        ctx.update(
            arenas=arenas,
            salas=salas,
            grade_rodadas=_grade([s for s in slots if s.tipo == "rodada"], arenas, "arena"),
            grade_entrevistas=_grade([s for s in slots if s.tipo == "entrevista"], salas, "sala"),
            por_equipe=por_equipe,
            tem_slots=bool(slots),
            problemas=validar(m) if slots else [],
        )
        return ctx


class CronogramaExportar(ModalidadeMixin, View):
    def get(self, request, *args, **kwargs):
        m = self.modalidade
        resposta = HttpResponse(
            exportar_xlsx(m), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        resposta["Content-Disposition"] = f'attachment; filename="cronograma_{m.modalidade}_n{m.nivel}.xlsx"'
        return resposta


class SlotEditar(ModalidadeMixin, UpdateView):
    model = Slot
    form_class = SlotForm
    template_name = "core/form_generico.html"

    def get_queryset(self):
        return self.modalidade.slots.all()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["titulo"] = f"Ajustar horário – {self.object.equipe} ({self.object.descricao})"
        ctx["voltar_url"] = reverse("cronograma:modalidade", args=[self.evento.pk, self.modalidade.pk])
        ctx["voltar_texto"] = f"Cronograma · {self.modalidade}"
        return ctx

    def get_success_url(self):
        messages.success(self.request, "Horário ajustado. Verifique os alertas de conflito, se houver.")
        return reverse("cronograma:modalidade", args=[self.evento.pk, self.modalidade.pk])


class CronogramaEvento(EventoMixin, TemplateView):
    """Visão consolidada por dia, com todas as modalidades do evento."""

    template_name = "cronograma/evento.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        slots = (
            Slot.objects.filter(modalidade_evento__evento=self.evento)
            .select_related("equipe", "arena", "sala", "modalidade_evento")
            .order_by("inicio", "modalidade_evento__modalidade", "modalidade_evento__nivel")
        )
        dias = OrderedDict()
        for s in slots:
            dias.setdefault(timezone.localtime(s.inicio).date(), []).append(s)
        ctx["dias"] = dias
        return ctx
