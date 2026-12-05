from django.db import models


class Modalidade(models.TextChoices):
    # Em ordem alfabética: é a ordem em que aparecem nas listas.
    ARTISTICA = "artistica", "Artística"
    RESGATE = "resgate", "Resgate"


# Níveis válidos para cada modalidade.
NIVEIS_POR_MODALIDADE = {
    Modalidade.ARTISTICA: [1, 2],
    Modalidade.RESGATE: [0, 1, 2],
}

NIVEL_CHOICES = [(0, "Nível 0"), (1, "Nível 1"), (2, "Nível 2")]
