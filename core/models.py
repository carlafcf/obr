from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Usuario(AbstractUser):
    """Usuário do sistema.

    * `papel`: o que a pessoa pode administrar. Só o administrador muda o papel de alguém.
    * `avaliador`: se a pessoa pode ser colocada nas salas de entrevista. Quem marca é um
      organizador (ou o administrador). Vale para qualquer papel.
    * `pedido`: o que a pessoa pediu ao se cadastrar, até alguém aprovar ou recusar.
    """

    class Papel(models.TextChoices):
        ADMIN = "admin", "Administrador do sistema"
        ORGANIZADOR = "organizador", "Organizador de evento"
        USUARIO = "usuario", "Usuário"

    class Pedido(models.TextChoices):
        ORGANIZADOR = "organizador", "Ser organizador de evento"
        AVALIADOR = "avaliador", "Ser avaliador(a)"

    papel = models.CharField(max_length=20, choices=Papel.choices, default=Papel.USUARIO)
    avaliador = models.BooleanField("avaliador(a)", default=False, help_text="Pode ser colocado(a) nas salas de entrevista.")
    avaliador_marcado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name="marcado(a) como avaliador(a) por",
    )
    avaliador_desde = models.DateTimeField(null=True, blank=True)
    pedido = models.CharField("pedido de acesso", max_length=20, choices=Pedido.choices, blank=True)
    pedido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "usuário"
        verbose_name_plural = "usuários"
        ordering = ["first_name", "last_name", "username"]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def eh_admin(self):
        return self.is_superuser or self.papel == self.Papel.ADMIN

    @property
    def eh_organizador(self):
        return self.eh_admin or self.papel == self.Papel.ORGANIZADOR

    @property
    def sem_acesso(self):
        """Ainda não tem nenhuma função no sistema."""
        return not self.eh_organizador and not self.avaliador

    def iniciais(self):
        return ((self.first_name[:1] + self.last_name[:1]) or self.username[:1]).upper()

    def marcar_avaliador(self, por):
        self.avaliador = True
        self.avaliador_marcado_por = por
        self.avaliador_desde = timezone.now()
        if self.pedido == self.Pedido.AVALIADOR:
            self.pedido = ""
        self.save(update_fields=["avaliador", "avaliador_marcado_por", "avaliador_desde", "pedido"])

    def desmarcar_avaliador(self):
        self.avaliador = False
        self.avaliador_marcado_por = None
        self.avaliador_desde = None
        self.save(update_fields=["avaliador", "avaliador_marcado_por", "avaliador_desde"])

    def definir_papel(self, papel):
        self.papel = papel
        if papel in (self.Papel.ORGANIZADOR, self.Papel.ADMIN) and self.pedido == self.Pedido.ORGANIZADOR:
            self.pedido = ""
        self.save(update_fields=["papel", "pedido"])
