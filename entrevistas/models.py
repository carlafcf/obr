from django.core.exceptions import ValidationError
from django.db import models

from core.choices import NIVEL_CHOICES, Modalidade


class FormularioEntrevista(models.Model):
    """Modelo de formulário de entrevista, cadastrado pelo administrador do sistema.

    Pode valer para um nível específico ou para todos os níveis da modalidade
    (nível em branco).
    """

    nome = models.CharField(max_length=150)
    modalidade = models.CharField(max_length=20, choices=Modalidade.choices)
    nivel = models.PositiveSmallIntegerField(
        "nível", choices=NIVEL_CHOICES, null=True, blank=True, help_text="Deixe em branco para valer para todos os níveis."
    )
    ano = models.PositiveSmallIntegerField()
    descricao = models.TextField("descrição", blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "formulário de entrevista"
        verbose_name_plural = "formulários de entrevista"
        ordering = ["-ano", "modalidade", "nivel"]

    def __str__(self):
        nivel = f"N{self.nivel}" if self.nivel is not None else "todos os níveis"
        return f"{self.nome} ({self.get_modalidade_display()} · {nivel} · {self.ano})"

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
    peso = models.DecimalField(max_digits=5, decimal_places=2, default=1)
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
