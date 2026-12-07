from django.core.management.base import BaseCommand, CommandError

from core.models import Usuario
from seguranca.models import DoisFatores


class Command(BaseCommand):
    help = "Redefine a verificação em duas etapas de um usuário (ex.: perdeu o celular e os códigos de recuperação)."

    def add_arguments(self, parser):
        parser.add_argument("login")

    def handle(self, *args, **opts):
        try:
            usuario = Usuario.objects.get(username=opts["login"])
        except Usuario.DoesNotExist:
            raise CommandError(f"Usuário “{opts['login']}” não encontrado.")
        for df in DoisFatores.objects.filter(usuario=usuario):
            df.ativo, df.versao, df.codigos_recuperacao = False, df.versao + 1, []
            df.save()
        self.stdout.write(self.style.SUCCESS(f"{usuario} vai cadastrar o app autenticador no próximo acesso."))
