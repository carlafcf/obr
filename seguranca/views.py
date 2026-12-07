import segno
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Max, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import TemplateView

from core.mixins import AdminRequeridoMixin
from core.models import Usuario
from eventos.mixins import EventoMixin
from eventos.models import Arena, Evento, SalaEntrevista

from . import servico
from .forms import CodigoForm, ConfigEventoForm, LoginForm
from .models import Aparelho, Atividade, DoisFatores, Tentativa


def _proximo(request, padrao):
    destino = request.POST.get("next") or request.GET.get("next") or ""
    if destino and url_has_allowed_host_and_scheme(destino, {request.get_host()}, request.is_secure()):
        return destino
    return padrao


class Entrar(auth_views.LoginView):
    template_name = "core/login.html"
    authentication_form = LoginForm

    def form_valid(self, form):
        resposta = super().form_valid(form)
        servico.registrar(self.request, Atividade.Tipo.LOGIN, "Login")
        return resposta


# ------------------------------------------------------------------ juiz/avaliador: liberar o aparelho

class Liberar(LoginRequiredMixin, View):
    template_name = "seguranca/liberar.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.evento = get_object_or_404(Evento, pk=kwargs["evento_pk"])
        self.config = servico.config_de(self.evento)
        self.voltar = _proximo(request, reverse("avaliacoes:minhas_salas"))
        if servico.eh_gestor(request.user, self.evento):
            messages.info(request, "Você organiza este evento: seu aparelho não precisa de liberação.")
            return redirect(self.voltar)
        self.funcoes = servico.funcoes_no_evento(request.user, self.evento)
        return super().dispatch(request, *args, **kwargs)

    def contexto(self, **extra):
        aparelho = servico.aparelho_atual(self.request, self.evento)
        return {"evento": self.evento, "config": self.config, "funcoes": self.funcoes, "aparelho": aparelho,
                "voltar": self.voltar, "form": extra.pop("form", None) or CodigoForm(), **extra}

    def get(self, request, *args, **kwargs):
        if request.GET.get("c") and self.funcoes:
            return self.tentar_codigo(request.GET["c"], Aparelho.Metodo.QR)
        return render(request, self.template_name, self.contexto())

    def post(self, request, *args, **kwargs):
        if not self.funcoes:
            return render(request, self.template_name, self.contexto())
        if "pedir" in request.POST:
            aparelho = servico.obter_ou_criar_aparelho(request, self.evento)
            if aparelho.valido:
                return redirect(self.voltar)
            if aparelho.status != Aparelho.Status.PENDENTE:
                aparelho.status = Aparelho.Status.PENDENTE
                aparelho.codigo_pedido = aparelho._meta.get_field("codigo_pedido").get_default()
                aparelho.criado_em = timezone.now()
                aparelho.save()
                servico.registrar(request, Atividade.Tipo.PEDIDO, f"Pediu liberação ({aparelho.descricao})",
                                  evento=self.evento, aparelho=aparelho)
            return redirect(reverse("seguranca:liberar", args=[self.evento.pk]) + "?next=" + self.voltar)
        if "cancelar" in request.POST:
            aparelho = servico.aparelho_atual(request, self.evento, Aparelho.Status.PENDENTE)
            if aparelho:
                aparelho.delete()
            return redirect(reverse("seguranca:liberar", args=[self.evento.pk]) + "?next=" + self.voltar)
        form = CodigoForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, self.contexto(form=form))
        return self.tentar_codigo(form.cleaned_data["codigo"], Aparelho.Metodo.CODIGO, form)

    def tentar_codigo(self, codigo, metodo, form=None):
        request = self.request
        chave = f"u{request.user.pk}"
        minutos = servico.bloqueado(Tentativa.Tipo.LIBERACAO, chave)
        form = form or CodigoForm()
        if minutos:
            form.add_error(None, f"Muitos códigos errados. Tente de novo em {minutos} min ou peça ao organizador.")
        elif servico.conferir_codigo(self.config, codigo):
            servico.limpar_erros(Tentativa.Tipo.LIBERACAO, chave)
            aparelho = servico.liberar_pelo_codigo(request, self.evento, self.config, metodo)
            messages.success(request, f"Aparelho liberado para {self.evento} até {_data(aparelho.valido_ate)}.")
            return redirect(self.voltar)
        else:
            servico.registrar_erro(Tentativa.Tipo.LIBERACAO, chave, servico.ip_de(request))
            alerta = "Vários códigos errados" if servico.bloqueado(Tentativa.Tipo.LIBERACAO, chave) else ""
            servico.registrar(request, Atividade.Tipo.CODIGO_ERRADO, "Código de liberação errado ou vencido",
                              evento=self.evento, alerta=alerta)
            form.add_error(None, "Código errado ou vencido. O código muda a cada 30 segundos: "
                                 "leia o QR code de novo ou digite o código que está na tela agora.")
        return render(request, self.template_name, self.contexto(form=form), status=200)


