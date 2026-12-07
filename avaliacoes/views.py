from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import TemplateView
from django.views import View

from equipes.models import Equipe
from eventos.mixins import ModalidadeMixin
from seguranca import servico as seguranca
from seguranca.models import Atividade
from eventos.models import SalaEntrevista

from . import formulario as motor
from .exportar import exportar_xlsx
from .models import Avaliacao, Resposta
from .resultados import consolidar, equipes_da_sala, progresso_salas, resumo, tabela_respostas


def _salas_do_usuario(usuario):
    return (
        SalaEntrevista.objects.filter(avaliadores=usuario)
        .select_related("modalidade_evento__evento", "modalidade_evento__formulario")
        .order_by("-modalidade_evento__data", "modalidade_evento__hora_inicio", "nome")
    )


def _progresso(sala, usuario):
    equipes = equipes_da_sala(sala)
    minhas = {
        a.equipe_id: a
        for a in Avaliacao.objects.filter(avaliador=usuario, tipo=Avaliacao.Tipo.ENTREVISTA,
                                          equipe__in=[e for e, _ in equipes])
    }
    itens = [{"equipe": e, "slot": s, "avaliacao": minhas.get(e.pk)} for e, s in equipes]
    enviadas = sum(1 for i in itens if i["avaliacao"] and i["avaliacao"].enviada)
    return itens, enviadas


class MinhasSalas(LoginRequiredMixin, TemplateView):
    template_name = "avaliacoes/minhas_salas.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        salas = []
        for sala in _salas_do_usuario(self.request.user):
            itens, enviadas = _progresso(sala, self.request.user)
            total = len(itens)
            salas.append({"sala": sala, "total": total, "enviadas": enviadas,
                          "pct": round(enviadas / total * 100) if total else 0})
        ctx["salas"] = salas
        from rodadas.views import arenas_do_usuario
        ctx["arenas"] = arenas_do_usuario(self.request.user)
        eventos = {s["sala"].modalidade_evento.evento for s in salas}
        eventos |= {a["arena"].modalidade_evento.evento for a in ctx["arenas"]}
        ctx["liberacoes"] = seguranca.situacao_eventos(self.request, sorted(eventos, key=lambda e: e.data_inicio))
        return ctx


