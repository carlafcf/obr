import json

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from equipes.models import Equipe
from eventos.mixins import ModalidadeMixin
from seguranca import servico as seguranca
from seguranca.models import Atividade
from eventos.models import Arena

from . import servico
from .exportar import exportar_xlsx
from .models import RegistroRodada


def _num(d):
    return f"{d.normalize():f}".replace(".", ",")


def _dados_ficha(parametros, qtds):
    """Estrutura usada pelo template e pelo JS da ficha."""
    return [{"p": p, "qtd": qtds.get(p.pk, 0)} for p in parametros]


def _json_parametros(parametros):
    return json.dumps([
        {"id": p.pk, "codigo": p.codigo, "nome": p.nome, "tipo": p.tipo, "pontos": float(p.pontos),
         "maximo": p.maximo} for p in parametros
    ])


class ArenaMixin(LoginRequiredMixin):
    """Carrega a arena; acesso para os juízes da arena e para quem gerencia o evento."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.arena = get_object_or_404(
            Arena.objects.select_related("modalidade_evento__evento", "modalidade_evento__ficha_rodada"),
            pk=kwargs["arena_pk"],
        )
        self.modalidade = self.arena.modalidade_evento
        self.evento = self.modalidade.evento
        self.eh_juiz = self.arena.juizes.filter(pk=request.user.pk).exists()
        self.eh_gestor = self.evento.pode_gerenciar(request.user)
        if not (self.eh_juiz or self.eh_gestor):
            raise PermissionDenied
        if seguranca.precisa_liberar(request, self.evento):
            return seguranca.redirecionar_liberacao(request, self.evento)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(arena=self.arena, modalidade=self.modalidade, evento=self.evento,
                   eh_juiz=self.eh_juiz, eh_gestor=self.eh_gestor)
        return ctx


def arenas_do_usuario(usuario):
    """Arenas em que a pessoa é juiz(a), com o progresso de rodadas pontuadas."""
    arenas = (Arena.objects.filter(juizes=usuario)
              .select_related("modalidade_evento__evento", "modalidade_evento__ficha_rodada")
              .order_by("-modalidade_evento__data", "modalidade_evento__hora_inicio", "nome"))
    itens = []
    for a in arenas:
        lista = _itens_arena(a)
        feitas = sum(1 for i in lista if i["registro"])
        itens.append({"arena": a, "total": len(lista), "feitas": feitas,
                      "pct": round(feitas / len(lista) * 100) if lista else 0})
    return itens


def _itens_arena(arena):
    itens = servico.rodadas_da_arena(arena)
    feitos = {
        (r.equipe_id, r.numero): r
        for r in RegistroRodada.objects.filter(equipe__modalidade_evento=arena.modalidade_evento)
    }
    for i in itens:
        i["registro"] = feitos.get((i["equipe"].pk, i["numero"]))
    return itens


class ArenaRodadas(ArenaMixin, TemplateView):
    template_name = "rodadas/arena.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        itens = _itens_arena(self.arena)
        feitas = sum(1 for i in itens if i["registro"])
        proxima = next((i for i in itens if not i["registro"]), None)
        ctx.update(itens=itens, feitas=feitas, total=len(itens), proxima=proxima,
                   pct=round(feitas / len(itens) * 100) if itens else 0,
                   tem_cronograma=any(i["slot"] for i in itens), ficha=self.modalidade.ficha_rodada,
                   equipes=self.modalidade.equipes.all(), rodadas=range(1, self.modalidade.num_rodadas + 1))
        return ctx

    def post(self, request, *args, **kwargs):
        """Atalho "outra equipe": escolher equipe e rodada fora da ordem."""
        try:
            equipe = int(request.POST["equipe"])
            numero = int(request.POST["numero"])
        except (KeyError, ValueError):
            messages.error(request, "Escolha a equipe e a rodada.")
            return redirect("rodadas:arena", self.arena.pk)
        return redirect("rodadas:pontuar", self.arena.pk, equipe, numero)


class _FichaBase(TemplateView):
    """Partes comuns da tela de pontuação (juiz) e da edição (organizador)."""

    template_name = "rodadas/pontuar.html"

    def contexto_ficha(self, ficha, parametros, qtds, tempo, observacoes, erros=()):
        return {
            "ficha": ficha, "itens_ficha": _dados_ficha(parametros, qtds), "tempo": tempo,
            "observacoes": observacoes, "erros": list(erros), "parametros_json": _json_parametros(parametros),
        }

    def ler_post(self, parametros):
        qtds, erros = servico.ler_quantidades(self.request.POST, parametros)
        if not 1 <= self.numero <= self.modalidade.num_rodadas:
            erros.append("Rodada inválida.")
        return qtds, servico.ler_tempo(self.request.POST), self.request.POST.get("observacoes", "").strip(), erros


class Pontuar(ArenaMixin, _FichaBase):
    def preparar(self):
        self.equipe = get_object_or_404(Equipe, pk=self.kwargs["equipe_pk"], modalidade_evento=self.modalidade)
        self.numero = self.kwargs["numero"]
        self.registro = (
            RegistroRodada.objects.filter(equipe=self.equipe, numero=self.numero)
            .select_related("ficha", "juiz", "arena", "alterado_por").prefetch_related("itens").first()
        )
        self.ficha = self.modalidade.ficha_rodada

    def get(self, request, *args, **kwargs):
        self.preparar()
        if self.registro:
            if self.eh_gestor:
                return redirect("rodadas:detalhe", self.evento.pk, self.modalidade.pk, self.registro.pk)
            # O juiz vê como a nota foi calculada, mas não altera.
            return self.render_to_response(self.get_context_data(somente_leitura=True))
        if not self.ficha:
            messages.warning(request, "Esta modalidade ainda não tem ficha de rodada. Avise o organizador.")
            return redirect("rodadas:arena", self.arena.pk)
        if not 1 <= self.numero <= self.modalidade.num_rodadas:
            raise PermissionDenied
        parametros = list(self.ficha.parametros.all())
        ctx = self.get_context_data(**self.contexto_ficha(self.ficha, parametros, {}, 0, ""))
        return self.render_to_response(ctx)

    def post(self, request, *args, **kwargs):
        self.preparar()
        if self.registro:
            messages.error(request, "Esta rodada já foi salva. Só o organizador do evento pode alterar.")
            return redirect("rodadas:pontuar", self.arena.pk, self.equipe.pk, self.numero)
        if not self.ficha:
            raise PermissionDenied
        bloqueio = seguranca.fora_da_janela(request, self.modalidade)
        if bloqueio:
            messages.error(request, bloqueio)
            seguranca.registrar(request, Atividade.Tipo.BLOQUEIO,
                                f"Rodada {self.numero} de {self.equipe} fora do horário", evento=self.evento)
            return redirect("rodadas:arena", self.arena.pk)
        parametros = list(self.ficha.parametros.all())
        qtds, tempo, obs, erros = self.ler_post(parametros)
        if erros:
            ctx = self.get_context_data(**self.contexto_ficha(self.ficha, parametros, qtds, tempo, obs, erros))
            return self.render_to_response(ctx)
        registro = RegistroRodada(equipe=self.equipe, numero=self.numero, arena=self.arena, juiz=request.user,
                                  ficha=self.ficha)
        servico.salvar(registro, parametros, qtds, tempo, obs)
        seguranca.registrar_nota(request, self.modalidade,
                                 f"Rodada {self.numero} · {self.equipe} ({self.arena}): {_num(registro.pontos)} pts")
        messages.success(request, f"{self.equipe} · rodada {self.numero}: {_num(registro.pontos)} pontos salvos.")
        return redirect(reverse("rodadas:pontuar", args=[self.arena.pk, self.equipe.pk, self.numero]) + "?salvo=1")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        itens = _itens_arena(self.arena)
        pos = next((i for i, it in enumerate(itens) if it["equipe"].pk == self.equipe.pk and it["numero"] == self.numero), None)
        proxima = next((i for i in itens if not i["registro"] and not (i["equipe"].pk == self.equipe.pk and i["numero"] == self.numero)), None)
        ctx.update(equipe=self.equipe, numero=self.numero, registro=self.registro,
                   slot=itens[pos]["slot"] if pos is not None else None, proxima=proxima,
                   voltar_url=reverse("rodadas:arena", args=[self.arena.pk]), voltar_texto=self.arena.nome,
                   chave=f"rodada:{self.equipe.pk}:{self.numero}", salvo=self.request.GET.get("salvo"))
        return ctx


# ----------------------------------------------------------------- organizador


class _RegistroMixin(ModalidadeMixin):
    def get_registro(self):
        return get_object_or_404(
            RegistroRodada.objects.select_related("ficha", "juiz", "arena", "equipe", "alterado_por")
            .prefetch_related("itens"),
            pk=self.kwargs["pk"], equipe__modalidade_evento=self.modalidade,
        )


class Detalhe(_RegistroMixin, TemplateView):
    template_name = "rodadas/detalhe.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        r = self.get_registro()
        ctx.update(registro=r, equipe=r.equipe, numero=r.numero, eh_gestor=True,
                   voltar_url=reverse("rodadas:resultados", args=[self.evento.pk, self.modalidade.pk]),
                   voltar_texto=f"Rodadas · {self.modalidade}")
        return ctx


class Editar(_RegistroMixin, _FichaBase):
    """Só quem gerencia o evento altera uma rodada já salva. Fica registrado no histórico."""

    def setup_registro(self):
        self.registro = self.get_registro()
        self.equipe, self.numero, self.ficha = self.registro.equipe, self.registro.numero, self.registro.ficha
        self.parametros = servico.parametros_do_registro(self.registro)

    def get(self, request, *args, **kwargs):
        self.setup_registro()
        qtds = {i.parametro_id: i.quantidade for i in self.registro.itens.all() if i.parametro_id}
        return self.render_to_response(self.get_context_data(**self.contexto_ficha(
            self.ficha, self.parametros, qtds, self.registro.tempo, self.registro.observacoes)))

    def post(self, request, *args, **kwargs):
        self.setup_registro()
        qtds, tempo, obs, erros = self.ler_post(self.parametros)
        if erros:
            return self.render_to_response(self.get_context_data(**self.contexto_ficha(
                self.ficha, self.parametros, qtds, tempo, obs, erros)))
        antes = self.registro.pontos
        servico.salvar(self.registro, self.parametros, qtds, tempo, obs, alterado_por=request.user)
        seguranca.registrar_nota(
            request, self.modalidade,
            f"Rodada {self.numero} · {self.registro.equipe}: {_num(antes)} → {_num(self.registro.pontos)} pts",
            alteracao=True)
        messages.success(request, f"Rodada alterada: {_num(antes)} → {_num(self.registro.pontos)} pontos.")
        return redirect("rodadas:detalhe", self.evento.pk, self.modalidade.pk, self.registro.pk)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(equipe=self.equipe, numero=self.numero, registro=self.registro, editando=True,
                   arena=self.registro.arena, eh_gestor=True,
                   voltar_url=reverse("rodadas:detalhe", args=[self.evento.pk, self.modalidade.pk, self.registro.pk]),
                   voltar_texto="Voltar sem alterar", chave=f"edicao:{self.registro.pk}")
        return ctx


class Resultados(ModalidadeMixin, TemplateView):
    template_name = "rodadas/resultados.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        linhas, componente = servico.consolidar(self.modalidade)
        q = self.request.GET.get("q", "").strip().lower()
        ordem = self.request.GET.get("ordem", "")
        filtradas = [l for l in linhas if not q or q in l.equipe.nome.lower() or q in (l.equipe.escola or "").lower()]
        if ordem == "nota":
            chave = (lambda l: l.nota_regra) if componente else (lambda l: l.soma)
            filtradas.sort(key=lambda l: (chave(l) is None, -(chave(l) or 0)))
        feitas = sum(len(l.feitas) for l in linhas)
        esperadas = len(linhas) * self.modalidade.num_rodadas
        ctx.update(
            linhas=filtradas, componente=componente,
            regra_texto=(componente.get_agregacao_display().lower().replace(" n ", f" {componente.n_melhores or 'N'} ")
                         if componente else ""), rodadas=range(1, self.modalidade.num_rodadas + 1),
            feitas=feitas, esperadas=esperadas, pct=round(feitas / esperadas * 100) if esperadas else 0,
            alteradas=sum(1 for l in linhas for r in l.feitas if r.historico),
            arenas=self.modalidade.arenas.prefetch_related("juizes"), ficha=self.modalidade.ficha_rodada,
            filtro={"q": self.request.GET.get("q", ""), "ordem": ordem},
        )
        return ctx


class Exportar(ModalidadeMixin, View):
    def get(self, request, *args, **kwargs):
        m = self.modalidade
        resposta = HttpResponse(
            exportar_xlsx(m), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        resposta["Content-Disposition"] = f'attachment; filename="rodadas_{m.modalidade}_n{m.nivel}.xlsx"'
        return resposta
