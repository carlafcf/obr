from django.urls import path

from . import views

app_name = "seguranca"

urlpatterns = [
    path("liberar/<int:evento_pk>/", views.Liberar.as_view(), name="liberar"),
    path("liberar/<int:evento_pk>/situacao/", views.SituacaoLiberacao.as_view(), name="situacao"),
    path("eventos/<int:evento_pk>/seguranca/", views.SegurancaEvento.as_view(), name="evento"),
    path("eventos/<int:evento_pk>/seguranca/qr/", views.ProjetarQR.as_view(), name="qr"),
    path("eventos/<int:evento_pk>/seguranca/qr/codigo/", views.CodigoQR.as_view(), name="qr_codigo"),
    path("eventos/<int:evento_pk>/seguranca/qr/fechar/", views.FecharQR.as_view(), name="qr_fechar"),
    path("eventos/<int:evento_pk>/seguranca/aparelhos/<int:pk>/<str:acao>/", views.AcaoAparelho.as_view(),
         name="aparelho_acao"),
    path("eventos/<int:evento_pk>/seguranca/revogar/", views.RevogarTodos.as_view(), name="revogar_todos"),
    path("administracao/seguranca/", views.SegurancaAdmin.as_view(), name="admin"),
    path("administracao/seguranca/desbloquear/", views.Desbloquear.as_view(), name="desbloquear"),
    path("administracao/seguranca/2fa/<int:pk>/redefinir/", views.Redefinir2FA.as_view(), name="redefinir_2fa"),
    path("duas-etapas/configurar/", views.Configurar2FA.as_view(), name="2fa_configurar"),
    path("duas-etapas/verificar/", views.Verificar2FA.as_view(), name="2fa_verificar"),
]
