from django.contrib import admin

from .models import Avaliacao, Resposta


class RespostaInline(admin.TabularInline):
    model = Resposta
    extra = 0


@admin.register(Avaliacao)
class AvaliacaoAdmin(admin.ModelAdmin):
    list_display = ("equipe", "avaliador", "tipo", "status", "total", "maximo", "atualizada_em")
    list_filter = ("tipo", "status")
    inlines = [RespostaInline]
