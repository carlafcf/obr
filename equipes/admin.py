from django.contrib import admin

from .models import Equipe


@admin.register(Equipe)
class EquipeAdmin(admin.ModelAdmin):
    list_display = ("nome", "modalidade_evento", "escola", "cidade", "uf")
    list_filter = ("modalidade_evento__evento", "modalidade_evento")
    search_fields = ("nome", "escola")
