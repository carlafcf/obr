from django.db import models

from core.choices import NIVEL_CHOICES, Modalidade


class RegraNotaFinal(models.Model):
    """Define como a nota final de uma modalidade é calculada.

    A nota final é a soma ponderada dos componentes:
        nota_final = Σ (peso × valor agregado do componente)

    Exemplos:
      * Resgate: componente RODADAS com agregação "soma das N melhores" (N=2), peso 1.
      * Artística: APRESENTACAO peso 0,7 + ENTREVISTA peso 0,3.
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
        verbose_name = "regra de nota final"
        verbose_name_plural = "regras de nota final"
        ordering = ["-ano", "modalidade", "nivel"]

    def __str__(self):
        nivel = f"N{self.nivel}" if self.nivel is not None else "todos os níveis"
        return f"{self.nome} ({self.get_modalidade_display()} · {nivel} · {self.ano})"

    @property
    def entrevista_compoe_nota(self):
        return self.componentes.filter(fonte=ComponenteNota.Fonte.ENTREVISTA).exists()

    def descricao_formula(self):
        partes = [c.descricao() for c in self.componentes.all()]
        return " + ".join(partes) or "(sem componentes)"


class ComponenteNota(models.Model):
    class Fonte(models.TextChoices):
        RODADAS = "rodadas", "Rodadas (resgate)"
        APRESENTACAO = "apresentacao", "Apresentação (artística)"
        ENTREVISTA = "entrevista", "Entrevista"

    class Agregacao(models.TextChoices):
        SOMA_TODAS = "soma_todas", "Soma de todas"
        MEDIA_TODAS = "media_todas", "Média de todas"
        SOMA_MELHORES = "soma_melhores", "Soma das N melhores"
        MEDIA_MELHORES = "media_melhores", "Média das N melhores"
        MELHOR = "melhor", "Melhor nota"

    regra = models.ForeignKey(RegraNotaFinal, on_delete=models.CASCADE, related_name="componentes")
    fonte = models.CharField(max_length=20, choices=Fonte.choices)
    agregacao = models.CharField("agregação", max_length=20, choices=Agregacao.choices, default=Agregacao.SOMA_TODAS)
    n_melhores = models.PositiveSmallIntegerField(
        "N", null=True, blank=True, help_text="Usado apenas nas agregações 'N melhores'."
    )
    peso = models.DecimalField(max_digits=6, decimal_places=3, default=1)
    normalizar_100 = models.BooleanField(
        "escala 0–100",
        default=False,
        help_text="Converte o valor para a escala 0–100 antes de aplicar o peso (útil para combinar fontes diferentes).",
    )
    ordem = models.PositiveSmallIntegerField(default=1)

    class Meta:
        verbose_name = "componente da nota"
        verbose_name_plural = "componentes da nota"
        ordering = ["regra", "ordem", "id"]

    def __str__(self):
        return self.descricao()

    def descricao(self):
        agreg = self.get_agregacao_display()
        if self.agregacao in (self.Agregacao.SOMA_MELHORES, self.Agregacao.MEDIA_MELHORES):
            agreg = agreg.replace("N", str(self.n_melhores or "N"))
        return f"{float(self.peso):g} × {agreg.lower()} ({self.get_fonte_display()})"

    def agregar(self, valores, maximo=None):
        """Aplica a agregação a uma lista de notas e devolve o valor já ponderado."""
        valores = sorted((float(v) for v in valores), reverse=True)
        if not valores:
            return 0.0
        n = self.n_melhores or len(valores)
        if self.agregacao == self.Agregacao.SOMA_TODAS:
            bruto = sum(valores)
        elif self.agregacao == self.Agregacao.MEDIA_TODAS:
            bruto = sum(valores) / len(valores)
        elif self.agregacao == self.Agregacao.SOMA_MELHORES:
            bruto = sum(valores[:n])
        elif self.agregacao == self.Agregacao.MEDIA_MELHORES:
            melhores = valores[:n]
            bruto = sum(melhores) / len(melhores)
        else:  # MELHOR
            bruto = valores[0]
        if self.normalizar_100 and maximo:
            bruto = bruto / float(maximo) * 100
        return bruto * float(self.peso)


class CriterioDesempate(models.Model):
    class Tipo(models.TextChoices):
        MAIOR_RODADA = "maior_rodada", "Maior nota em uma única rodada"
        MENOR_TEMPO = "menor_tempo", "Menor tempo total nas rodadas consideradas"
        MAIOR_ENTREVISTA = "maior_entrevista", "Maior nota na entrevista"
        MAIOR_APRESENTACAO = "maior_apresentacao", "Maior nota na apresentação"

    regra = models.ForeignKey(RegraNotaFinal, on_delete=models.CASCADE, related_name="desempates")
    ordem = models.PositiveSmallIntegerField(default=1)
    tipo = models.CharField(max_length=30, choices=Tipo.choices)

    class Meta:
        verbose_name = "critério de desempate"
        verbose_name_plural = "critérios de desempate"
        ordering = ["regra", "ordem", "id"]

    def __str__(self):
        return f"{self.ordem}º {self.get_tipo_display()}"
