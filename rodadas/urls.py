from django.urls import path

from . import views, views_admin

app_name = "rodadas"

m = "eventos/<int:evento_pk>/modalidades/<int:modalidade_pk>/rodadas/"

urlpatterns = [
    path("administracao/fichas/", views_admin.FichaLista.as_view(), name="fichas"),
    path("administracao/fichas/nova/", views_admin.FichaCriar.as_view(), name="ficha_criar"),
    path("administracao/fichas/<int:pk>/", views_admin.FichaEditar.as_view(), name="ficha_editar"),
    path("administracao/fichas/<int:pk>/excluir/", views_admin.FichaExcluir.as_view(), name="ficha_excluir"),
    path("administracao/fichas/<int:pk>/duplicar/", views_admin.FichaDuplicar.as_view(), name="ficha_duplicar"),
    path("administracao/fichas/<int:pk>/ativo/", views_admin.FichaAlternarAtivo.as_view(), name="ficha_ativo"),
    # Juiz
    path("avaliar/arena/<int:arena_pk>/", views.ArenaRodadas.as_view(), name="arena"),
    path("avaliar/arena/<int:arena_pk>/equipe/<int:equipe_pk>/rodada/<int:numero>/", views.Pontuar.as_view(),
         name="pontuar"),
    # Organizador
    path(m, views.Resultados.as_view(), name="resultados"),
    path(m + "exportar/", views.Exportar.as_view(), name="exportar"),
    path(m + "<int:pk>/", views.Detalhe.as_view(), name="detalhe"),
    path(m + "<int:pk>/editar/", views.Editar.as_view(), name="editar"),
]
