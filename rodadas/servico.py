from collections import OrderedDict
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from . import formula
from .models import ItemRodada, Parametro, RegistroRodada


def rodadas_da_arena(arena):
    """[{equipe, numero, slot}] na ordem do cronograma. Sem cronograma: todas as equipes × rodadas."""
    slots = list(arena.slots.filter(tipo="rodada").select_related("equipe").order_by("inicio"))
    if slots:
        return [{"equipe": s.equipe, "numero": s.numero, "slot": s} for s in slots]
    m = arena.modalidade_evento
    return [{"equipe": e, "numero": n, "slot": None} for n in range(1, m.num_rodadas + 1) for e in m.equipes.all()]


def ler_quantidades(dados, parametros):
    """Lê q<id> do POST. Retorna ({id: quantidade}, [erros])."""
    qtds, erros = {}, []
    for p in parametros:
        bruto = (dados.get(f"q{p.pk}") or "0").strip()
        try:
            n = int(bruto)
        except ValueError:
            erros.append(f"{p.nome}: quantidade inválida.")
            continue
        limite = 1 if not p.eh_contador else p.maximo
        if n < 0 or (limite is not None and n > limite):
            erros.append(f"{p.nome}: a quantidade deve estar entre 0 e {limite}.")
            continue
        qtds[p.pk] = n
    return qtds, erros


def ler_tempo(dados):
    try:
        return max(0, int(float(dados.get("tempo") or 0)))
    except ValueError:
        return 0


def calcular(ficha, parametros, qtds, tempo):
    """Itens (não salvos), soma e nota."""
    itens, soma = [], Decimal("0")
    for p in parametros:
        n = qtds.get(p.pk, 0)
        pts = (p.pontos * n).quantize(Decimal("0.01"))
        itens.append(ItemRodada(parametro=p, ordem=p.ordem, nome=p.nome, codigo=p.codigo, tipo=p.tipo,
                                pontos_unidade=p.pontos, quantidade=n, pontos=pts))
        soma += pts
    valores = {"soma": soma, "tempo": tempo, "tempo_max": ficha.tempo_maximo}
    for i in itens:
        valores[i.codigo], valores[f"n_{i.codigo}"] = i.pontos, i.quantidade
    return itens, soma, formula.calcular(ficha.formula, valores)


@transaction.atomic
def salvar(registro, parametros, qtds, tempo, observacoes, alterado_por=None):
    ficha = registro.ficha
    itens, soma, pontos = calcular(ficha, parametros, qtds, tempo)
    antes = registro.pontos if registro.pk else None
    registro.tempo, registro.tempo_maximo, registro.formula = tempo, ficha.tempo_maximo, ficha.formula
    registro.soma, registro.pontos, registro.observacoes = soma, pontos, observacoes
    if alterado_por is not None and antes is not None:
        registro.registrar_alteracao(alterado_por, antes)
    registro.save()
    registro.itens.all().delete()
    for i in itens:
        i.registro = registro
    ItemRodada.objects.bulk_create(itens)
    return registro


def parametros_do_registro(registro):
    """Parâmetros para editar um registro: os da ficha usada, na ordem."""
    return list(registro.ficha.parametros.all())


class LinhaEquipe:
    def __init__(self, equipe, num_rodadas):
        self.equipe = equipe
        self.rodadas = [None] * num_rodadas
        self.nota_regra = None

    @property
    def feitas(self):
        return [r for r in self.rodadas if r]

    @property
    def melhor(self):
        return max((r.pontos for r in self.feitas), default=None)

    @property
    def soma(self):
        return sum((r.pontos for r in self.feitas), Decimal("0")) if self.feitas else None


def consolidar(modalidade):
    n = modalidade.num_rodadas
    linhas = OrderedDict((e.pk, LinhaEquipe(e, n)) for e in modalidade.equipes.all())
    registros = (
        RegistroRodada.objects.filter(equipe__modalidade_evento=modalidade)
        .select_related("arena", "juiz", "alterado_por")
    )
    for r in registros:
        linha = linhas.get(r.equipe_id)
        if linha and 1 <= r.numero <= n:
            linha.rodadas[r.numero - 1] = r
    componente = None
    if modalidade.regra_id:
        componente = modalidade.regra.componentes.filter(fonte="rodadas").first()
    for linha in linhas.values():
        if componente and linha.feitas:
            ponderado = componente.agregar([r.pontos for r in linha.feitas])
            peso = float(componente.peso) or 1
            linha.nota_regra = Decimal(str(round(ponderado / peso, 2)))
    return list(linhas.values()), componente
