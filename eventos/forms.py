from django import forms
from django.db.models import Q
from django.urls import reverse_lazy

from core.forms import BootstrapMixin, FormBase
from core.models import Usuario
from entrevistas.models import FormularioEntrevista
from core.choices import Modalidade
from pontuacao.models import RegraNotaFinal
from rodadas.models import FichaRodada

from .models import Arena, Evento, ModalidadeEvento, SalaEntrevista
from .municipios import UF_CHOICES, cidades


class UsuarioPorNomeField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, usuario):
        return usuario.get_full_name() or usuario.username


class EventoForm(FormBase):
    organizadores = UsuarioPorNomeField(queryset=Usuario.objects.none(), required=False)

    class Meta:
        model = Evento
        fields = ["etapa", "uf", "cidade", "data_inicio", "data_fim", "local", "organizadores", "publicado"]
        widgets = {
            "etapa": forms.RadioSelect,
            "data_inicio": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "data_fim": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["etapa"].choices = Evento.Etapa.choices
        if not self.instance.pk:
            self.fields["etapa"].initial = Evento.Etapa.ESTADUAL
        self.fields["uf"].choices = [("", "Selecione o estado")] + UF_CHOICES
        self.fields["uf"].widget.attrs.update({"data-tom": "single", "data-placeholder": "Selecione o estado"})
        # A cidade é um select preenchido conforme a UF (via JavaScript); aqui montamos as opções válidas.
        uf = self.data.get(self.add_prefix("uf")) if self.is_bound else self.instance.uf
        self.fields["cidade"].widget = forms.Select(
            choices=[("", "Selecione a cidade")] + [(c, c) for c in cidades(uf or "")],
            attrs={
                "class": "form-select",
                "data-cidades-url": reverse_lazy("eventos:municipios"),
                "data-placeholder": "Selecione a cidade",
            },
        )
        self.fields["organizadores"].queryset = Usuario.objects.filter(
            papel__in=[Usuario.Papel.ORGANIZADOR, Usuario.Papel.ADMIN], is_active=True
        ).order_by("first_name", "last_name", "username")
        self.fields["organizadores"].widget.attrs.update({"class": "form-select", "data-tom": "multi"})
        self.fields["organizadores"].help_text = "Quem pode gerenciar este evento."
        if usuario is not None and not usuario.eh_admin:
            # Organizadores não alteram a lista de organizadores.
            del self.fields["organizadores"]

class ModalidadeEventoForm(FormBase):
    class Meta:
        model = ModalidadeEvento
        exclude = ["evento"]
        widgets = {
            "data": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "hora_inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "hora_fim": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "pausa_inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "pausa_fim": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }

    def __init__(self, *args, evento=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.evento = evento
        if evento is not None:
            self.instance.evento = evento
        self.fields["formulario"].queryset = FormularioEntrevista.objects.filter(ativo=True)
        self.fields["regra"].queryset = RegraNotaFinal.objects.filter(ativo=True)
        self.fields["formulario"].help_text = "Em branco: o sistema escolhe o formulário ativo mais recente."
        self.fields["regra"].help_text = "Em branco: o sistema escolhe a regra ativa mais recente."
        self.fields["ficha_rodada"].queryset = FichaRodada.objects.filter(ativo=True)
        self.fields["ficha_rodada"].help_text = "Resgate. Em branco: o sistema escolhe a ficha ativa mais recente do nível."
        if evento is not None:
            if not self.instance.pk:
                self.fields["data"].initial = evento.data_inicio
            if len(evento.dias) > 1:
                self.fields["data"].widget = forms.Select(
                    choices=[(d.isoformat(), d.strftime("%d/%m/%Y")) for d in evento.dias],
                    attrs={"class": "form-select"},
                )

    def clean(self):
        dados = super().clean()
        modalidade, nivel = dados.get("modalidade"), dados.get("nivel")
        if self.evento and modalidade and nivel is not None:
            repetida = self.evento.modalidades.filter(modalidade=modalidade, nivel=nivel).exclude(pk=self.instance.pk)
            if repetida.exists():
                raise forms.ValidationError("Esta modalidade/nível já existe neste evento.")
        return dados

    def save(self, commit=True):
        m = super().save(commit=False)
        if not m.formulario_id:
            m.formulario = next(
                (
                    f
                    for f in FormularioEntrevista.objects.filter(ativo=True, modalidade=m.modalidade).order_by("-ano")
                    if f.vale_para(m.nivel)
                ),
                None,
            )
        if not m.regra_id:
            m.regra = next(
                (
                    r
                    for r in RegraNotaFinal.objects.filter(ativo=True, modalidade=m.modalidade).order_by("-ano")
                    if r.vale_para(m.nivel)
                ),
                None,
            )
        if m.modalidade != Modalidade.RESGATE:
            m.ficha_rodada = None
        elif not m.ficha_rodada_id:
            m.ficha_rodada = next(
                (f for f in FichaRodada.objects.filter(ativo=True, modalidade=m.modalidade).order_by("-ano")
                 if f.vale_para(m.nivel)),
                None,
            )
        if commit:
            m.save()
        return m


class _ComAvaliadoresMixin:
    """Campo de pessoas (avaliadores da sala / juízes da arena): só quem um organizador marcou como
    avaliador(a). Quem já está no lugar continua aparecendo, para não sumir se for desmarcado depois."""

    campo_pessoas = "avaliadores"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        nome = self.campo_pessoas
        permitidos = Q(avaliador=True, is_active=True)
        if self.instance.pk:
            permitidos |= Q(pk__in=getattr(self.instance, nome).values("pk"))
        self.fields[nome].queryset = Usuario.objects.filter(permitidos).distinct().order_by("first_name", "username")
        self.fields[nome].widget.attrs.update(
            {"class": "form-select", "data-tom": "multi", "data-placeholder": "Buscar avaliador(a)…"}
        )

    def _validar_pessoas(self):
        nome = self.campo_pessoas
        escolhidos = self.cleaned_data[nome]
        ja = set(getattr(self.instance, nome).values_list("pk", flat=True)) if self.instance.pk else set()
        invalidos = [u for u in escolhidos if not u.avaliador and u.pk not in ja]
        if invalidos:
            raise forms.ValidationError(
                "Não marcado(s) como avaliador(a): " + ", ".join(str(u) for u in invalidos) + "."
            )
        return escolhidos


class ArenaForm(_ComAvaliadoresMixin, BootstrapMixin, forms.ModelForm):
    juizes = UsuarioPorNomeField(queryset=Usuario.objects.none(), required=False, label="Juízes")
    campo_pessoas = "juizes"

    class Meta:
        model = Arena
        fields = ["nome", "juizes"]

    def clean_juizes(self):
        return self._validar_pessoas()


class SalaForm(_ComAvaliadoresMixin, BootstrapMixin, forms.ModelForm):
    avaliadores = UsuarioPorNomeField(queryset=Usuario.objects.none(), required=False)

    class Meta:
        model = SalaEntrevista
        fields = ["nome", "avaliadores"]

    def clean_avaliadores(self):
        return self._validar_pessoas()


ArenaFormSet = forms.inlineformset_factory(ModalidadeEvento, Arena, form=ArenaForm, extra=2, can_delete=True)
SalaFormSet = forms.inlineformset_factory(ModalidadeEvento, SalaEntrevista, form=SalaForm, extra=1, can_delete=True)