class SalaMixin(LoginRequiredMixin):
    """Carrega a sala; acesso para avaliadores da sala e para quem gerencia o evento."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.sala = get_object_or_404(
            SalaEntrevista.objects.select_related("modalidade_evento__evento", "modalidade_evento__formulario"),
            pk=kwargs["sala_pk"],
        )
        self.modalidade = self.sala.modalidade_evento
        self.evento = self.modalidade.evento
        self.eh_avaliador = self.sala.avaliadores.filter(pk=request.user.pk).exists()
        if not (self.eh_avaliador or self.evento.pode_gerenciar(request.user)):
            raise PermissionDenied
        if seguranca.precisa_liberar(request, self.evento):
            return seguranca.redirecionar_liberacao(request, self.evento)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(sala=self.sala, modalidade=self.modalidade, evento=self.evento, eh_avaliador=self.eh_avaliador)
        return ctx


class SalaEquipes(SalaMixin, TemplateView):
    template_name = "avaliacoes/sala.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        itens, enviadas = _progresso(self.sala, self.request.user)
        proxima = next((i for i in itens if not (i["avaliacao"] and i["avaliacao"].enviada)), None)
        ctx.update(itens=itens, enviadas=enviadas, total=len(itens), proxima=proxima,
                   pct=round(enviadas / len(itens) * 100) if itens else 0,
                   tem_cronograma=any(i["slot"] for i in itens),
                   formulario=self.modalidade.formulario)
        return ctx


class Avaliar(SalaMixin, TemplateView):
    template_name = "avaliacoes/avaliar.html"

    def _preparar(self):
        self.equipe = get_object_or_404(Equipe, pk=self.kwargs["equipe_pk"], modalidade_evento=self.modalidade)
        self.formulario_entrevista = self.modalidade.formulario
        self.avaliacao = (
            Avaliacao.objects.filter(tipo=Avaliacao.Tipo.ENTREVISTA, equipe=self.equipe, avaliador=self.request.user)
            .prefetch_related("respostas").first()
        )
        formulario = self.avaliacao.formulario if self.avaliacao else self.formulario_entrevista
        self.formulario_usado = formulario
        self.perguntas = list(formulario.perguntas.all()) if formulario else []

    def get(self, request, *args, **kwargs):
        self._preparar()
        if not self.eh_avaliador:
            messages.info(request, "Só os avaliadores da sala podem responder. Veja os resultados no painel.")
            return redirect("avaliacoes:sala", self.sala.pk)
        if not self.formulario_usado:
            messages.warning(request, "Esta modalidade ainda não tem formulário de entrevista definido.")
            return redirect("avaliacoes:sala", self.sala.pk)
        form = motor.RespostasForm(initial=motor.inicial(self.avaliacao), perguntas=self.perguntas)
        return self.render_to_response(self.get_context_data(form=form))

    def post(self, request, *args, **kwargs):
        self._preparar()
        if not self.eh_avaliador or not self.formulario_usado:
            raise PermissionDenied
        bloqueio = seguranca.fora_da_janela(request, self.modalidade)
        if bloqueio:
            messages.error(request, bloqueio)
            seguranca.registrar(request, Atividade.Tipo.BLOQUEIO, f"Entrevista de {self.equipe} fora do horário",
                                evento=self.evento)
            return redirect("avaliacoes:avaliar", self.sala.pk, self.equipe.pk)
        enviar = "enviar" in request.POST
        form = motor.RespostasForm(request.POST, perguntas=self.perguntas, exigir=enviar)
        if not form.is_valid():
            messages.error(request, "Confira as perguntas destacadas." if enviar else "Há respostas inválidas.")
            return self.render_to_response(self.get_context_data(form=form, tentou_enviar=enviar))
        avaliacao = self.avaliacao or Avaliacao(
            tipo=Avaliacao.Tipo.ENTREVISTA, equipe=self.equipe, avaliador=request.user,
            formulario=self.formulario_usado,
        )
        avaliacao.sala = self.sala
        ja_enviada = avaliacao.pk and avaliacao.enviada
        motor.salvar(avaliacao, form, enviar=enviar or ja_enviada)
        if enviar or ja_enviada:
            seguranca.registrar_nota(
                request, self.modalidade,
                f"Entrevista · {self.equipe} ({self.sala}): {avaliacao.total:g} pts"
                + (" — alterada depois de enviada" if ja_enviada else ""), alteracao=bool(ja_enviada))
        if enviar:
            messages.success(request, f"Avaliação de {self.equipe} enviada ({avaliacao.total:g} pts).")
            itens, _ = _progresso(self.sala, request.user)
            proxima = next((i for i in itens if not (i["avaliacao"] and i["avaliacao"].enviada)), None)
            if proxima:
                return redirect("avaliacoes:avaliar", self.sala.pk, proxima["equipe"].pk)
            messages.success(request, "Você terminou todas as equipes desta sala. 🎉")
            return redirect("avaliacoes:sala", self.sala.pk)
        messages.success(request, "Alterações salvas." if ja_enviada else "Rascunho salvo.")
        return redirect("avaliacoes:avaliar", self.sala.pk, self.equipe.pk)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        itens, enviadas = _progresso(self.sala, self.request.user)
        pos = next((i for i, it in enumerate(itens) if it["equipe"].pk == self.equipe.pk), None)
        ctx.update(
            equipe=self.equipe, avaliacao=self.avaliacao, formulario=self.formulario_usado,
            anterior=itens[pos - 1]["equipe"] if pos else None,
            seguinte=itens[pos + 1]["equipe"] if pos is not None and pos + 1 < len(itens) else None,
            posicao=(pos + 1) if pos is not None else None, total=len(itens), enviadas=enviadas,
            slot=itens[pos]["slot"] if pos is not None else None,
            maximo=sum(p.pontuacao_maxima for p in self.perguntas),
            formulario_mudou=bool(self.avaliacao and self.formulario_entrevista
                                  and self.avaliacao.formulario_id != self.formulario_entrevista.pk),
        )
        return ctx


# ----------------------------------------------------------------- organizador


class Resultados(ModalidadeMixin, TemplateView):
    template_name = "avaliacoes/resultados.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        linhas = consolidar(self.modalidade)
        sala = self.request.GET.get("sala", "")
        situacao = self.request.GET.get("situacao", "")
        q = self.request.GET.get("q", "").strip().lower()
        filtradas = [
            l for l in linhas
            if (not sala or (l.sala and str(l.sala.pk) == sala))
            and (not q or q in l.equipe.nome.lower() or q in (l.equipe.escola or "").lower())
            and (not situacao
                 or (situacao == "divergente" and l.divergente)
                 or (situacao == "pendente" and l.status in ("pendente", "rascunho", "parcial"))
                 or situacao == l.status)
        ]
        ordem = self.request.GET.get("ordem", "")
        if ordem == "nota":
            filtradas.sort(key=lambda l: (l.media is None, -(l.media or 0)))
        ctx.update(
            linhas=filtradas, resumo=resumo(linhas), salas=progresso_salas(self.modalidade, linhas),
            filtro={"sala": sala, "situacao": situacao, "q": self.request.GET.get("q", ""), "ordem": ordem},
            filtrando=bool(sala or situacao or q),
            formulario=self.modalidade.formulario,
            atualizar=self.request.GET.get("auto") == "1",
        )
        return ctx


class ResultadoEquipe(ModalidadeMixin, TemplateView):
    template_name = "avaliacoes/resultado_equipe.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        equipe = get_object_or_404(Equipe, pk=self.kwargs["equipe_pk"], modalidade_evento=self.modalidade)
        linha = next(l for l in consolidar(self.modalidade) if l.equipe.pk == equipe.pk)
        avaliacoes = list(
            Avaliacao.objects.filter(equipe=equipe, tipo=Avaliacao.Tipo.ENTREVISTA)
            .select_related("avaliador")
            .prefetch_related(Prefetch("respostas", queryset=Resposta.objects.order_by("ordem", "id")))
            .order_by("-status", "avaliador__first_name")
        )
        ctx.update(equipe=equipe, linha=linha, avaliacoes=avaliacoes, perguntas=tabela_respostas(avaliacoes))
        return ctx


class ExportarResultados(ModalidadeMixin, View):
    def get(self, request, *args, **kwargs):
        m = self.modalidade
        resposta = HttpResponse(
            exportar_xlsx(m), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        resposta["Content-Disposition"] = f'attachment; filename="entrevistas_{m.modalidade}_n{m.nivel}.xlsx"'
        return resposta


class ReabrirAvaliacao(ModalidadeMixin, View):
    """O organizador devolve uma avaliação enviada para rascunho (o avaliador pode corrigir)."""

    def post(self, request, *args, **kwargs):
        a = get_object_or_404(Avaliacao, pk=kwargs["pk"], equipe__modalidade_evento=self.modalidade)
        a.status, a.enviada_em = Avaliacao.Status.RASCUNHO, None
        a.save(update_fields=["status", "enviada_em", "atualizada_em"])
        seguranca.registrar(request, Atividade.Tipo.ALTERACAO,
                            f"Reabriu a entrevista de {a.equipe} avaliada por {a.avaliador}", evento=self.evento)
        messages.success(request, f"A avaliação de {a.avaliador} voltou para rascunho.")
        return redirect("avaliacoes:resultado_equipe", self.evento.pk, self.modalidade.pk, a.equipe_id)
