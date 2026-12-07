import secrets

from django.conf import settings
from django.core import signing
from django.shortcuts import redirect
from django.urls import reverse

from . import servico

COOKIE_2FA = "obr_2fa"
LEMBRAR_2FA_DIAS = 30
SAL_2FA = "seguranca.2fa"


class AparelhoMiddleware:
    """Dá a cada navegador uma chave aleatória (cookie), usada para liberar o aparelho em um evento."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        chave = request.COOKIES.get(servico.COOKIE_APARELHO, "")
        nova = not (20 <= len(chave) <= 100)
        request.aparelho_chave = secrets.token_urlsafe(32) if nova else chave
        response = self.get_response(request)
        if nova or getattr(request, "renovar_cookie_aparelho", False):
            response.set_cookie(
                servico.COOKIE_APARELHO, request.aparelho_chave, max_age=400 * 24 * 3600, httponly=True,
                samesite="Lax", secure=not settings.DEBUG,
            )
        return response


def lembrete_valido(request, usuario, df):
    valor = request.COOKIES.get(COOKIE_2FA)
    if not valor:
        return False
    try:
        dados = signing.loads(valor, salt=SAL_2FA, max_age=LEMBRAR_2FA_DIAS * 24 * 3600)
    except signing.BadSignature:
        return False
    return dados.get("u") == usuario.pk and dados.get("v") == df.versao


def criar_lembrete(response, usuario, df):
    valor = signing.dumps({"u": usuario.pk, "v": df.versao}, salt=SAL_2FA)
    response.set_cookie(COOKIE_2FA, valor, max_age=LEMBRAR_2FA_DIAS * 24 * 3600, httponly=True, samesite="Lax",
                        secure=not settings.DEBUG)


def precisa_2fa(usuario):
    return servico.ativo() and usuario.is_authenticated and usuario.eh_organizador


class DoisFatoresMiddleware:
    """Administradores e organizadores confirmam o login com o app autenticador (a cada 30 dias por aparelho)."""

    LIVRES = ("/sair/", "/entrar/", "/duas-etapas/", "/static/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, "user", None)
        if usuario is not None and precisa_2fa(usuario) and not request.path.startswith(self.LIVRES):
            if request.session.get("2fa_ok") != usuario.pk:
                from .models import DoisFatores

                df = DoisFatores.objects.filter(usuario=usuario, ativo=True).first()
                if df and lembrete_valido(request, usuario, df):
                    request.session["2fa_ok"] = usuario.pk
                else:
                    destino = "seguranca:2fa_verificar" if df else "seguranca:2fa_configurar"
                    url = reverse(destino)
                    if request.method == "GET" and request.path != "/":
                        url += "?next=" + request.get_full_path()
                    return redirect(url)
        return self.get_response(request)
