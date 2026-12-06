from django import forms
from django.db.models import Q
from django.urls import reverse_lazy

from core.forms import BootstrapMixin, FormBase
from core.models import Usuario
from entrevistas.models import FormularioEntrevista
from pontuacao.models import RegraNotaFinal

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
        if commit:
            m.save()
        return m


class ArenaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Arena
        fields = ["nome"]


class SalaForm(BootstrapMixin, forms.ModelForm):
    avaliadores = UsuarioPorNomeField(queryset=Usuario.objects.none(), required=False)

    class Meta:
        model = SalaEntrevista
        fields = ["nome", "avaliadores"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Só quem um organizador marcou como avaliador(a). Quem já está na sala continua aparecendo,
        # para não sumir da lista se for desmarcado depois.
        permitidos = Q(avaliador=True, is_active=True)
        if self.instance.pk:
            permitidos |= Q(pk__in=self.instance.avaliadores.values("pk"))
        self.fields["avaliadores"].queryset = Usuario.objects.filter(permitidos).distinct().order_by("first_name", "username")
        self.fields["avaliadores"].widget.attrs.update(
            {"class": "form-select", "data-tom": "multi", "data-placeholder": "Buscar avaliador(a)…"}
        )

    def clean_avaliadores(self):
        escolhidos = self.cleaned_data["avaliadores"]
        ja_na_sala = set(self.instance.avaliadores.values_list("pk", flat=True)) if self.instance.pk else set()
        invalidos = [u for u in escolhidos if not u.avaliador and u.pk not in ja_na_sala]
        if invalidos:
            raise forms.ValidationError(
                "Não marcado(s) como avaliador(a): " + ", ".join(str(u) for u in invalidos) + "."
            )
        return escolhidos


ArenaFormSet = forms.inlineformset_factory(ModalidadeEvento, Arena, form=ArenaForm, extra=2, can_delete=True)
SalaFormSet = forms.inlineformset_factory(ModalidadeEvento, SalaEntrevista, form=SalaForm, extra=1, can_delete=True)
