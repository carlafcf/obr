from django.urls import path

from . import views

app_name = "eventos"

urlpatterns = [
    path("", views.EventoLista.as_view(), name="lista"),
    path("novo/", views.EventoCriar.as_view(), name="criar"),
    path("municipios/", views.municipios, name="municipios"),
    path("<int:evento_pk>/", views.EventoDetalhe.as_view(), name="detalhe"),
    path("<int:evento_pk>/editar/", views.EventoEditar.as_view(), name="editar"),
    path("<int:evento_pk>/excluir/", views.EventoExcluir.as_view(), name="excluir"),
    path("<int:evento_pk>/modalidades/nova/", views.ModalidadeCriar.as_view(), name="modalidade_criar"),
    path("<int:evento_pk>/modalidades/<int:modalidade_pk>/editar/", views.ModalidadeEditar.as_view(), name="modalidade_editar"),
    path("<int:evento_pk>/modalidades/<int:modalidade_pk>/excluir/", views.ModalidadeExcluir.as_view(), name="modalidade_excluir"),
]
