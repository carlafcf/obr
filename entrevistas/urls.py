from django.urls import path

from . import views

app_name = "entrevistas"

urlpatterns = [
    path("", views.FormularioLista.as_view(), name="lista"),
    path("novo/", views.FormularioCriar.as_view(), name="criar"),
    path("<int:pk>/", views.FormularioEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.FormularioExcluir.as_view(), name="excluir"),
    path("<int:pk>/duplicar/", views.FormularioDuplicar.as_view(), name="duplicar"),
    path("<int:pk>/ativo/", views.FormularioAlternarAtivo.as_view(), name="alternar_ativo"),
]
