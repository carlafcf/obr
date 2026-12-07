"""Códigos de app autenticador (TOTP, RFC 6238): 6 dígitos, trocam a cada 30 segundos."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PASSO = 30


def novo_segredo():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _codigo(segredo, passo):
    chave = base64.b32decode(segredo + "=" * (-len(segredo) % 8))
    digest = hmac.new(chave, struct.pack(">Q", passo), hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    valor = struct.unpack(">I", digest[o:o + 4])[0] & 0x7FFFFFFF
    return f"{valor % 1_000_000:06d}"


def codigo_atual(segredo, agora=None):
    return _codigo(segredo, int((agora or time.time()) // PASSO))


def conferir(segredo, codigo, ultimo_passo=0, agora=None):
    """Devolve o passo aceito (para não aceitar o mesmo código duas vezes) ou None."""
    codigo = "".join(c for c in (codigo or "") if c.isdigit())
    if len(codigo) != 6:
        return None
    atual = int((agora or time.time()) // PASSO)
    for passo in (atual, atual - 1, atual + 1):
        if passo > ultimo_passo and hmac.compare_digest(_codigo(segredo, passo), codigo):
            return passo
    return None


def uri(segredo, conta, emissor="OBR Prática"):
    rotulo = quote(f"{emissor}:{conta}")
    return f"otpauth://totp/{rotulo}?secret={segredo}&issuer={quote(emissor)}&digits=6&period={PASSO}"
