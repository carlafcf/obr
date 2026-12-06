from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Papel no sistema", {"fields": ("papel", "avaliador", "pedido")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Papel no sistema", {"fields": ("papel",)}),)
    list_display = ("username", "first_name", "last_name", "email", "papel", "avaliador", "pedido", "is_active")
    list_filter = ("papel", "avaliador", "pedido", "is_active")
