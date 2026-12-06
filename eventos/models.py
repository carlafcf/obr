import datetime
from collections import OrderedDict

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.choices import NIVEIS_POR_MODALIDADE, NIVEL_CHOICES, Modalidade

from .municipios import UF_CHOICES, cidade_oficial


def ano_atual():
    """Mantida porque a migração 0001 a referencia."""
    return timezone.localdate().year


class Evento(models.Model):
    class Etapa(models.TextChoices):
        ESTADUAL = "estadual", "Estadual"
        REGIONAL = "regional", "Regional"

    nome = models.CharField(max_length=250, editable=False, help_text="Gerado a partir de etapa, UF, cidade e data.")
    etapa = models.CharField(max_length=20, choices=Etapa.choices)
    uf = models.CharField("UF", max_length=2, choices=UF_CHOICES)
    cidade = models.CharField(max_length=100)
    data_inicio = models.DateField("data")
    data_fim = models.DateField(
        "último dia", null=True, blank=True, help_text="Preencha apenas se o evento durar mais de um dia."
    )
    ano = models.PositiveSmallIntegerField(editable=False)
    local = models.CharField("local (opcional)", max_length=200, blank=True, help_text="Ex.: Ginásio da UFCG.")
    organizadores = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="eventos_organizados", blank=True
    )
    publicado = models.BooleanField(
        default=False, help_text="Quando marcado, cronogramas e resultados liberados aparecem no site público."
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "evento"
        verbose_name_plural = "eventos"
        ordering = ["-data_inicio", "uf"]

    def __str__(self):
        return self.nome

    @property
    def periodo(self):
        if self.data_fim and self.data_fim != self.data_inicio:
            if self.data_fim.month == self.data_inicio.month and self.data_fim.year == self.data_inicio.year:
                return f"{self.data_inicio:%d}–{self.data_fim:%d/%m/%Y}"
            return f"{self.data_inicio:%d/%m/%Y} a {self.data_fim:%d/%m/%Y}"
        return f"{self.data_inicio:%d/%m/%Y}"

    @property
    def dias(self):
        fim = self.data_fim or self.data_inicio
        return [self.data_inicio + datetime.timedelta(days=i) for i in range((fim - self.data_inicio).days + 1)]

    def gerar_nome(self):
        return f"Etapa {self.get_etapa_display()} {self.uf} – {self.cidade} – {self.periodo}"

    def clean(self):
        erros = {}
        if self.data_inicio and self.data_fim and self.data_fim < self.data_inicio:
            erros["data_fim"] = "O último dia deve ser igual ou posterior à data de início."
        if self.uf and self.cidade:
            oficial = cidade_oficial(self.uf, self.cidade)
            if oficial is None:
                erros["cidade"] = f"Escolha uma cidade de {self.get_uf_display()}."
            else:
                self.cidade = oficial
        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.data_fim == self.data_inicio:
            self.data_fim = None
        self.ano = self.data_inicio.year
        self.nome = self.gerar_nome()
        super().save(*args, **kwargs)

    def pode_gerenciar(self, usuario):
        return usuario.is_authenticated and (usuario.eh_admin or self.organizadores.filter(pk=usuario.pk).exists())

    def modalidades_por_dia(self):
        """Agrupa as modalidades por dia e indica quais se sobrepõem no horário.

        Retorna um OrderedDict {data: {"modalidades": [...], "simultaneas": [(m1, m2), ...]}}.
        """
        dias = OrderedDict()
        for m in self.modalidades.order_by("data", "hora_inicio"):
            dias.setdefault(m.data, {"modalidades": [], "simultaneas": []})["modalidades"].append(m)
        for info in dias.values():
            mods = info["modalidades"]
            for i, a in enumerate(mods):
                for b in mods[i + 1 :]:
                    if a.hora_inicio < b.hora_fim and b.hora_inicio < a.hora_fim:
                        info["simultaneas"].append((a, b))
        return dias


class ModalidadeEvento(models.Model):
    """Uma modalidade/nível dentro de um evento (ex.: Resgate N1), com dia, horário e parâmetros."""

    evento = models.ForeignKey(Evento, on_delete=models.CASCADE, related_name="modalidades")
    modalidade = models.CharField(max_length=20, choices=Modalidade.choices)
    nivel = models.PositiveSmallIntegerField("nível", choices=NIVEL_CHOICES)

    data = models.DateField()
    hora_inicio = models.TimeField("início")
    hora_fim = models.TimeField("fim")
    pausa_inicio = models.TimeField("início da pausa", null=True, blank=True, help_text="Ex.: almoço (opcional).")
    pausa_fim = models.TimeField("fim da pausa", null=True, blank=True)

    # Rodadas (resgate) / apresentações (artística)
    num_rodadas = models.PositiveSmallIntegerField(
        "nº de rodadas/apresentações", default=3, help_text="Resgate: rodadas por equipe. Artística: normalmente 1."
    )
    duracao_rodada_min = models.PositiveSmallIntegerField("duração de cada rodada/apresentação (min)", default=10)
    intervalo_rodadas_min = models.PositiveSmallIntegerField(
        "intervalo mínimo entre rodadas da mesma equipe (min)", default=30
    )

    # Entrevistas
    tem_entrevista = models.BooleanField(default=True)
    duracao_entrevista_min = models.PositiveSmallIntegerField("duração da entrevista (min)", default=10)
    folga_entrevista_min = models.PositiveSmallIntegerField(
        "folga entre entrevista e rodada (min)", default=15, help_text="Tempo mínimo antes/depois de uma rodada."
    )

    formulario = models.ForeignKey(
        "entrevistas.FormularioEntrevista", on_delete=models.PROTECT, null=True, blank=True,
        verbose_name="formulário de entrevista",
    )
    regra = models.ForeignKey(
        "pontuacao.RegraNotaFinal", on_delete=models.PROTECT, null=True, blank=True,
        verbose_name="regra de nota final",
    )
    ficha_rodada = models.ForeignKey(
        "rodadas.FichaRodada", on_delete=models.PROTECT, null=True, blank=True,
        verbose_name="ficha de rodada", help_text="Parâmetros que o juiz marca em cada rodada (Resgate).",
    )

    class Meta:
        verbose_name = "modalidade do evento"
        verbose_name_plural = "modalidades do evento"
        ordering = ["data", "hora_inicio", "modalidade", "nivel"]
        constraints = [
            models.UniqueConstraint(fields=["evento", "modalidade", "nivel"], name="modalidade_unica_por_evento")
        ]

    def __str__(self):
        return f"{self.get_modalidade_display()} N{self.nivel}"

    @property
    def nome_rodada(self):
        return "Rodada" if self.modalidade == Modalidade.RESGATE else "Apresentação"

    @property
    def nome_arena(self):
        return "Arena" if self.modalidade == Modalidade.RESGATE else "Palco"

    def clean(self):
        erros = {}
        if self.modalidade and self.nivel is not None and self.nivel not in NIVEIS_POR_MODALIDADE[self.modalidade]:
            validos = ", ".join(str(n) for n in NIVEIS_POR_MODALIDADE[self.modalidade])
            erros["nivel"] = f"Níveis válidos para {self.get_modalidade_display()}: {validos}."
        if self.data and self.evento_id and self.data not in self.evento.dias:
            erros["data"] = f"A data deve estar dentro do período do evento ({self.evento.periodo})."
        if self.hora_inicio and self.hora_fim and self.hora_fim <= self.hora_inicio:
            erros["hora_fim"] = "O fim deve ser depois do início."
        if bool(self.pausa_inicio) != bool(self.pausa_fim):
            erros["pausa_fim"] = "Informe início e fim da pausa, ou deixe ambos em branco."
        elif self.pausa_inicio and self.pausa_fim and self.pausa_fim <= self.pausa_inicio:
            erros["pausa_fim"] = "O fim da pausa deve ser depois do início."
        if self.formulario_id and (
            self.formulario.modalidade != self.modalidade
            or not self.formulario.vale_para(self.nivel)
        ):
            erros["formulario"] = "O formulário escolhido não é desta modalidade/nível."
        if self.regra_id and (
            self.regra.modalidade != self.modalidade or not self.regra.vale_para(self.nivel)
        ):
            erros["regra"] = "A regra escolhida não é desta modalidade/nível."
        if self.ficha_rodada_id and (
            self.ficha_rodada.modalidade != self.modalidade or not self.ficha_rodada.vale_para(self.nivel)
        ):
            erros["ficha_rodada"] = "A ficha escolhida não é desta modalidade/nível."
        if erros:
            raise ValidationError(erros)

    # Datas/horas como datetime com fuso, usadas pelo gerador de cronograma.
    def _dt(self, hora):
        return timezone.make_aware(datetime.datetime.combine(self.data, hora)) if hora else None

    @property
    def inicio(self):
        return self._dt(self.hora_inicio)

    @property
    def fim(self):
        return self._dt(self.hora_fim)

    @property
    def pausa(self):
        if self.pausa_inicio and self.pausa_fim:
            return (self._dt(self.pausa_inicio), self._dt(self.pausa_fim))
        return None


class Arena(models.Model):
    """Arena (resgate) ou palco (artística) onde ocorrem as rodadas/apresentações."""

    modalidade_evento = models.ForeignKey(ModalidadeEvento, on_delete=models.CASCADE, related_name="arenas")
    nome = models.CharField(max_length=100)
    juizes = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="arenas_julgadas", blank=True,
                                    verbose_name="juízes")

    class Meta:
        verbose_name = "arena / palco"
        verbose_name_plural = "arenas / palcos"
        ordering = ["modalidade_evento", "nome"]

    def __str__(self):
        return self.nome


class SalaEntrevista(models.Model):
    """Sala de entrevista com avaliadores fixos, exclusiva de uma modalidade."""

    modalidade_evento = models.ForeignKey(ModalidadeEvento, on_delete=models.CASCADE, related_name="salas")
    nome = models.CharField(max_length=100)
    avaliadores = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="salas_entrevista", blank=True)

    class Meta:
        verbose_name = "sala de entrevista"
        verbose_name_plural = "salas de entrevista"
        ordering = ["modalidade_evento", "nome"]

    def __str__(self):
        return self.nome
