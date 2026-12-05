from django.urls import path

from . import views

app_name = "equipes"

base = "<int:evento_pk>/modalidades/<int:modalidade_pk>/equipes/"

urlpatterns = [
    path(base, views.EquipeLista.as_view(), name="lista"),
    path(base + "nova/", views.EquipeCriar.as_view(), name="criar"),
    path(base + "<int:pk>/", views.EquipeEditar.as_view(), name="editar"),
    path(base + "<int:pk>/excluir/", views.EquipeExcluir.as_view(), name="excluir"),
    path(base + "importar/", views.ImportarEquipes.as_view(), name="importar"),
    path(base + "modelo.xlsx", views.ModeloPlanilha.as_view(), name="modelo"),
]
