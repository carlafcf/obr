from django.contrib import admin

from .models import Arena, Evento, ModalidadeEvento, SalaEntrevista


class ModalidadeInline(admin.TabularInline):
    model = ModalidadeEvento
    extra = 0
    fields = ("modalidade", "nivel", "data", "hora_inicio", "hora_fim")


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    list_display = ("nome", "etapa", "uf", "ano", "publicado")
    list_filter = ("etapa", "ano", "publicado")
    filter_horizontal = ("organizadores",)
    inlines = [ModalidadeInline]


class ArenaInline(admin.TabularInline):
    model = Arena
    extra = 0


class SalaInline(admin.TabularInline):
    model = SalaEntrevista
    extra = 0


@admin.register(ModalidadeEvento)
class ModalidadeEventoAdmin(admin.ModelAdmin):
    list_display = ("__str__", "evento", "data", "hora_inicio", "hora_fim")
    list_filter = ("modalidade", "nivel", "evento")
    inlines = [ArenaInline, SalaInline]
