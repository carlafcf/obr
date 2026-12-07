from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from equipes.models import Equipe
from eventos.models import Evento, ModalidadeEvento

from .forms import UsuarioCriarForm, UsuarioEditarForm
from .mixins import AdminRequeridoMixin
from .models import Usuario


@login_required
def inicio(request):
    usuario = request.user
    if usuario.eh_admin:
        eventos = Evento.objects.all()
    else:
        eventos = usuario.eventos_organizados.all()
    salas = usuario.salas_entrevista.select_related("modalidade_evento__evento")
    eventos = eventos.prefetch_related("modalidades")
    numeros = {
        "eventos": eventos.count(),
        "modalidades": ModalidadeEvento.objects.filter(evento__in=eventos).count(),
        "equipes": Equipe.objects.filter(modalidade_evento__evento__in=eventos).count(),
        "salas": salas.count(),
    }
    arenas = usuario.arenas_julgadas.select_related("modalidade_evento__evento")
    return render(request, "core/inicio.html", {"eventos": eventos, "salas": salas, "arenas": arenas, "numeros": numeros})


@login_required
def administracao(request):
    from entrevistas.models import FormularioEntrevista
    from pontuacao.models import RegraNotaFinal
    from rodadas.models import FichaRodada
    from seguranca.models import DoisFatores

    if not request.user.eh_admin:
        raise PermissionDenied
    itens = [
        (reverse("core:usuarios"), "bi-people", "Usuários", Usuario.objects.count(),
         "Organizadores, avaliadores e pedidos de acesso"),
        (reverse("entrevistas:lista"), "bi-ui-checks", "Formulários", FormularioEntrevista.objects.count(),
         "Perguntas de entrevista por modalidade"),
        (reverse("rodadas:fichas"), "bi-clipboard2-check", "Fichas de rodada", FichaRodada.objects.count(),
         "Parâmetros e fórmula das rodadas do Resgate"),
        (reverse("pontuacao:lista"), "bi-calculator", "Regras de nota", RegraNotaFinal.objects.count(),
         "Como a nota final é composta"),
        (reverse("eventos:lista"), "bi-calendar-event", "Eventos", Evento.objects.count(),
         "Todos os eventos cadastrados"),
        (reverse("seguranca:admin"), "bi-shield-lock", "Segurança", DoisFatores.objects.filter(ativo=True).count(),
         "Verificação em duas etapas, logins bloqueados e acessos"),
    ]
    return render(request, "core/administracao.html", {"itens": itens})


class UsuarioLista(AdminRequeridoMixin, ListView):
    model = Usuario
    template_name = "core/usuario_lista.html"
    paginate_by = 50

    def get_queryset(self):
        qs = super().get_queryset().select_related("avaliador_marcado_por")
        filtro = self.request.GET.get("papel")
        if filtro in Usuario.Papel.values:
            qs = qs.filter(papel=filtro)
        elif filtro == "avaliador":
            qs = qs.filter(avaliador=True)
        elif filtro == "pedidos":
            qs = qs.exclude(pedido="")
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["pedidos"] = Usuario.objects.filter(is_active=True).exclude(pedido="").order_by("pedido_em")
        ctx["filtro"] = self.request.GET.get("papel", "")
        return ctx


class UsuarioCriar(AdminRequeridoMixin, CreateView):
    model = Usuario
    form_class = UsuarioCriarForm
    template_name = "core/form_generico.html"
    success_url = reverse_lazy("core:usuarios")
    extra_context = {"titulo": "Novo usuário", "voltar_url": reverse_lazy("core:usuarios"), "voltar_texto": "Usuários"}

    def form_valid(self, form):
        messages.success(self.request, "Usuário criado.")
        return super().form_valid(form)


class UsuarioEditar(AdminRequeridoMixin, UpdateView):
    model = Usuario
    form_class = UsuarioEditarForm
    template_name = "core/form_generico.html"
    success_url = reverse_lazy("core:usuarios")
    extra_context = {"titulo": "Editar usuário", "voltar_url": reverse_lazy("core:usuarios"), "voltar_texto": "Usuários"}

    def form_valid(self, form):
        form.editor = self.request.user
        messages.success(self.request, "Usuário atualizado.")
        return super().form_valid(form)
