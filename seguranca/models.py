"""Segurança: liberação de aparelhos por evento, tentativas, registro de atividade e verificação em duas etapas."""
import datetime
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


class ConfigEvento(models.Model):
    """Regras de segurança de um evento. Criada na primeira vez que alguém precisa dela."""

    evento = models.OneToOneField("eventos.Evento", on_delete=models.CASCADE, related_name="seguranca")
    exigir_liberacao = models.BooleanField(
        "exigir aparelho liberado", default=True,
        help_text="Juízes e avaliadores só abrem fichas em aparelhos liberados pelo organizador.",
    )
    validade = models.DateTimeField(
        "liberação vale até", null=True, blank=True,
        help_text="Em branco: até o fim do último dia do evento.",
    )
    janela_ativa = models.BooleanField(
        "aceitar notas só no horário da modalidade", default=False,
        help_text="Fora do dia e horário da modalidade, só o organizador lança ou altera notas.",
    )
    janela_margem_min = models.PositiveSmallIntegerField("margem (min)", default=30)
    segredo = models.CharField(max_length=64, default=secrets.token_hex, editable=False)
    qr_aberto_ate = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "segurança do evento"
        verbose_name_plural = "segurança dos eventos"

    def __str__(self):
        return f"Segurança · {self.evento}"

    @property
    def validade_efetiva(self):
        if self.validade:
            return self.validade
        fim = self.evento.data_fim or self.evento.data_inicio
        return timezone.make_aware(datetime.datetime.combine(fim, datetime.time(23, 59)))

    @property
    def qr_aberto(self):
        return bool(self.qr_aberto_ate and self.qr_aberto_ate > timezone.now())


def gerar_codigo_pedido():
    alfabeto = "ACDEFGHJKMNPQRTUVWXY34679"  # sem letras/números que se confundem
    return "".join(secrets.choice(alfabeto) for _ in range(4))


class Aparelho(models.Model):
    """Um navegador (identificado por um cookie) de uma pessoa, liberado para um evento."""

    class Status(models.TextChoices):
        PENDENTE = "pendente", "Aguardando aprovação"
        LIBERADO = "liberado", "Liberado"
        RECUSADO = "recusado", "Recusado"
        REVOGADO = "revogado", "Revogado"

    class Metodo(models.TextChoices):
        QR = "qr", "QR code"
        CODIGO = "codigo", "Código de 6 dígitos"
        LISTA = "lista", "Aprovado na lista"

    evento = models.ForeignKey("eventos.Evento", on_delete=models.CASCADE, related_name="aparelhos")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="aparelhos")
    chave_hash = models.CharField(max_length=64, db_index=True)
    descricao = models.CharField("aparelho", max_length=100, blank=True)
    user_agent = models.TextField(blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDENTE)
    metodo = models.CharField(max_length=10, choices=Metodo.choices, blank=True)
    codigo_pedido = models.CharField(max_length=4, default=gerar_codigo_pedido)
    criado_em = models.DateTimeField(auto_now_add=True)
    liberado_em = models.DateTimeField(null=True, blank=True)
    liberado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="+")
    valido_ate = models.DateTimeField(null=True, blank=True)
    encerrado_em = models.DateTimeField(null=True, blank=True)
    encerrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name="+")
    ultimo_uso = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "aparelho"
        verbose_name_plural = "aparelhos"
        ordering = ["-criado_em"]
        constraints = [
            models.UniqueConstraint(fields=["evento", "usuario", "chave_hash"], name="aparelho_unico_por_evento"),
        ]

    def __str__(self):
        return f"{self.usuario} · {self.descricao or 'aparelho'}"

    @property
    def valido(self):
        return self.status == self.Status.LIBERADO and bool(self.valido_ate and self.valido_ate > timezone.now())

    @property
    def expirado(self):
        return self.status == self.Status.LIBERADO and not self.valido

    def liberar(self, metodo, por=None, ate=None):
        self.status = self.Status.LIBERADO
        self.metodo = metodo
        self.liberado_em = timezone.now()
        self.liberado_por = por
        self.valido_ate = ate
        self.encerrado_em = self.encerrado_por = None
        self.save()

    def encerrar(self, status, por):
        self.status = status
        self.encerrado_em = timezone.now()
        self.encerrado_por = por
        self.save(update_fields=["status", "encerrado_em", "encerrado_por"])


class Tentativa(models.Model):
    """Erro de login, de código de liberação ou de verificação em duas etapas (para bloquear abusos)."""

    class Tipo(models.TextChoices):
        LOGIN = "login", "Login"
        LIBERACAO = "liberacao", "Código de liberação"
        DOIS_FATORES = "2fa", "Verificação em duas etapas"

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    chave = models.CharField(max_length=150, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-criado_em"]


class Atividade(models.Model):
    """Registro de quem fez o quê, de qual aparelho e IP. Alguns registros vêm com alerta."""

    class Tipo(models.TextChoices):
        LOGIN = "login", "Entrou no sistema"
        LOGIN_FALHOU = "login_falhou", "Errou a senha"
        LOGIN_BLOQUEADO = "login_bloqueado", "Login bloqueado"
        PEDIDO = "pedido", "Pediu liberação"
        LIBERADO = "liberado", "Aparelho liberado"
        RECUSADO = "recusado", "Pedido recusado"
        REVOGADO = "revogado", "Aparelho revogado"
        CODIGO_ERRADO = "codigo_errado", "Errou o código de liberação"
        NOTA = "nota", "Nota salva"
        ALTERACAO = "alteracao", "Nota alterada"
        BLOQUEIO = "bloqueio", "Ação bloqueada"
        DOIS_FATORES = "2fa", "Verificação em duas etapas"
        CONFIG = "config", "Configuração alterada"

    evento = models.ForeignKey("eventos.Evento", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="atividades")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="+")
    aparelho = models.ForeignKey(Aparelho, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    descricao = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    navegador = models.CharField(max_length=100, blank=True)
    alerta = models.CharField(max_length=300, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "atividade"
        verbose_name_plural = "atividades"


class DoisFatores(models.Model):
    """Verificação em duas etapas por app autenticador (TOTP), para administradores e organizadores."""

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dois_fatores")
    segredo = models.CharField(max_length=64)
    ativo = models.BooleanField(default=False)
    ativado_em = models.DateTimeField(null=True, blank=True)
    ultimo_passo = models.BigIntegerField(default=0)
    codigos_recuperacao = models.JSONField(default=list, blank=True)
    versao = models.PositiveIntegerField(default=1, help_text="Muda ao redefinir: desfaz os aparelhos lembrados.")

    class Meta:
        verbose_name = "verificação em duas etapas"
        verbose_name_plural = "verificações em duas etapas"

    def __str__(self):
        return f"2FA · {self.usuario}"
