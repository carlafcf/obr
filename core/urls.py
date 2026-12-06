from django.urls import path

from . import views, views_acesso

app_name = "core"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("administracao/", views.administracao, name="administracao"),
    path("administracao/usuarios/", views.UsuarioLista.as_view(), name="usuarios"),
    path("administracao/usuarios/novo/", views.UsuarioCriar.as_view(), name="usuario_criar"),
    path("administracao/usuarios/<int:pk>/", views.UsuarioEditar.as_view(), name="usuario_editar"),
    path("cadastro/", views_acesso.Cadastro.as_view(), name="cadastro"),
    path("avaliadores/", views_acesso.Avaliadores.as_view(), name="avaliadores"),
    path("avaliadores/<int:pk>/remover/", views_acesso.RemoverAvaliador.as_view(), name="avaliador_remover"),
    path("pedidos/<int:pk>/<str:acao>/", views_acesso.ResponderPedido.as_view(), name="pedido_responder"),
]
