import re
from decimal import Decimal

from django import forms
from django.utils import timezone

from core.choices import NIVEIS_POR_MODALIDADE, NIVEL_CHOICES, Modalidade
from core.forms import BootstrapMixin, FormBase

from . import formula
from .models import FichaRodada, Parametro, formatar_tempo


class TempoField(forms.CharField):
    """Tempo em "m:ss" (ou só minutos) ↔ segundos."""

    def prepare_value(self, value):
        if isinstance(value, int):
            return formatar_tempo(value)
        return value

    def to_python(self, value):
        value = (value or "").strip()
        if not value:
            return None
        m = re.fullmatch(r"(\d{1,3})(?::([0-5]\d))?", value)
        if not m:
            raise forms.ValidationError("Use minutos:segundos, por exemplo 8:00.")
        return int(m.group(1)) * 60 + int(m.group(2) or 0)


class FichaForm(FormBase):
    niveis = forms.TypedMultipleChoiceField(
        label="Níveis", choices=[c for c in NIVEL_CHOICES if c[0] in NIVEIS_POR_MODALIDADE[Modalidade.RESGATE]],
        coerce=int, widget=forms.CheckboxSelectMultiple,
    )
    tempo_maximo = TempoField(label="Tempo máximo da rodada", help_text="Minutos:segundos. Ex.: 8:00.",
                              widget=forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "8:00"}))

    class Meta:
        model = FichaRodada
        fields = ["nome", "niveis", "ano", "tempo_maximo", "descricao", "formula", "ativo"]
        widgets = {
            "descricao": forms.Textarea(attrs={"rows": 2, "placeholder": "Opcional"}),
            "formula": forms.Textarea(attrs={"rows": 2, "class": "js-formula font-mono", "spellcheck": "false",
                                             "placeholder": "Em branco = soma de todos os parâmetros"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.fields["ano"].initial = timezone.localdate().year
            self.fields["niveis"].initial = NIVEIS_POR_MODALIDADE[Modalidade.RESGATE]

    def clean_niveis(self):
        return sorted(set(self.cleaned_data["niveis"]))


class ParametroForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Parametro
        fields = ["ordem", "nome", "codigo", "tipo", "pontos", "maximo", "descricao"]
        widgets = {
            "ordem": forms.NumberInput(attrs={"min": 1, "class": "js-ordem", "aria-label": "Posição"}),
            "nome": forms.TextInput(attrs={"placeholder": "Ex.: Gap", "class": "js-nome"}),
            "codigo": forms.TextInput(attrs={"class": "js-codigo font-mono", "placeholder": "gerado", "spellcheck": "false"}),
            "tipo": forms.Select(attrs={"class": "js-tipo"}),
            "pontos": forms.NumberInput(attrs={"step": "0.01", "class": "js-pontos"}),
            "maximo": forms.NumberInput(attrs={"min": 1, "placeholder": "sem limite"}),
            "descricao": forms.TextInput(attrs={"placeholder": "Orientação ao juiz (opcional)"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pontos"].localize = False
        if self.instance.pk:
            self.initial["pontos"] = f"{self.instance.pontos.normalize():f}"

    def clean_codigo(self):
        codigo = (self.cleaned_data.get("codigo") or "").strip().lower()
        if not codigo:
            return ""
        if not formula.CODIGO_VALIDO.match(codigo):
            raise forms.ValidationError("Use só letras minúsculas sem acento, números e _ (sem começar com número).")
        if codigo in formula.RESERVADOS or codigo.startswith("n_"):
            raise forms.ValidationError("Este nome é reservado. Escolha outro.")
        return codigo

    def clean(self):
        dados = super().clean()
        if dados.get("nome") and not dados.get("codigo"):
            dados["codigo"] = formula.gerar_codigo(dados["nome"])
            self.instance.codigo = dados["codigo"]
        if dados.get("tipo") == Parametro.Tipo.MARCAR:
            dados["maximo"] = None
            self.instance.maximo = None
        return dados


class BaseParametroFormSet(forms.BaseInlineFormSet):
    def clean(self):
        # Antes da checagem de "único" do Django, para dar uma mensagem clara.
        vistos = {}
        for f in self.forms:
            if not hasattr(f, "cleaned_data") or self._should_delete_form(f) or not f.cleaned_data.get("nome"):
                continue
            codigo = f.cleaned_data.get("codigo")
            if codigo in vistos:
                f.add_error("codigo", f"Repetido: “{vistos[codigo]}” já usa “{codigo}”.")
            vistos[codigo] = f.cleaned_data["nome"]
        self.codigos = list(vistos)
        if not any(f.errors for f in self.forms):
            super().clean()


ParametroFormSet = forms.inlineformset_factory(
    FichaRodada, Parametro, form=ParametroForm, formset=BaseParametroFormSet, extra=0, can_delete=True
)


class DuplicarFichaForm(BootstrapMixin, forms.Form):
    nome = forms.CharField(max_length=150)
    ano = forms.IntegerField(min_value=2000, max_value=2100, required=False)