class SituacaoLiberacao(LoginRequiredMixin, View):
    """Consultado a cada poucos segundos pela tela de "aguardando aprovação"."""

    def get(self, request, evento_pk):
        evento = get_object_or_404(Evento, pk=evento_pk)
        aparelho = servico.aparelho_atual(request, evento)
        return JsonResponse({"status": aparelho.status if aparelho else "", "valido": bool(aparelho and aparelho.valido)})


def _data(dt):
    return timezone.localtime(dt).strftime("%d/%m às %H:%M") if dt else ""


# ------------------------------------------------------------------ organizador

def _pessoas_do_evento(evento):
    """Juízes e avaliadores do evento, com onde atuam e seus aparelhos."""
    pessoas = {}
    for a in Arena.objects.filter(modalidade_evento__evento=evento).select_related("modalidade_evento").prefetch_related("juizes"):
        for u in a.juizes.all():
            pessoas.setdefault(u.pk, {"usuario": u, "funcoes": []})["funcoes"].append(f"{a.modalidade_evento} · {a.nome}")
    for s in SalaEntrevista.objects.filter(modalidade_evento__evento=evento).select_related("modalidade_evento").prefetch_related("avaliadores"):
        for u in s.avaliadores.all():
            pessoas.setdefault(u.pk, {"usuario": u, "funcoes": []})["funcoes"].append(f"{s.modalidade_evento} · {s.nome}")
    aparelhos = (Aparelho.objects.filter(evento=evento).exclude(status=Aparelho.Status.PENDENTE)
                 .select_related("liberado_por", "encerrado_por"))
    for ap in aparelhos:
        if ap.usuario_id in pessoas:
            pessoas[ap.usuario_id].setdefault("aparelhos", []).append(ap)
    lista = []
    for p in pessoas.values():
        p.setdefault("aparelhos", [])
        p["liberados"] = [ap for ap in p["aparelhos"] if ap.valido]
        lista.append(p)
    lista.sort(key=lambda p: (bool(p["liberados"]), str(p["usuario"]).lower()))
    return lista


