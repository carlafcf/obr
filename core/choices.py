from django.db import models


class Modalidade(models.TextChoices):
    RESGATE = "resgate", "Resgate"
    ARTISTICA = "artistica", "Artística"


# Níveis válidos para cada modalidade.
NIVEIS_POR_MODALIDADE = {
    Modalidade.RESGATE: [0, 1, 2],
    Modalidade.ARTISTICA: [1, 2],
}

NIVEL_CHOICES = [(0, "Nível 0"), (1, "Nível 1"), (2, "Nível 2")]
