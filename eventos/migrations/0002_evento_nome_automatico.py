import datetime

from django.db import migrations, models


def preencher(apps, schema_editor):
    Evento = apps.get_model("eventos", "Evento")
    etapas = {"estadual": "Estadual", "regional": "Regional"}
    for e in Evento.objects.all():
        datas = list(e.modalidades.order_by("data").values_list("data", flat=True))
        e.data_inicio = datas[0] if datas else datetime.date.today()
        e.data_fim = datas[-1] if datas and datas[-1] != datas[0] else None
        e.uf = (e.uf or "")[:2].upper()
        e.ano = e.data_inicio.year
        periodo = f"{e.data_inicio:%d/%m/%Y}"
        e.nome = f"Etapa {etapas.get(e.etapa, e.etapa)} {e.uf} – {e.cidade} – {periodo}"
        e.save()


class Migration(migrations.Migration):
    dependencies = [("eventos", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="evento", name="data_inicio", field=models.DateField("data", null=True)
        ),
        migrations.AddField(
            model_name="evento",
            name="data_fim",
            field=models.DateField(
                "último dia", blank=True, null=True, help_text="Preencha apenas se o evento durar mais de um dia."
            ),
        ),
        migrations.RunPython(preencher, migrations.RunPython.noop),
        migrations.AlterField(model_name="evento", name="data_inicio", field=models.DateField("data")),
        migrations.AlterField(
            model_name="evento",
            name="nome",
            field=models.CharField(
                editable=False, help_text="Gerado a partir de etapa, UF, cidade e data.", max_length=250
            ),
        ),
        migrations.AlterField(
            model_name="evento", name="ano", field=models.PositiveSmallIntegerField(editable=False)
        ),
        migrations.AlterField(model_name="evento", name="cidade", field=models.CharField(max_length=100)),
        migrations.AlterField(
            model_name="evento",
            name="local",
            field=models.CharField("local (opcional)", blank=True, help_text="Ex.: Ginásio da UFCG.", max_length=200),
        ),
        migrations.AlterModelOptions(
            name="evento",
            options={"ordering": ["-data_inicio", "uf"], "verbose_name": "evento", "verbose_name_plural": "eventos"},
        ),
    ]
