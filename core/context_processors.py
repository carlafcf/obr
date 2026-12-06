from .models import Usuario


def pendencias(request):
    """Quantidade de pedidos de acesso esperando resposta, para os avisos no menu."""
    u = getattr(request, "user", None)
    if not u or not u.is_authenticated or not u.eh_organizador:
        return {}
    pendentes = Usuario.objects.filter(is_active=True).exclude(pedido="")
    avaliador = pendentes.filter(pedido=Usuario.Pedido.AVALIADOR, avaliador=False).count()
    organizador = pendentes.filter(pedido=Usuario.Pedido.ORGANIZADOR).count() if u.eh_admin else 0
    return {"pedidos_avaliador": avaliador, "pedidos_organizador": organizador}