class SegurancaEvento(EventoMixin, TemplateView):
    template_name = "seguranca/evento.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        config = servico.config_de(self.evento)
        pessoas = _pessoas_do_evento(self.evento)
        q = self.request.GET.get("q", "").strip().lower()
        so_alertas = self.request.GET.get("alertas") == "1"
        atividades = Atividade.objects.filter(evento=self.evento).select_related("usuario", "aparelho")
        if so_alertas:
            atividades = atividades.exclude(alerta="")
        ctx.update(
            config=config, form=kwargs.get("form") or ConfigEventoForm(instance=config),
            pessoas=[p for p in pessoas if not q or q in str(p["usuario"]).lower() or q in p["usuario"].username],
            total_pessoas=len(pessoas), liberadas=sum(1 for p in pessoas if p["liberados"]),
            pendentes=Aparelho.objects.filter(evento=self.evento, status=Aparelho.Status.PENDENTE).select_related("usuario"),
            atividades=atividades[:150], so_alertas=so_alertas, q=self.request.GET.get("q", ""),
            n_alertas=Atividade.objects.filter(evento=self.evento).exclude(alerta="").count(),
            aba=self.request.GET.get("aba", "aparelhos"),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        config = servico.config_de(self.evento)
        form = ConfigEventoForm(request.POST, instance=config)
        if not form.is_valid():
            messages.error(request, "Confira os campos destacados.")
            return self.render_to_response(self.get_context_data(form=form, aba="config"))
        config = form.save()
        if "validade" in form.changed_data:
            n = Aparelho.objects.filter(evento=self.evento, status=Aparelho.Status.LIBERADO).update(
                valido_ate=config.validade_efetiva)
            if n:
                messages.info(request, f"A nova validade vale também para os {n} aparelho(s) já liberado(s).")
        if form.changed_data:
            servico.registrar(request, Atividade.Tipo.CONFIG,
                              "Alterou: " + ", ".join(str(form.fields[c].label) for c in form.changed_data),
                              evento=self.evento)
        messages.success(request, "Configurações de segurança salvas.")
        return redirect(reverse("seguranca:evento", args=[self.evento.pk]) + "?aba=config")


class ProjetarQR(EventoMixin, TemplateView):
    template_name = "seguranca/qr.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        config = servico.config_de(self.evento)
        servico.manter_qr_aberto(config)
        ctx.update(config=config, dados=_dados_qr(self.request, config),
                   liberadas=Aparelho.objects.filter(evento=self.evento, status=Aparelho.Status.LIBERADO,
                                                     valido_ate__gt=timezone.now()).count())
        return ctx


def _dados_qr(request, config):
    codigo = servico.codigo_rotativo(config)
    url = request.build_absolute_uri(reverse("seguranca:liberar", args=[config.evento_id])) + f"?c={codigo}"
    svg = segno.make(url, error="m").svg_inline(border=2, dark="#18181b", omitsize=True)
    return {"codigo": f"{codigo[:3]} {codigo[3:]}", "svg": svg, "restam": servico.segundos_restantes(),
            "passo": servico.PASSO_QR}


class CodigoQR(EventoMixin, View):
    """A tela projetada pede o código novo a cada troca. Enquanto ela estiver aberta, os códigos valem."""

    def get(self, request, *args, **kwargs):
        config = servico.config_de(self.evento)
        servico.manter_qr_aberto(config)
        dados = _dados_qr(request, config)
        dados["liberadas"] = Aparelho.objects.filter(evento=self.evento, status=Aparelho.Status.LIBERADO,
                                                     valido_ate__gt=timezone.now()).count()
        dados["pendentes"] = Aparelho.objects.filter(evento=self.evento, status=Aparelho.Status.PENDENTE).count()
        return JsonResponse(dados)


class FecharQR(EventoMixin, View):
    def post(self, request, *args, **kwargs):
        config = servico.config_de(self.evento)
        config.qr_aberto_ate = None
        config.save(update_fields=["qr_aberto_ate"])
        return redirect("seguranca:evento", self.evento.pk)


class AcaoAparelho(EventoMixin, View):
    ACOES = {"aprovar", "recusar", "revogar"}

    def post(self, request, *args, **kwargs):
        acao = kwargs["acao"]
        aparelho = get_object_or_404(Aparelho, pk=kwargs["pk"], evento=self.evento)
        if acao not in self.ACOES:
            return redirect("seguranca:evento", self.evento.pk)
        if acao == "aprovar":
            config = servico.config_de(self.evento)
            aparelho.liberar(Aparelho.Metodo.LISTA, por=request.user, ate=config.validade_efetiva)
            servico.registrar(request, Atividade.Tipo.LIBERADO,
                              f"Liberou {aparelho.descricao} de {aparelho.usuario} (pedido {aparelho.codigo_pedido})",
                              evento=self.evento, aparelho=aparelho)
            messages.success(request, f"Aparelho de {aparelho.usuario} liberado.")
        elif acao == "recusar":
            aparelho.encerrar(Aparelho.Status.RECUSADO, request.user)
            servico.registrar(request, Atividade.Tipo.RECUSADO, f"Recusou o pedido de {aparelho.usuario}",
                              evento=self.evento, aparelho=aparelho)
            messages.success(request, f"Pedido de {aparelho.usuario} recusado.")
        else:
            aparelho.encerrar(Aparelho.Status.REVOGADO, request.user)
            servico.registrar(request, Atividade.Tipo.REVOGADO, f"Revogou {aparelho.descricao} de {aparelho.usuario}",
                              evento=self.evento, aparelho=aparelho)
            messages.success(request, f"Aparelho de {aparelho.usuario} revogado.")
        return redirect(_proximo(request, reverse("seguranca:evento", args=[self.evento.pk])))


class RevogarTodos(EventoMixin, View):
    """Revoga todos os aparelhos de uma pessoa no evento, ou de todo mundo (sem `usuario`)."""

    def post(self, request, *args, **kwargs):
        qs = Aparelho.objects.filter(evento=self.evento, status=Aparelho.Status.LIBERADO)
        usuario = None
        if request.POST.get("usuario"):
            usuario = get_object_or_404(Usuario, pk=request.POST["usuario"])
            qs = qs.filter(usuario=usuario)
        n = qs.update(status=Aparelho.Status.REVOGADO, encerrado_em=timezone.now(), encerrado_por=request.user)
        quem = f"de {usuario}" if usuario else "de todos"
        servico.registrar(request, Atividade.Tipo.REVOGADO, f"Revogou {n} aparelho(s) {quem}", evento=self.evento)
        messages.success(request, f"{n} aparelho(s) {quem} revogado(s).")
        return redirect("seguranca:evento", self.evento.pk)


# ------------------------------------------------------------------ administrador

class SegurancaAdmin(AdminRequeridoMixin, TemplateView):
    template_name = "seguranca/admin.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        gestores = (Usuario.objects.filter(Q(papel__in=["admin", "organizador"]) | Q(is_superuser=True))
                    .filter(is_active=True).select_related("dois_fatores"))
        bloqueios = []
        for tipo in (Tentativa.Tipo.LOGIN,):
            chaves = (Tentativa.objects.filter(tipo=tipo, criado_em__gte=timezone.now() - servico.LIMITES[tipo][1])
                      .values("chave").annotate(n=Count("id"), ultima=Max("criado_em")).order_by("-ultima"))
            for c in chaves:
                c["minutos"] = servico.bloqueado(tipo, c["chave"])
                bloqueios.append(c)
        ctx.update(
            gestores=[{"usuario": u, "df": getattr(u, "dois_fatores", None)} for u in gestores],
            bloqueios=bloqueios,
            atividades=Atividade.objects.filter(evento=None).select_related("usuario")[:100],
            n_alertas=Atividade.objects.exclude(alerta="").filter(criado_em__gte=timezone.now() - timezone.timedelta(days=7)).count(),
        )
        return ctx


