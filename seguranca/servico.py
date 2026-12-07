"""Regras de segurança usadas pelas telas de avaliação, de login e do organizador."""
import datetime
import hashlib
import hmac
import secrets
import time

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from .models import Aparelho, Atividade, ConfigEvento, Tentativa

COOKIE_APARELHO = "obr_aparelho"
PASSO_QR = 30  # o código muda a cada 30 s; vale por 60 a 90 s (dá tempo de abrir o link)
QR_ABERTO_POR = datetime.timedelta(minutes=2)  # a tela do QR precisa estar aberta para os códigos valerem

# Limites de tentativas: (erros, janela). Passou disso, bloqueia até a janela esvaziar.
LIMITES = {
    Tentativa.Tipo.LOGIN: (5, datetime.timedelta(minutes=15)),
    Tentativa.Tipo.LIBERACAO: (5, datetime.timedelta(minutes=15)),
    Tentativa.Tipo.DOIS_FATORES: (5, datetime.timedelta(minutes=15)),
}
LIMITE_POR_IP = (50, datetime.timedelta(minutes=15))  # muita gente usa o mesmo wi-fi no evento


def ativo():
    return getattr(settings, "OBR_SEGURANCA", True)


# ------------------------------------------------------------------ requisição

def ip_de(request):
    ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip()
    return ip or request.META.get("REMOTE_ADDR") or None


