from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Usuário do sistema com um papel (admin, organizador ou avaliador)."""

    class Papel(models.TextChoices):
        ADMIN = "admin", "Administrador do sistema"
        ORGANIZADOR = "organizador", "Organizador de evento"
        AVALIADOR = "avaliador", "Avaliador / Juiz"

    papel = models.CharField(max_length=20, choices=Papel.choices, default=Papel.AVALIADOR)

    class Meta:
        verbose_name = "usuário"
        verbose_name_plural = "usuários"
        ordering = ["first_name", "username"]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def eh_admin(self):
        return self.is_superuser or self.papel == self.Papel.ADMIN

    @property
    def eh_organizador(self):
        return self.eh_admin or self.papel == self.Papel.ORGANIZADOR
