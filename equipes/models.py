from django.db import models


class Equipe(models.Model):
    modalidade_evento = models.ForeignKey(
        "eventos.ModalidadeEvento", on_delete=models.CASCADE, related_name="equipes"
    )
    nome = models.CharField(max_length=150)
    escola = models.CharField(max_length=200, blank=True)
    cidade = models.CharField(max_length=100, blank=True)
    uf = models.CharField("UF", max_length=2, blank=True)
    tecnico = models.CharField("técnico", max_length=150, blank=True)
    email = models.EmailField("e-mail de contato", blank=True)
    integrantes = models.TextField(blank=True, help_text="Um integrante por linha.")

    class Meta:
        verbose_name = "equipe"
        verbose_name_plural = "equipes"
        ordering = ["modalidade_evento", "nome"]
        constraints = [
            models.UniqueConstraint(fields=["modalidade_evento", "nome"], name="equipe_unica_por_modalidade")
        ]

    def __str__(self):
        return self.nome
