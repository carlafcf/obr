"""Avaliações preenchidas pelos avaliadores (por enquanto: entrevistas).

O mesmo motor (formulário de perguntas → respostas → pontos) foi pensado para servir
também às apresentações da Artística e às fichas de rodada do Resgate.
"""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Avaliacao(models.Model):
    class Tipo(models.TextChoices):
        ENTREVISTA = "entrevista", "Entrevista"

    class Status(models.TextChoices):
        RASCUNHO = "rascunho", "Rascunho"
        ENVIADA = "enviada", "Enviada"

    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.ENTREVISTA)
    equipe = models.ForeignKey("equipes.Equipe", on_delete=models.CASCADE, related_name="avaliacoes")
    sala = models.ForeignKey(
        "eventos.SalaEntrevista", on_delete=models.SET_NULL, null=True, blank=True, related_name="avaliacoes"
    )
    avaliador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="avaliacoes")
    formulario = models.ForeignKey(
        "entrevistas.FormularioEntrevista", on_delete=models.PROTECT, related_name="avaliacoes"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RASCUNHO)
    total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    maximo = models.DecimalField("máximo", max_digits=8, decimal_places=2, default=Decimal("0"))
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)
    enviada_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "avaliação"
        verbose_name_plural = "avaliações"
        ordering = ["equipe", "avaliador"]
        constraints = [
            models.UniqueConstraint(fields=["tipo", "equipe", "avaliador"], name="uma_avaliacao_por_avaliador"),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} de {self.equipe} por {self.avaliador}"

    @property
    def enviada(self):
        return self.status == self.Status.ENVIADA

    @property
    def percentual(self):
        return float(self.total) / float(self.maximo) * 100 if self.maximo else 0.0

    def enviar(self):
        self.status = self.Status.ENVIADA
        self.enviada_em = timezone.now()


class Resposta(models.Model):
    """Resposta a uma pergunta. Guarda o texto da pergunta e os pontos do momento,
    para o histórico não mudar se o formulário for editado depois."""

    avaliacao = models.ForeignKey(Avaliacao, on_delete=models.CASCADE, related_name="respostas")
    pergunta = models.ForeignKey(
        "entrevistas.Pergunta", on_delete=models.SET_NULL, null=True, blank=True, related_name="respostas"
    )
    ordem = models.PositiveSmallIntegerField(default=1)
    pergunta_texto = models.TextField()
    tipo = models.CharField(max_length=20)
    valor = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    texto = models.TextField(blank=True, help_text="Resposta em texto ou opção escolhida.")
    pontos = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    pontos_max = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))

    class Meta:
        verbose_name = "resposta"
        verbose_name_plural = "respostas"
        ordering = ["avaliacao", "ordem", "id"]
        constraints = [
            models.UniqueConstraint(fields=["avaliacao", "pergunta"], name="uma_resposta_por_pergunta"),
        ]

    def __str__(self):
        return f"{self.pergunta_texto[:40]}: {self.exibir()}"

    @property
    def respondida(self):
        return self.valor is not None or bool(self.texto.strip())

    def exibir(self):
        if self.tipo == "texto":
            return self.texto
        if self.tipo == "sim_nao":
            return {Decimal("1"): "Sim", Decimal("0"): "Não"}.get(self.valor, "—") if self.valor is not None else "—"
        if self.tipo == "multipla":
            return self.texto or "—"
        return f"{self.valor.normalize():f}".replace(".", ",") if self.valor is not None else "—"