def descrever_aparelho(ua):
    ua = ua or ""
    if "iPhone" in ua:
        so = "iPhone"
    elif "iPad" in ua:
        so = "iPad"
    elif "Android" in ua:
        so = "Android"
    elif "Windows" in ua:
        so = "Windows"
    elif "Mac OS X" in ua or "Macintosh" in ua:
        so = "Mac"
    elif "Linux" in ua:
        so = "Linux"
    else:
        so = "Aparelho"
    for marca, nome in (("SamsungBrowser", "Samsung Internet"), ("Edg", "Edge"), ("OPR", "Opera"),
                        ("Firefox", "Firefox"), ("FxiOS", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"),
                        ("Safari", "Safari")):
        if marca in ua:
            return f"{so} · {nome}"
    return so


def chave_aparelho(request):
    return getattr(request, "aparelho_chave", "") or request.COOKIES.get(COOKIE_APARELHO, "")


def hash_chave(chave):
    return hashlib.sha256(chave.encode()).hexdigest()


# ------------------------------------------------------------------ configuração do evento

def config_de(evento):
    config, _ = ConfigEvento.objects.get_or_create(evento=evento)
    config.evento = evento
    return config


def eh_gestor(usuario, evento):
    return evento.pode_gerenciar(usuario)


def funcoes_no_evento(usuario, evento):
    """Arenas e salas do evento em que a pessoa julga ou avalia."""
    from eventos.models import Arena, SalaEntrevista

    arenas = Arena.objects.filter(juizes=usuario, modalidade_evento__evento=evento).select_related("modalidade_evento")
    salas = SalaEntrevista.objects.filter(avaliadores=usuario, modalidade_evento__evento=evento).select_related(
        "modalidade_evento")
    return [f"{a.modalidade_evento} · {a.nome}" for a in arenas] + [
        f"{s.modalidade_evento} · {s.nome}" for s in salas]


# ------------------------------------------------------------------ código rotativo (QR)

def codigo_rotativo(config, passo=None):
    passo = int(time.time() // PASSO_QR) if passo is None else passo
    msg = f"{config.evento_id}:{config.segredo}:{passo}".encode()
    valor = int.from_bytes(hmac.new(settings.SECRET_KEY.encode(), msg, hashlib.sha256).digest()[:4], "big")
    return f"{valor % 1_000_000:06d}"


def segundos_restantes():
    return PASSO_QR - int(time.time()) % PASSO_QR


def conferir_codigo(config, codigo):
    codigo = "".join(c for c in (codigo or "") if c.isdigit())
    if len(codigo) != 6 or not config.qr_aberto:
        return False
    agora = int(time.time() // PASSO_QR)
    return any(hmac.compare_digest(codigo, codigo_rotativo(config, p)) for p in (agora, agora - 1, agora - 2))


def manter_qr_aberto(config):
    config.qr_aberto_ate = timezone.now() + QR_ABERTO_POR
    config.save(update_fields=["qr_aberto_ate"])


# ------------------------------------------------------------------ tentativas

def bloqueado(tipo, chave, ip=None):
    """Minutos até liberar, ou 0 se não está bloqueado."""
    maximo, janela = LIMITES[tipo]
    desde = timezone.now() - janela
    erros = Tentativa.objects.filter(tipo=tipo, chave=chave.lower(), criado_em__gte=desde).order_by("criado_em")
    primeira = None
    if erros.count() >= maximo:
        primeira = erros[erros.count() - maximo].criado_em
    elif ip:
        max_ip, janela_ip = LIMITE_POR_IP
        por_ip = Tentativa.objects.filter(tipo=tipo, ip=ip, criado_em__gte=timezone.now() - janela_ip)
        if por_ip.count() >= max_ip:
            primeira = por_ip.order_by("-criado_em")[max_ip - 1].criado_em
            janela = janela_ip
    if not primeira:
        return 0
    falta = (primeira + janela - timezone.now()).total_seconds()
    return max(1, int(falta // 60) + (1 if falta % 60 else 0))


def registrar_erro(tipo, chave, ip=None):
    Tentativa.objects.create(tipo=tipo, chave=chave.lower(), ip=ip)


def limpar_erros(tipo, chave):
    Tentativa.objects.filter(tipo=tipo, chave=chave.lower()).delete()


# ------------------------------------------------------------------ aparelho

def aparelho_atual(request, evento, status=None):
    chave = chave_aparelho(request)
    if not chave or not request.user.is_authenticated:
        return None
    qs = Aparelho.objects.filter(evento=evento, usuario=request.user, chave_hash=hash_chave(chave))
    if status:
        qs = qs.filter(status=status)
    return qs.first()


def obter_ou_criar_aparelho(request, evento):
    ua = request.META.get("HTTP_USER_AGENT", "")[:500]
    aparelho, _ = Aparelho.objects.get_or_create(
        evento=evento, usuario=request.user, chave_hash=hash_chave(chave_aparelho(request)),
        defaults={"descricao": descrever_aparelho(ua), "user_agent": ua, "ip": ip_de(request)},
    )
    return aparelho


def liberar_pelo_codigo(request, evento, config, metodo):
    aparelho = obter_ou_criar_aparelho(request, evento)
    aparelho.descricao = descrever_aparelho(request.META.get("HTTP_USER_AGENT", ""))
    aparelho.ip = ip_de(request)
    aparelho.liberar(metodo, ate=config.validade_efetiva)
    registrar(request, Atividade.Tipo.LIBERADO, f"{aparelho.descricao} liberado ({aparelho.get_metodo_display()})",
              evento=evento, aparelho=aparelho)
    return aparelho


def precisa_liberar(request, evento):
    """Para juízes e avaliadores: o aparelho precisa estar liberado no evento. Gestores do evento não precisam."""
    if not ativo() or eh_gestor(request.user, evento):
        return False
    config = config_de(evento)
    if not config.exigir_liberacao:
        return False
    aparelho = aparelho_atual(request, evento, Aparelho.Status.LIBERADO)
    if aparelho and aparelho.valido:
        if not aparelho.ultimo_uso or timezone.now() - aparelho.ultimo_uso > datetime.timedelta(minutes=1):
            Aparelho.objects.filter(pk=aparelho.pk).update(ultimo_uso=timezone.now(), ip=ip_de(request))
        request.aparelho = aparelho
        return False
    return True


def redirecionar_liberacao(request, evento):
    url = reverse("seguranca:liberar", args=[evento.pk])
    if request.method == "GET":
        url += "?next=" + request.get_full_path()
    return redirect(url)


# ------------------------------------------------------------------ janela de horário

def fora_da_janela(request, modalidade):
    """Mensagem de bloqueio se a modalidade só aceita notas no horário dela; senão None."""
    evento = modalidade.evento
    if not ativo() or eh_gestor(request.user, evento):
        return None
    config = config_de(evento)
    if not config.janela_ativa:
        return None
    if dentro_do_horario(modalidade, config.janela_margem_min):
        return None
    return (f"{modalidade} só aceita notas em {modalidade.data:%d/%m}, das {modalidade.hora_inicio:%H:%M} às "
            f"{modalidade.hora_fim:%H:%M} (com {config.janela_margem_min} min de margem). "
            "Fora desse horário, peça ao organizador.")


def dentro_do_horario(modalidade, margem_min):
    margem = datetime.timedelta(minutes=margem_min)
    return modalidade.inicio - margem <= timezone.now() <= modalidade.fim + margem


# ------------------------------------------------------------------ registro de atividade

def registrar(request, tipo, descricao="", evento=None, aparelho=None, usuario=None, alerta=""):
    usuario = usuario or (request.user if request.user.is_authenticated else None)
    return Atividade.objects.create(
        evento=evento, usuario=usuario, aparelho=aparelho or getattr(request, "aparelho", None), tipo=tipo,
        descricao=descricao[:300], ip=ip_de(request), alerta=alerta[:300],
        navegador=descrever_aparelho(request.META.get("HTTP_USER_AGENT", "")),
    )


def registrar_nota(request, modalidade, descricao, alteracao=False):
    """Registra uma nota salva e confere situações suspeitas."""
    evento = modalidade.evento
    aparelho = getattr(request, "aparelho", None)
    alertas = []
    agora = timezone.now()
    if aparelho and aparelho.liberado_em and agora - aparelho.liberado_em < datetime.timedelta(minutes=5):
        alertas.append("aparelho liberado há menos de 5 minutos")
    if aparelho:
        outro = (Atividade.objects.filter(evento=evento, usuario=request.user, tipo=Atividade.Tipo.NOTA,
                                          criado_em__gte=agora - datetime.timedelta(minutes=30))
                 .exclude(aparelho=aparelho).exclude(aparelho=None).exists())
        if outro:
            alertas.append("a mesma pessoa salvou de outro aparelho nos últimos 30 minutos")
    if not eh_gestor(request.user, evento) and not dentro_do_horario(modalidade, config_de(evento).janela_margem_min):
        alertas.append("fora do horário da modalidade")
    tipo = Atividade.Tipo.ALTERACAO if alteracao else Atividade.Tipo.NOTA
    return registrar(request, tipo, descricao, evento=evento, alerta="; ".join(alertas).capitalize())


def gerar_codigos_recuperacao(n=8):
    codigos = [f"{secrets.randbelow(10**4):04d}-{secrets.randbelow(10**4):04d}" for _ in range(n)]
    return codigos, [hash_chave(c) for c in codigos]


def situacao_eventos(request, eventos):
    """Para a página "Avaliar": em quais eventos (ainda não encerrados) este aparelho está liberado."""
    hoje = timezone.localdate()
    itens = []
    for evento in eventos:
        if (evento.data_fim or evento.data_inicio) < hoje or eh_gestor(request.user, evento):
            continue
        config = config_de(evento)
        if not ativo() or not config.exigir_liberacao:
            continue
        itens.append({"evento": evento, "aparelho": aparelho_atual(request, evento)})
    return itens
