"""Regras com vários níveis, fonte "Outro" nos componentes e tipos de desempate cadastráveis."""
from django.db import migrations, models
import django.db.models.deletion

NIVEIS = {"artistica": [1, 2], "resgate": [0, 1, 2]}

# codigo, nome, modalidades, ordem
TIPOS = [
    ("maior_rodada", "Maior nota em uma única rodada", ["resgate"], 1),
    ("segunda_rodada", "Maior segunda melhor nota de rodada", ["resgate"], 2),
    ("menor_tempo", "Menor tempo total nas rodadas consideradas", ["resgate"], 3),
    ("menor_tempo_melhor", "Menor tempo na melhor rodada", ["resgate"], 4),
    ("maior_apresentacao", "Maior nota na apresentação", ["artistica"], 5),
    ("maior_entrevista", "Maior nota na entrevista", ["artistica"], 6),
]


def nivel_para_niveis(apps, schema_editor):
    Regra = apps.get_model("pontuacao", "RegraNotaFinal")
    for r in Regra.objects.all():
        r.niveis = [r.nivel] if r.nivel is not None else NIVEIS.get(r.modalidade, [])
        r.save(update_fields=["niveis"])


def niveis_para_nivel(apps, schema_editor):
    Regra = apps.get_model("pontuacao", "RegraNotaFinal")
    for r in Regra.objects.all():
        r.nivel = r.niveis[0] if len(r.niveis) == 1 else None
        r.save(update_fields=["nivel"])


def criar_tipos(apps, schema_editor):
    Tipo = apps.get_model("pontuacao", "TipoDesempate")
    Criterio = apps.get_model("pontuacao", "CriterioDesempate")
    por_codigo = {}
    for codigo, nome, modalidades, ordem in TIPOS:
        por_codigo[codigo] = Tipo.objects.create(codigo=codigo, nome=nome, modalidades=modalidades, ordem=ordem)
    for c in Criterio.objects.all():
        c.tipo_ref = por_codigo.get(c.tipo) or por_codigo["maior_rodada"]
        c.save(update_fields=["tipo_ref"])


def tipos_para_texto(apps, schema_editor):
    Criterio = apps.get_model("pontuacao", "CriterioDesempate")
    for c in Criterio.objects.select_related("tipo_ref"):
        c.tipo = c.tipo_ref.codigo or "maior_rodada"
        c.save(update_fields=["tipo"])


class Migration(migrations.Migration):
    dependencies = [("pontuacao", "0002_modalidade_ordem_alfabetica")]

    operations = [
        # Níveis
        migrations.AddField(
            model_name="regranotafinal", name="niveis",
            field=models.JSONField(default=list, help_text="Níveis em que a regra vale.", verbose_name="níveis"),
        ),
        migrations.RunPython(nivel_para_niveis, niveis_para_nivel),
        migrations.RemoveField(model_name="regranotafinal", name="nivel"),
        migrations.AlterModelOptions(
            name="regranotafinal",
            options={"ordering": ["-ano", "modalidade", "nome"], "verbose_name": "regra de nota final",
                     "verbose_name_plural": "regras de nota final"},
        ),
        # Fonte "Outro"
        migrations.AlterField(
            model_name="componentenota", name="fonte",
            field=models.CharField(choices=[("rodadas", "Rodadas"), ("apresentacao", "Apresentação"),
                                            ("entrevista", "Entrevista"), ("outro", "Outro")], max_length=20),
        ),
        migrations.AddField(
            model_name="componentenota", name="fonte_nome",
            field=models.CharField(blank=True, help_text="Usado quando a fonte é “Outro”.", max_length=80,
                                   verbose_name="nome da fonte"),
        ),
        # Tipos de desempate
        migrations.CreateModel(
            name="TipoDesempate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nome", models.CharField(max_length=120, unique=True)),
                ("modalidades", models.JSONField(default=list, help_text="Modalidades em que o tipo aparece.")),
                ("codigo", models.SlugField(blank=True, editable=False, max_length=40, null=True, unique=True,
                                            verbose_name="código")),
                ("ordem", models.PositiveSmallIntegerField(default=100)),
            ],
            options={"verbose_name": "tipo de desempate", "verbose_name_plural": "tipos de desempate",
                     "ordering": ["ordem", "nome"]},
        ),
        migrations.AddField(
            model_name="criteriodesempate", name="tipo_ref",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="criterios", to="pontuacao.tipodesempate"),
        ),
        migrations.RunPython(criar_tipos, tipos_para_texto),
        migrations.RemoveField(model_name="criteriodesempate", name="tipo"),
        migrations.RenameField(model_name="criteriodesempate", old_name="tipo_ref", new_name="tipo"),
        migrations.AlterField(
            model_name="criteriodesempate", name="tipo",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="criterios",
                                    to="pontuacao.tipodesempate"),
        ),
    ]
