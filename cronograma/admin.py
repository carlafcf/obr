from django.contrib import admin

from .models import Slot


@admin.register(Slot)
class SlotAdmin(admin.ModelAdmin):
    list_display = ("equipe", "tipo", "numero", "arena", "sala", "inicio", "fim")
    list_filter = ("modalidade_evento", "tipo")