class Desbloquear(AdminRequeridoMixin, View):
    def post(self, request):
        chave = request.POST.get("chave", "")
        servico.limpar_erros(Tentativa.Tipo.LOGIN, chave)
        messages.success(request, f"Login “{chave}” desbloqueado.")
        return redirect("seguranca:admin")


class Redefinir2FA(AdminRequeridoMixin, View):
    def post(self, request, pk):
        usuario = get_object_or_404(Usuario, pk=pk)
        # Não apaga o registro: a versão nova invalida os aparelhos lembrados.
        for df in DoisFatores.objects.filter(usuario=usuario):
            df.ativo, df.versao, df.codigos_recuperacao = False, df.versao + 1, []
            df.save()
        servico.registrar(request, Atividade.Tipo.DOIS_FATORES, f"Redefiniu a verificação em duas etapas de {usuario}")
        messages.success(request, f"{usuario} vai configurar o app autenticador de novo no próximo acesso.")
        return redirect("seguranca:admin")


# ------------------------------------------------------------------ verificação em duas etapas

class _DoisFatoresBase(LoginRequiredMixin, View):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.eh_organizador:
            return redirect("core:inicio")
        return super().dispatch(request, *args, **kwargs)

    def concluir(self, df, lembrar):
        from .middleware import criar_lembrete

        self.request.session["2fa_ok"] = self.request.user.pk
        resposta = redirect(_proximo(self.request, reverse("core:inicio")))
        if lembrar:
            criar_lembrete(resposta, self.request.user, df)
        return resposta

    def bloqueio(self):
        return servico.bloqueado(Tentativa.Tipo.DOIS_FATORES, f"u{self.request.user.pk}")

    def errou(self):
        servico.registrar_erro(Tentativa.Tipo.DOIS_FATORES, f"u{self.request.user.pk}", servico.ip_de(self.request))
        alerta = "Vários códigos errados na verificação em duas etapas" if self.bloqueio() else ""
        servico.registrar(self.request, Atividade.Tipo.DOIS_FATORES, "Código errado na verificação em duas etapas",
                          alerta=alerta)


