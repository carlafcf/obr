"""Papel deixa de incluir "avaliador": vira a marcação `avaliador`, feita por um organizador."""
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def avaliador_para_flag(apps, schema_editor):
    Usuario = apps.get_model("core", "Usuario")
    Usuario.objects.filter(papel="avaliador").update(papel="usuario", avaliador=True)


def flag_para_avaliador(apps, schema_editor):
    Usuario = apps.get_model("core", "Usuario")
    Usuario.objects.filter(papel="usuario").update(papel="avaliador")


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="usuario", name="avaliador",
            field=models.BooleanField(default=False, help_text="Pode ser colocado(a) nas salas de entrevista.",
                                      verbose_name="avaliador(a)"),
        ),
        migrations.AddField(model_name="usuario", name="avaliador_desde", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(
            model_name="usuario", name="avaliador_marcado_por",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                                    to=settings.AUTH_USER_MODEL, verbose_name="marcado(a) como avaliador(a) por"),
        ),
        migrations.AddField(
            model_name="usuario", name="pedido",
            field=models.CharField(blank=True, choices=[("organizador", "Ser organizador de evento"),
                                                        ("avaliador", "Ser avaliador(a)")],
                                   max_length=20, verbose_name="pedido de acesso"),
        ),
        migrations.AddField(model_name="usuario", name="pedido_em", field=models.DateTimeField(blank=True, null=True)),
        migrations.AlterField(
            model_name="usuario", name="papel",
            field=models.CharField(choices=[("admin", "Administrador do sistema"), ("organizador", "Organizador de evento"),
                                            ("avaliador", "Avaliador / Juiz"), ("usuario", "Usuário")],
                                   default="usuario", max_length=20),
        ),
        migrations.RunPython(avaliador_para_flag, flag_para_avaliador),
        migrations.AlterField(
            model_name="usuario", name="papel",
            field=models.CharField(choices=[("admin", "Administrador do sistema"), ("organizador", "Organizador de evento"),
                                            ("usuario", "Usuário")],
                                   default="usuario", max_length=20),
        ),
        migrations.AlterModelOptions(
            name="usuario",
            options={"ordering": ["first_name", "last_name", "username"], "verbose_name": "usuário",
                     "verbose_name_plural": "usuários"},
        ),
    ]
