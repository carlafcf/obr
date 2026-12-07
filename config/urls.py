from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from seguranca.views import Entrar

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("entrar/", Entrar.as_view(), name="login"),
    path("sair/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("core.urls")),
    path("administracao/formularios/", include("entrevistas.urls")),
    path("administracao/regras/", include("pontuacao.urls")),
    path("eventos/", include("eventos.urls")),
    path("eventos/", include("equipes.urls")),
    path("eventos/", include("cronograma.urls")),
    path("", include("avaliacoes.urls")),
    path("", include("rodadas.urls")),
    path("", include("seguranca.urls")),
]
