from django.contrib import admin

from .models import Aparelho, Atividade, ConfigEvento


@admin.register(Aparelho)
class AparelhoAdmin(admin.ModelAdmin):
    list_display = ["usuario", "evento", "descricao", "status", "valido_ate"]
    list_filter = ["status", "evento"]


@admin.register(Atividade)
class AtividadeAdmin(admin.ModelAdmin):
    list_display = ["criado_em", "usuario", "tipo", "descricao", "alerta", "ip"]
    list_filter = ["tipo"]


admin.site.register(ConfigEvento)