class Configurar2FA(_DoisFatoresBase):
    """Primeiro acesso de administrador/organizador: cadastrar o app autenticador."""

    template_name = "seguranca/2fa_configurar.html"

    def _df(self):
        from . import totp

        df, _ = DoisFatores.objects.get_or_create(usuario=self.request.user, defaults={"segredo": totp.novo_segredo()})
        return df

    def _render(self, df, form=None):
        from . import totp

        uri = totp.uri(df.segredo, self.request.user.username)
        segredo = " ".join(df.segredo[i:i + 4] for i in range(0, len(df.segredo), 4))
        return render(self.request, self.template_name, {
            "svg": segno.make(uri, error="m").svg_inline(border=2, dark="#18181b", omitsize=True),
            "segredo": segredo, "form": form or CodigoForm(), "next": _proximo(self.request, ""),
        })

    def get(self, request):
        df = self._df()
        if df.ativo:
            return redirect(reverse("seguranca:2fa_verificar") + "?next=" + _proximo(request, "/"))
        return self._render(df)

    def post(self, request):
        from . import totp

        df = self._df()
        if df.ativo:
            return redirect("seguranca:2fa_verificar")
        form = CodigoForm(request.POST)
        minutos = self.bloqueio()
        passo = None
        if minutos:
            form.add_error(None, f"Muitos códigos errados. Tente de novo em {minutos} min.")
        elif form.is_valid():
            passo = totp.conferir(df.segredo, form.cleaned_data["codigo"])
            if passo is None:
                self.errou()
                form.add_error("codigo", "Código não confere. Veja se o horário do celular está certo e tente o código novo.")
        if passo is None:
            return self._render(df, form)
        codigos, hashes = servico.gerar_codigos_recuperacao()
        df.ativo, df.ativado_em, df.ultimo_passo, df.codigos_recuperacao = True, timezone.now(), passo, hashes
        df.save()
        servico.limpar_erros(Tentativa.Tipo.DOIS_FATORES, f"u{request.user.pk}")
        servico.registrar(request, Atividade.Tipo.DOIS_FATORES, "Ativou a verificação em duas etapas")
        from .middleware import criar_lembrete

        request.session["2fa_ok"] = request.user.pk
        resposta = render(request, "seguranca/2fa_codigos.html", {
            "codigos": codigos, "continuar": _proximo(request, reverse("core:inicio")),
        })
        criar_lembrete(resposta, request.user, df)
        return resposta


class Verificar2FA(_DoisFatoresBase):
    template_name = "seguranca/2fa_verificar.html"

    def get(self, request):
        df = DoisFatores.objects.filter(usuario=request.user, ativo=True).first()
        if not df:
            return redirect(reverse("seguranca:2fa_configurar") + "?next=" + _proximo(request, "/"))
        if request.session.get("2fa_ok") == request.user.pk:
            return redirect(_proximo(request, reverse("core:inicio")))
        return render(request, self.template_name, {"form": CodigoForm(), "next": _proximo(request, "")})

    def post(self, request):
        from . import totp

        df = DoisFatores.objects.filter(usuario=request.user, ativo=True).first()
        if not df:
            return redirect("seguranca:2fa_configurar")
        form = CodigoForm(request.POST)
        minutos = self.bloqueio()
        ok = False
        if minutos:
            form.add_error(None, f"Muitos códigos errados. Tente de novo em {minutos} min.")
        elif form.is_valid():
            digitado = form.cleaned_data["codigo"].strip()
            passo = totp.conferir(df.segredo, digitado, df.ultimo_passo)
            if passo is not None:
                df.ultimo_passo = passo
                df.save(update_fields=["ultimo_passo"])
                ok = True
            elif servico.hash_chave(digitado) in df.codigos_recuperacao:
                df.codigos_recuperacao.remove(servico.hash_chave(digitado))
                df.save(update_fields=["codigos_recuperacao"])
                restam = len(df.codigos_recuperacao)
                servico.registrar(request, Atividade.Tipo.DOIS_FATORES, "Entrou com código de recuperação",
                                  alerta="Código de recuperação usado")
                messages.warning(request, f"Você usou um código de recuperação. Restam {restam}.")
                ok = True
            else:
                self.errou()
                form.add_error("codigo", "Código não confere. Use o código que aparece agora no app.")
        if not ok:
            return render(request, self.template_name, {"form": form, "next": _proximo(request, "")})
        servico.limpar_erros(Tentativa.Tipo.DOIS_FATORES, f"u{request.user.pk}")
        return self.concluir(df, lembrar=request.POST.get("lembrar") == "1")
