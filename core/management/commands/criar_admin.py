"""Cria o administrador inicial a partir de variáveis de ambiente, se ainda não existir.

Variáveis: DJANGO_ADMIN_USUARIO, DJANGO_ADMIN_SENHA e (opcional) DJANGO_ADMIN_EMAIL.
Sem elas, não faz nada. Nunca altera a senha de um usuário que já existe.
"""
import os

from django.core.management.base import BaseCommand

from core.models import Usuario


class Command(BaseCommand):
    help = "Cria o administrador inicial a partir de variáveis de ambiente."

    def handle(self, *args, **opts):
        usuario = os.environ.get("DJANGO_ADMIN_USUARIO")
        senha = os.environ.get("DJANGO_ADMIN_SENHA")
        if not usuario or not senha:
            self.stdout.write("criar_admin: DJANGO_ADMIN_USUARIO/DJANGO_ADMIN_SENHA não definidas; nada a fazer.")
            return
        if Usuario.objects.filter(username=usuario).exists():
            self.stdout.write(f"criar_admin: usuário '{usuario}' já existe; nada a fazer.")
            return
        Usuario.objects.create_superuser(
            username=usuario,
            email=os.environ.get("DJANGO_ADMIN_EMAIL", ""),
            password=senha,
            papel=Usuario.Papel.ADMIN,
        )
        self.stdout.write(self.style.SUCCESS(f"criar_admin: administrador '{usuario}' criado."))
