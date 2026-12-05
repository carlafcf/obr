from django.contrib import admin

from .models import ComponenteNota, CriterioDesempate, RegraNotaFinal


class ComponenteInline(admin.TabularInline):
    model = ComponenteNota
    extra = 1


class DesempateInline(admin.TabularInline):
    model = CriterioDesempate
    extra = 1


@admin.register(RegraNotaFinal)
class RegraNotaFinalAdmin(admin.ModelAdmin):
    list_display = ("nome", "modalidade", "nivel", "ano", "ativo")
    list_filter = ("modalidade", "ano", "ativo")
    inlines = [ComponenteInline, DesempateInline]
