"""Fichas de rodada do Resgate: parâmetros configuráveis, fórmula e registros dos juízes."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.choices import NIVEIS_POR_MODALIDADE, Modalidade

from . import formula


def formatar_tempo(segundos):
    segundos = int(segundos or 0)
    return f"{segundos // 60}:{segundos % 60:02d}"


class FichaRodada(models.Model):
    """Ficha que o juiz preenche em cada rodada: parâmetros (ex.: Gap, Vítima), tempo máximo e fórmula."""

    nome = models.CharField(max_length=150)
    modalidade = models.CharField(max_length=20, choices=Modalidade.choices, default=Modalidade.RESGATE, editable=False)
    niveis = models.JSONField("níveis", default=list)
    ano = models.PositiveSmallIntegerField()
    descricao = models.TextField("descrição", blank=True)
    tempo_maximo = models.PositiveIntegerField("tempo máximo (segundos)", default=480)
    formula = models.TextField(
        "fórmula", blank=True,
        help_text="Em branco: a nota é a soma dos pontos de todos os parâmetros.",
    )
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "ficha de rodada"
        verbose_name_plural = "fichas de rodada"
        ordering = ["-ano", "nome"]

    def __str__(self):
        return f"{self.nome} ({self.niveis_display} · {self.ano})"

    @property
    def niveis_display(self):
        niveis = sorted(self.niveis or [])
        if niveis == NIVEIS_POR_MODALIDADE.get(self.modalidade):
            return "todos os níveis"
        return ", ".join(f"N{n}" for n in niveis) or "nenhum nível"

    @property
    def tempo_maximo_display(self):
        return formatar_tempo(self.tempo_maximo)

    def vale_para(self, nivel):
        return nivel in (self.niveis or [])

    def nomes_variaveis(self, parametros=None):
        parametros = self.parametros.all() if parametros is None else parametros
        nomes = list(formula.VARIAVEIS_FIXAS)
        for p in parametros:
            nomes += [p.codigo, f"n_{p.codigo}"]
        return nomes

    def duplicar(self, nome, ano=None):
        parametros = list(self.parametros.all())
        copia = FichaRodada.objects.get(pk=self.pk)
        copia.pk = None
        copia.nome = nome
        if ano:
            copia.ano = ano
        copia.save()
        for p in parametros:
            p.pk = None
            p.ficha = copia
        Parametro.objects.bulk_create(parametros)
        return copia


class Parametro(models.Model):
    class Tipo(models.TextChoices):
        MARCAR = "marcar", "Completou ou não"
        CONTADOR = "contador", "Quantidade (+ / −)"

    ficha = models.ForeignKey(FichaRodada, on_delete=models.CASCADE, related_name="parametros")
    ordem = models.PositiveSmallIntegerField(default=1)
    nome = models.CharField(max_length=100)
    codigo = models.CharField(
        "nome na fórmula", max_length=40, blank=True,
        help_text="Letras minúsculas, números e _. Gerado a partir do nome se ficar em branco.",
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.CONTADOR)
    pontos = models.DecimalField(
        max_digits=7, decimal_places=2, default=Decimal("0"),
        help_text="Por unidade (quantidade) ou por completar. Use valor negativo para penalidades.",
    )
    maximo = models.PositiveSmallIntegerField("quantidade máxima", null=True, blank=True)
    descricao = models.CharField("orientação ao juiz", max_length=250, blank=True)

    class Meta:
        verbose_name = "parâmetro de avaliação"
        verbose_name_plural = "parâmetros de avaliação"
        ordering = ["ficha", "ordem", "id"]
        constraints = [models.UniqueConstraint(fields=["ficha", "codigo"], name="codigo_unico_por_ficha")]

    def __str__(self):
        return self.nome

    @property
    def eh_contador(self):
        return self.tipo == self.Tipo.CONTADOR


class RegistroRodada(models.Model):
    """Pontuação de uma equipe em uma rodada. Guarda uma cópia de tudo o que gerou a nota."""

    equipe = models.ForeignKey("equipes.Equipe", on_delete=models.CASCADE, related_name="rodadas_registradas")
    numero = models.PositiveSmallIntegerField("rodada")
    arena = models.ForeignKey("eventos.Arena", on_delete=models.SET_NULL, null=True, blank=True, related_name="registros")
    juiz = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="rodadas_julgadas")
    ficha = models.ForeignKey(FichaRodada, on_delete=models.PROTECT, related_name="registros")
    tempo = models.PositiveIntegerField("tempo (s)", default=0)
    tempo_maximo = models.PositiveIntegerField(default=0)
    formula = models.TextField(blank=True)
    soma = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0"))
    pontos = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0"))
    observacoes = models.TextField("observações", blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    alterado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    historico = models.JSONField(default=list, blank=True, help_text="Alterações feitas pelo organizador.")

    class Meta:
        verbose_name = "registro de rodada"
        verbose_name_plural = "registros de rodada"
        ordering = ["equipe", "numero"]
        constraints = [models.UniqueConstraint(fields=["equipe", "numero"], name="uma_nota_por_rodada")]

    def __str__(self):
        return f"{self.equipe} – rodada {self.numero}: {self.pontos}"

    @property
    def tempo_display(self):
        return formatar_tempo(self.tempo)

    @property
    def tempo_maximo_display(self):
        return formatar_tempo(self.tempo_maximo)

    @property
    def estourou_tempo(self):
        return bool(self.tempo_maximo) and self.tempo > self.tempo_maximo

    def valores(self, itens=None):
        itens = list(self.itens.all()) if itens is None else itens
        v = {"soma": self.soma, "tempo": self.tempo, "tempo_max": self.tempo_maximo}
        for i in itens:
            v[i.codigo] = i.pontos
            v[f"n_{i.codigo}"] = i.quantidade
        return v

    def formula_com_valores(self):
        return formula.substituir(self.formula or "soma", self.valores())

    def historico_display(self):
        from datetime import datetime

        itens = []
        for h in self.historico or []:
            try:
                em = timezone.localtime(datetime.fromisoformat(h["em"]))
            except (KeyError, ValueError):
                em = None
            fmt = lambda v: f"{Decimal(str(v)).normalize():f}".replace(".", ",")
            itens.append({**h, "em": em, "pontos_antes": fmt(h.get("pontos_antes", 0)),
                          "pontos_depois": fmt(h.get("pontos_depois", 0))})
        return itens

    def registrar_alteracao(self, por, antes):
        self.historico = list(self.historico or []) + [{
            "em": timezone.now().isoformat(), "por": str(por), "por_id": por.pk,
            "pontos_antes": str(antes), "pontos_depois": str(self.pontos),
        }]
        self.alterado_por = por


class ItemRodada(models.Model):
    registro = models.ForeignKey(RegistroRodada, on_delete=models.CASCADE, related_name="itens")
    parametro = models.ForeignKey(Parametro, on_delete=models.SET_NULL, null=True, blank=True, related_name="itens")
    ordem = models.PositiveSmallIntegerField(default=1)
    nome = models.CharField(max_length=100)
    codigo = models.CharField(max_length=40)
    tipo = models.CharField(max_length=20)
    pontos_unidade = models.DecimalField(max_digits=7, decimal_places=2)
    quantidade = models.PositiveSmallIntegerField(default=0)
    pontos = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal("0"))

    class Meta:
        ordering = ["registro", "ordem", "id"]

    def __str__(self):
        return f"{self.nome}: {self.quantidade}"

    @property
    def eh_contador(self):
        return self.tipo == Parametro.Tipo.CONTADOR
