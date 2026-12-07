from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from core.forms import BootstrapMixin

from . import servico
from .models import Atividade, ConfigEvento, Tentativa


class LoginForm(AuthenticationForm):
    """Login com limite de tentativas: depois de 5 erros seguidos, bloqueia aquele login por alguns minutos."""

    def clean(self):
        login = (self.data.get("username") or "").strip()
        ip = servico.ip_de(self.request)
        minutos = servico.bloqueado(Tentativa.Tipo.LOGIN, login, ip) if login else 0
        if minutos:
            servico.registrar(self.request, Atividade.Tipo.LOGIN_BLOQUEADO, f"Tentativa bloqueada para “{login}”",
                              alerta="Muitas senhas erradas seguidas")
            raise ValidationError(
                f"Muitas tentativas erradas. Por segurança, este login está bloqueado por {minutos} min.",
                code="bloqueado",
            )
        try:
            dados = super().clean()
        except ValidationError:
            servico.registrar_erro(Tentativa.Tipo.LOGIN, login, ip)
            servico.registrar(self.request, Atividade.Tipo.LOGIN_FALHOU, f"Senha errada para “{login}”")
            raise
        servico.limpar_erros(Tentativa.Tipo.LOGIN, login)
        return dados


class ConfigEventoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ConfigEvento
        fields = ["exigir_liberacao", "validade", "janela_ativa", "janela_margem_min"]
        widgets = {"validade": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["validade"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["janela_margem_min"].widget.attrs.update(min=0, max=240)


class CodigoForm(BootstrapMixin, forms.Form):
    codigo = forms.CharField(
        label="Código", max_length=12,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code",
                                      "placeholder": "000000", "class": "entrada-codigo"}),
    )
