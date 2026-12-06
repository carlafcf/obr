from django.urls import path

from . import views

app_name = "avaliacoes"

urlpatterns = [
    path("avaliar/", views.MinhasSalas.as_view(), name="minhas_salas"),
    path("avaliar/sala/<int:sala_pk>/", views.SalaEquipes.as_view(), name="sala"),
    path("avaliar/sala/<int:sala_pk>/equipe/<int:equipe_pk>/", views.Avaliar.as_view(), name="avaliar"),
    path("eventos/<int:evento_pk>/modalidades/<int:modalidade_pk>/entrevistas/", views.Resultados.as_view(),
         name="resultados"),
    path("eventos/<int:evento_pk>/modalidades/<int:modalidade_pk>/entrevistas/exportar/",
         views.ExportarResultados.as_view(), name="exportar"),
    path("eventos/<int:evento_pk>/modalidades/<int:modalidade_pk>/entrevistas/equipe/<int:equipe_pk>/",
         views.ResultadoEquipe.as_view(), name="resultado_equipe"),
    path("eventos/<int:evento_pk>/modalidades/<int:modalidade_pk>/entrevistas/avaliacao/<int:pk>/reabrir/",
         views.ReabrirAvaliacao.as_view(), name="reabrir"),
]
