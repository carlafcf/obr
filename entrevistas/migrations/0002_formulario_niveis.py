from django.db import migrations, models

NIVEIS = {"resgate": [0, 1, 2], "artistica": [1, 2]}


def nivel_para_niveis(apps, schema_editor):
    Formulario = apps.get_model("entrevistas", "FormularioEntrevista")
    for f in Formulario.objects.all():
        f.niveis = [f.nivel] if f.nivel is not None else NIVEIS.get(f.modalidade, [])
        f.save(update_fields=["niveis"])


class Migration(migrations.Migration):
    dependencies = [("entrevistas", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="formularioentrevista",
            name="niveis",
            field=models.JSONField(default=list, help_text="Níveis em que o formulário é usado.", verbose_name="níveis"),
        ),
        migrations.RunPython(nivel_para_niveis, migrations.RunPython.noop),
        migrations.RemoveField(model_name="formularioentrevista", name="nivel"),
        migrations.AlterModelOptions(
            name="formularioentrevista",
            options={
                "ordering": ["-ano", "modalidade", "nome"],
                "verbose_name": "formulário de entrevista",
                "verbose_name_plural": "formulários de entrevista",
            },
        ),
        migrations.AlterField(
            model_name="formularioentrevista",
            name="modalidade",
            field=models.CharField(choices=[("artistica", "Artística"), ("resgate", "Resgate")], max_length=20),
        ),
    ]
