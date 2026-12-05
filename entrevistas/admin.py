from django.contrib import admin

from .models import FormularioEntrevista, Pergunta


class PerguntaInline(admin.TabularInline):
    model = Pergunta
    extra = 1


@admin.register(FormularioEntrevista)
class FormularioEntrevistaAdmin(admin.ModelAdmin):
    list_display = ("nome", "modalidade", "nivel", "ano", "ativo")
    list_filter = ("modalidade", "nivel", "ano", "ativo")
    inlines = [PerguntaInline]
