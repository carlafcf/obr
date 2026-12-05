from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("administracao/", views.administracao, name="administracao"),
    path("administracao/usuarios/", views.UsuarioLista.as_view(), name="usuarios"),
    path("administracao/usuarios/novo/", views.UsuarioCriar.as_view(), name="usuario_criar"),
    path("administracao/usuarios/<int:pk>/", views.UsuarioEditar.as_view(), name="usuario_editar"),
]
