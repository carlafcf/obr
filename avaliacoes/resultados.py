"""Consolida as avaliações de entrevista de uma modalidade para o organizador."""
from collections import OrderedDict
from dataclasses import dataclass, field
from decimal import Decimal

from django.utils import timezone

from .models import Avaliacao

# Diferença (em pontos percentuais) entre avaliadores a partir da qual a equipe é sinalizada.
LIMITE_DIVERGENCIA = 20


def equipes_da_sala(sala):
    """[(equipe, slot ou None)] na ordem das entrevistas. Sem cronograma, todas as equipes."""
    slots = list(sala.slots.filter(tipo="entrevista").select_related("equipe").order_by("inicio"))
    if slots:
        return [(s.equipe, s) for s in slots]
    return [(e, None) for e in sala.modalidade_evento.equipes.all()]


@dataclass
class LinhaEquipe:
    equipe: object
    sala: object = None
    slot: object = None
    avaliacoes: list = field(default_factory=list)
    esperados: list = field(default_factory=list)

    @property
    def enviadas(self):
        return [a for a in self.avaliacoes if a.enviada]

    @property
    def situacao_avaliadores(self):
        """[(avaliador, 'enviada'|'rascunho'|'pendente', avaliacao)] incluindo quem não é da sala mas avaliou."""
        por_avaliador = {a.avaliador_id: a for a in self.avaliacoes}
        itens = []
        for u in self.esperados:
            a = por_avaliador.pop(u.pk, None)
            itens.append((u, a.status if a else "pendente", a))
        for a in por_avaliador.values():
            itens.append((a.avaliador, a.status, a))
        return itens

    @property
    def media(self):
        env = self.enviadas
        return sum((a.total for a in env), Decimal("0")) / len(env) if env else None

    @property
    def maximo(self):
        env = self.enviadas
        return env[0].maximo if env else None

    @property
    def percentual(self):
        return float(self.media) / float(self.maximo) * 100 if self.media is not None and self.maximo else None

    @property
    def amplitude(self):
        pcts = [a.percentual for a in self.enviadas]
        return max(pcts) - min(pcts) if len(pcts) > 1 else 0

    @property
    def divergente(self):
        return self.amplitude >= LIMITE_DIVERGENCIA

    @property
    def status(self):
        n, esperado = len(self.enviadas), max(len(self.esperados), 1)
        if n == 0:
            return "rascunho" if self.avaliacoes else "pendente"
        return "completa" if n >= esperado else "parcial"

    @property
    def hora(self):
        return timezone.localtime(self.slot.inicio) if self.slot else None


def consolidar(modalidade):
    """Uma LinhaEquipe por equipe da modalidade, na ordem das entrevistas."""
    salas = list(modalidade.salas.prefetch_related("avaliadores"))
    linhas = OrderedDict((e.pk, LinhaEquipe(e)) for e in modalidade.equipes.all())
    for s in modalidade.slots.filter(tipo="entrevista").select_related("sala"):
        if s.equipe_id in linhas:
            linhas[s.equipe_id].slot, linhas[s.equipe_id].sala = s, s.sala
    avaliacoes = (
        Avaliacao.objects.filter(equipe__modalidade_evento=modalidade, tipo=Avaliacao.Tipo.ENTREVISTA)
        .select_related("avaliador", "sala")
        .order_by("criada_em")
    )
    for a in avaliacoes:
        linha = linhas.get(a.equipe_id)
        if linha:
            linha.avaliacoes.append(a)
            if linha.sala is None and a.sala:
                linha.sala = a.sala
    salas_por_pk = {s.pk: s for s in salas}
    if len(salas) == 1:
        for linha in linhas.values():
            linha.sala = linha.sala or salas[0]
    for linha in linhas.values():
        if linha.sala:
            linha.esperados = list(salas_por_pk.get(linha.sala.pk, linha.sala).avaliadores.all())
    return sorted(
        linhas.values(),
        key=lambda l: (l.hora is None, l.hora or timezone.now(), l.equipe.nome.lower()),
    )


def resumo(linhas):
    esperadas = sum(max(len(l.esperados), 1) for l in linhas)
    enviadas = sum(len(l.enviadas) for l in linhas)
    return {
        "equipes": len(linhas),
        "completas": sum(1 for l in linhas if l.status == "completa"),
        "enviadas": enviadas,
        "esperadas": esperadas,
        "progresso": round(enviadas / esperadas * 100) if esperadas else 0,
        "divergentes": sum(1 for l in linhas if l.divergente),
        "pendentes": sum(1 for l in linhas if l.status in ("pendente", "rascunho")),
    }


def progresso_salas(modalidade, linhas):
    """Progresso por sala: [(sala, enviadas, esperadas)]."""
    itens = []
    for sala in modalidade.salas.prefetch_related("avaliadores"):
        da_sala = [l for l in linhas if l.sala and l.sala.pk == sala.pk]
        esperadas = sum(max(len(l.esperados), 1) for l in da_sala)
        enviadas = sum(len(l.enviadas) for l in da_sala)
        itens.append({"sala": sala, "equipes": len(da_sala), "enviadas": enviadas, "esperadas": esperadas,
                      "pct": round(enviadas / esperadas * 100) if esperadas else 0})
    return itens


def tabela_respostas(avaliacoes):
    """Para o detalhe da equipe: linhas por pergunta com a resposta de cada avaliador.

    Retorna (avaliacoes, linhas) onde cada linha é
    {"texto", "tipo", "pontos_max", "celulas": [Resposta|None], "media": Decimal|None}.
    """
    linhas = OrderedDict()
    for i, a in enumerate(avaliacoes):
        for r in a.respostas.all():
            chave = r.pergunta_id or f"t{r.ordem}-{r.pergunta_texto}"
            linha = linhas.setdefault(chave, {
                "ordem": r.ordem, "texto": r.pergunta_texto, "tipo": r.tipo,
                "pontos_max": r.pontos_max, "celulas": [None] * len(avaliacoes),
            })
            linha["celulas"][i] = r
    for linha in linhas.values():
        pts = [r.pontos for r, a in zip(linha["celulas"], avaliacoes) if r is not None and a.enviada]
        linha["media"] = sum(pts, Decimal("0")) / len(pts) if pts and linha["tipo"] != "texto" else None
        linha["celulas"] = list(zip(avaliacoes, linha["celulas"]))
    return sorted(linhas.values(), key=lambda l: l["ordem"])
