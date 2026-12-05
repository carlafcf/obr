from django.db import models


class Slot(models.Model):
    """Um horário agendado: rodada/apresentação numa arena ou entrevista numa sala."""

    class Tipo(models.TextChoices):
        RODADA = "rodada", "Rodada / Apresentação"
        ENTREVISTA = "entrevista", "Entrevista"

    modalidade_evento = models.ForeignKey(
        "eventos.ModalidadeEvento", on_delete=models.CASCADE, related_name="slots"
    )
    equipe = models.ForeignKey("equipes.Equipe", on_delete=models.CASCADE, related_name="slots")
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    numero = models.PositiveSmallIntegerField(default=1, help_text="Número da rodada (1, 2, 3...).")
    arena = models.ForeignKey("eventos.Arena", on_delete=models.CASCADE, null=True, blank=True, related_name="slots")
    sala = models.ForeignKey(
        "eventos.SalaEntrevista", on_delete=models.CASCADE, null=True, blank=True, related_name="slots"
    )
    inicio = models.DateTimeField()
    fim = models.DateTimeField()

    class Meta:
        verbose_name = "horário"
        verbose_name_plural = "horários"
        ordering = ["inicio", "arena__nome", "sala__nome"]

    def __str__(self):
        return f"{self.equipe} – {self.descricao} – {self.inicio:%H:%M}"

    @property
    def local(self):
        return self.arena or self.sala

    @property
    def descricao(self):
        if self.tipo == self.Tipo.ENTREVISTA:
            return "Entrevista"
        return f"{self.modalidade_evento.nome_rodada} {self.numero}"
