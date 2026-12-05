from django.db import models, transaction

from core.choices import NIVEIS_POR_MODALIDADE, Modalidade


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
    niveis = models.JSONField("níveis", default=list, help_text="Níveis em que a regra vale.")
    ano = models.PositiveSmallIntegerField()
    descricao = models.TextField("descrição", blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "regra de nota final"
        verbose_name_plural = "regras de nota final"
        ordering = ["-ano", "modalidade", "nome"]

    def __str__(self):
        return f"{self.nome} ({self.get_modalidade_display()} · {self.niveis_display} · {self.ano})"

    @property
    def niveis_display(self):
        return ", ".join(f"N{n}" for n in sorted(self.niveis)) or "sem nível"

    def vale_para(self, nivel):
        return nivel in self.niveis

    @property
    def entrevista_compoe_nota(self):
        return self.componentes.filter(fonte=ComponenteNota.Fonte.ENTREVISTA).exists()

    def descricao_formula(self):
        partes = [c.descricao() for c in self.componentes.all()]
        return " + ".join(partes) or "(sem componentes)"

    @transaction.atomic
    def duplicar(self, nome):
        """Cria uma cópia da regra, com componentes e critérios de desempate."""
        componentes, desempates = list(self.componentes.all()), list(self.desempates.all())
        copia = RegraNotaFinal.objects.get(pk=self.pk)
        copia.pk = None
        copia.nome = nome
        copia.save()
        for item in componentes + desempates:
            item.pk = None
            item.regra = copia
        ComponenteNota.objects.bulk_create(componentes)
        CriterioDesempate.objects.bulk_create(desempates)
        return copia


class ComponenteNota(models.Model):
    class Fonte(models.TextChoices):
        RODADAS = "rodadas", "Rodadas"
        APRESENTACAO = "apresentacao", "Apresentação"
        ENTREVISTA = "entrevista", "Entrevista"
        OUTRO = "outro", "Outro"

    # Fontes oferecidas em cada modalidade ("Outro" vale para as duas).
    FONTES_POR_MODALIDADE = {
        Modalidade.ARTISTICA: [Fonte.APRESENTACAO, Fonte.ENTREVISTA, Fonte.OUTRO],
        Modalidade.RESGATE: [Fonte.RODADAS, Fonte.ENTREVISTA, Fonte.OUTRO],
    }

    class Agregacao(models.TextChoices):
        SOMA_TODAS = "soma_todas", "Soma de todas"
        MEDIA_TODAS = "media_todas", "Média de todas"
        SOMA_MELHORES = "soma_melhores", "Soma das N melhores"
        MEDIA_MELHORES = "media_melhores", "Média das N melhores"
        MELHOR = "melhor", "Melhor nota"

    regra = models.ForeignKey(RegraNotaFinal, on_delete=models.CASCADE, related_name="componentes")
    fonte = models.CharField(max_length=20, choices=Fonte.choices)
    fonte_nome = models.CharField(
        "nome da fonte", max_length=80, blank=True, help_text="Usado quando a fonte é “Outro”."
    )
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

    @property
    def nome_fonte(self):
        if self.fonte == self.Fonte.OUTRO:
            return self.fonte_nome or "Outro"
        return self.get_fonte_display()

    def descricao(self):
        agreg = self.get_agregacao_display()
        if self.agregacao in (self.Agregacao.SOMA_MELHORES, self.Agregacao.MEDIA_MELHORES):
            agreg = agreg.replace("N", str(self.n_melhores or "N"))
        return f"{float(self.peso):g} × {agreg.lower()} ({self.nome_fonte})"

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


class TipoDesempate(models.Model):
    """Um tipo de critério de desempate oferecido nas regras.

    Os tipos com `codigo` são calculados automaticamente pelo sistema. Os criados pelo
    administrador (sem código) ficam disponíveis em todas as regras das modalidades escolhidas.
    """

    nome = models.CharField(max_length=120, unique=True)
    modalidades = models.JSONField(default=list, help_text="Modalidades em que o tipo aparece.")
    codigo = models.SlugField("código", max_length=40, unique=True, null=True, blank=True, editable=False)
    ordem = models.PositiveSmallIntegerField(default=100)

    class Meta:
        verbose_name = "tipo de desempate"
        verbose_name_plural = "tipos de desempate"
        ordering = ["ordem", "nome"]

    def __str__(self):
        return self.nome

    def vale_para(self, modalidade):
        return modalidade in self.modalidades


class CriterioDesempate(models.Model):
    regra = models.ForeignKey(RegraNotaFinal, on_delete=models.CASCADE, related_name="desempates")
    ordem = models.PositiveSmallIntegerField(default=1)
    tipo = models.ForeignKey(TipoDesempate, on_delete=models.PROTECT, related_name="criterios")

    class Meta:
        verbose_name = "critério de desempate"
        verbose_name_plural = "critérios de desempate"
        ordering = ["regra", "ordem", "id"]

    def __str__(self):
        return f"{self.ordem}º {self.tipo}"
