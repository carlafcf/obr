from django.urls import path

from . import views

app_name = "cronograma"

base = "<int:evento_pk>/modalidades/<int:modalidade_pk>/cronograma/"

urlpatterns = [
    path("<int:evento_pk>/cronograma/", views.CronogramaEvento.as_view(), name="evento"),
    path(base, views.CronogramaModalidade.as_view(), name="modalidade"),
    path(base + "exportar.xlsx", views.CronogramaExportar.as_view(), name="exportar"),
    path(base + "horario/<int:pk>/", views.SlotEditar.as_view(), name="slot_editar"),
]
