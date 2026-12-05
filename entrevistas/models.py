from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models

from core.choices import NIVEIS_POR_MODALIDADE, Modalidade


class FormularioEntrevista(models.Model):
    """Modelo de formulário de entrevista, cadastrado pelo administrador do sistema.

    Vale para um ou mais níveis da modalidade (lista em `niveis`, ex.: [1, 2]).
    """

    nome = models.CharField(max_length=150)
    modalidade = models.CharField(max_length=20, choices=Modalidade.choices)
    niveis = models.JSONField("níveis", default=list, help_text="Níveis em que o formulário é usado.")
    ano = models.PositiveSmallIntegerField()
    descricao = models.TextField("descrição", blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "formulário de entrevista"
        verbose_name_plural = "formulários de entrevista"
        ordering = ["-ano", "modalidade", "nome"]

    def __str__(self):
        return f"{self.nome} ({self.get_modalidade_display()} · {self.niveis_display} · {self.ano})"

    @property
    def niveis_display(self):
        niveis = sorted(self.niveis or [])
        if niveis == NIVEIS_POR_MODALIDADE.get(self.modalidade):
            return "todos os níveis"
        return ", ".join(f"N{n}" for n in niveis) or "nenhum nível"

    def vale_para(self, nivel):
        return nivel in (self.niveis or [])

    def duplicar(self, nome):
        """Cria uma cópia do formulário (com as perguntas) e a retorna."""
        perguntas = list(self.perguntas.all())
        copia = FormularioEntrevista.objects.create(
            nome=nome, modalidade=self.modalidade, niveis=list(self.niveis), ano=self.ano,
            descricao=self.descricao, ativo=self.ativo,
        )
        for p in perguntas:
            p.pk = None
            p.formulario = copia
        Pergunta.objects.bulk_create(perguntas)
        return copia

    @property
    def pontuacao_maxima(self):
        return sum(p.pontuacao_maxima for p in self.perguntas.all())


class Pergunta(models.Model):
    class Tipo(models.TextChoices):
        ESCALA = "escala", "Escala numérica"
        SIM_NAO = "sim_nao", "Sim / Não"
        MULTIPLA = "multipla", "Múltipla escolha"
        TEXTO = "texto", "Texto livre (não pontua)"

    formulario = models.ForeignKey(FormularioEntrevista, on_delete=models.CASCADE, related_name="perguntas")
    ordem = models.PositiveSmallIntegerField(default=1)
    texto = models.TextField()
    orientacao = models.TextField("orientação", blank=True, help_text="Orientação para o avaliador (opcional).")
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.ESCALA)
    escala_min = models.PositiveSmallIntegerField("mín.", default=0)
    escala_max = models.PositiveSmallIntegerField("máx.", default=10)
    opcoes = models.TextField(
        "opções",
        blank=True,
        help_text="Para múltipla escolha: uma opção por linha no formato 'texto|pontos'.",
    )
    peso = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("1.00"))
    obrigatoria = models.BooleanField("obrigatória", default=True)

    class Meta:
        verbose_name = "pergunta"
        verbose_name_plural = "perguntas"
        ordering = ["formulario", "ordem", "id"]

    def __str__(self):
        return f"{self.ordem}. {self.texto[:60]}"

    def clean(self):
        if self.tipo == self.Tipo.ESCALA and self.escala_max <= self.escala_min:
            raise ValidationError("O máximo da escala deve ser maior que o mínimo.")
        if self.tipo == self.Tipo.MULTIPLA:
            try:
                if not self.lista_opcoes():
                    raise ValueError
            except ValueError:
                raise ValidationError({"opcoes": "Informe ao menos uma opção no formato 'texto|pontos'."})

    def lista_opcoes(self):
        """Retorna [(texto, pontos), ...] para perguntas de múltipla escolha."""
        opcoes = []
        for linha in self.opcoes.splitlines():
            linha = linha.strip()
            if not linha:
                continue
            texto, _, pontos = linha.rpartition("|")
            opcoes.append((texto.strip(), float(pontos.replace(",", "."))))
        return opcoes

    @property
    def pontuacao_maxima(self):
        if self.tipo == self.Tipo.ESCALA:
            bruto = self.escala_max
        elif self.tipo == self.Tipo.SIM_NAO:
            bruto = 1
        elif self.tipo == self.Tipo.MULTIPLA:
            bruto = max((p for _, p in self.lista_opcoes()), default=0)
        else:
            bruto = 0
        return float(bruto) * float(self.peso)
