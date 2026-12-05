from django.urls import path

from . import views

app_name = "pontuacao"

urlpatterns = [
    path("", views.RegraLista.as_view(), name="lista"),
    path("nova/", views.RegraCriar.as_view(), name="criar"),
    path("<int:pk>/", views.RegraEditar.as_view(), name="editar"),
    path("<int:pk>/excluir/", views.RegraExcluir.as_view(), name="excluir"),
    path("<int:pk>/duplicar/", views.RegraDuplicar.as_view(), name="duplicar"),
    path("<int:pk>/ativo/", views.RegraAlternarAtivo.as_view(), name="alternar_ativo"),
    path("tipos-desempate/novo/", views.TipoDesempateCriar.as_view(), name="tipo_desempate_criar"),
]
