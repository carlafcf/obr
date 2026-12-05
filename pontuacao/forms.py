from decimal import Decimal

from django import forms
from django.utils import timezone

from core.choices import NIVEIS_POR_MODALIDADE, NIVEL_CHOICES, Modalidade
from core.forms import BootstrapMixin, FormBase

from .models import ComponenteNota, CriterioDesempate, RegraNotaFinal, TipoDesempate


class SelectPorModalidade(forms.Select):
    """Select cujas opções levam `data-modalidades`, para o JS mostrar só as da modalidade escolhida."""

    def __init__(self, *args, modalidades_por_valor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.modalidades_por_valor = modalidades_por_valor or {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcao = super().create_option(name, value, label, selected, index, subindex, attrs)
        modalidades = self.modalidades_por_valor.get(str(value))
        if modalidades is not None:
            opcao["attrs"]["data-modalidades"] = " ".join(modalidades)
        return opcao


class RegraForm(FormBase):
    niveis = forms.TypedMultipleChoiceField(
        label="Níveis", choices=NIVEL_CHOICES, coerce=int, widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = RegraNotaFinal
        fields = ["nome", "modalidade", "niveis", "ano", "descricao", "ativo"]
        widgets = {"descricao": forms.Textarea(attrs={"rows": 2, "placeholder": "Opcional"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.fields["ano"].initial = timezone.localdate().year
        self.fields["modalidade"].choices = [("", "Selecione")] + list(self.fields["modalidade"].choices)[1:]

    def clean(self):
        dados = super().clean()
        modalidade, niveis = dados.get("modalidade"), dados.get("niveis") or []
        if modalidade and niveis:
            validos = NIVEIS_POR_MODALIDADE[modalidade]
            if any(n not in validos for n in niveis):
                self.add_error(
                    "niveis",
                    f"{Modalidade(modalidade).label} só tem os níveis " + ", ".join(str(n) for n in validos) + ".",
                )
            dados["niveis"] = sorted(set(niveis))
        return dados


def _modalidade_do_formset(formset):
    """Modalidade escolhida na regra (ainda não salva) para validar as linhas dos formsets."""
    return (formset.data.get("modalidade") if formset.is_bound else None) or formset.instance.modalidade


class ComponenteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ComponenteNota
        fields = ["ordem", "fonte", "fonte_nome", "agregacao", "n_melhores", "peso", "normalizar_100"]
        widgets = {
            "ordem": forms.NumberInput(attrs={"min": 1, "class": "js-ordem", "aria-label": "Posição"}),
            "fonte": SelectPorModalidade(
                attrs={"class": "js-fonte"},
                modalidades_por_valor={
                    f: [m for m, fontes in ComponenteNota.FONTES_POR_MODALIDADE.items() if f in fontes]
                    for f in ComponenteNota.Fonte.values
                },
            ),
            "fonte_nome": forms.TextInput(attrs={"placeholder": "Nome da fonte (ex.: Diário de bordo)", "class": "js-fonte-nome"}),
            "agregacao": forms.Select(attrs={"class": "js-agregacao"}),
            "n_melhores": forms.NumberInput(attrs={"min": 1, "class": "js-n", "placeholder": "N"}),
            "peso": forms.NumberInput(attrs={"step": "0.01", "min": "0", "class": "js-peso"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fonte"].choices = [("", "Fonte…")] + list(ComponenteNota.Fonte.choices)
        self.fields["peso"].initial = Decimal("1.00")
        self.fields["peso"].localize = False
        if self.instance.pk:
            self.initial["peso"] = f"{self.instance.peso:.2f}"

    def clean(self):
        dados = super().clean()
        if dados.get("agregacao") in (
            ComponenteNota.Agregacao.SOMA_MELHORES,
            ComponenteNota.Agregacao.MEDIA_MELHORES,
        ) and not dados.get("n_melhores"):
            self.add_error("n_melhores", "Informe N.")
        if dados.get("fonte") == ComponenteNota.Fonte.OUTRO:
            if not (dados.get("fonte_nome") or "").strip():
                self.add_error("fonte_nome", "Dê um nome para esta fonte.")
        else:
            dados["fonte_nome"] = ""
        return dados


class BaseComponenteFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        modalidade = _modalidade_do_formset(self)
        if modalidade not in ComponenteNota.FONTES_POR_MODALIDADE:
            return
        validas = ComponenteNota.FONTES_POR_MODALIDADE[modalidade]
        for f in self.forms:
            if f.cleaned_data.get("DELETE") or not f.cleaned_data:
                continue
            fonte = f.cleaned_data.get("fonte")
            if fonte and fonte not in validas:
                f.add_error("fonte", f"“{ComponenteNota.Fonte(fonte).label}” não se aplica a {Modalidade(modalidade).label}.")


class DesempateForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = CriterioDesempate
        fields = ["ordem", "tipo"]
        widgets = {
            "ordem": forms.NumberInput(attrs={"min": 1, "class": "js-ordem", "aria-label": "Posição"}),
            "tipo": SelectPorModalidade(attrs={"class": "js-tipo"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tipos = list(TipoDesempate.objects.all())
        self.fields["tipo"].queryset = TipoDesempate.objects.all()
        self.fields["tipo"].empty_label = "Escolha o critério…"
        self.fields["tipo"].widget.modalidades_por_valor = {str(t.pk): t.modalidades for t in tipos}


class BaseDesempateFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        modalidade = _modalidade_do_formset(self)
        vistos = set()
        for f in self.forms:
            if f.cleaned_data.get("DELETE") or not f.cleaned_data:
                continue
            tipo = f.cleaned_data.get("tipo")
            if not tipo:
                continue
            if modalidade and not tipo.vale_para(modalidade):
                f.add_error("tipo", f"Este critério não se aplica a {Modalidade(modalidade).label}.")
            if tipo.pk in vistos:
                f.add_error("tipo", "Critério repetido.")
            vistos.add(tipo.pk)


ComponenteFormSet = forms.inlineformset_factory(
    RegraNotaFinal, ComponenteNota, form=ComponenteForm, formset=BaseComponenteFormSet, extra=0, can_delete=True
)
DesempateFormSet = forms.inlineformset_factory(
    RegraNotaFinal, CriterioDesempate, form=DesempateForm, formset=BaseDesempateFormSet, extra=0, can_delete=True
)


class TipoDesempateForm(forms.ModelForm):
    modalidades = forms.MultipleChoiceField(choices=Modalidade.choices)

    class Meta:
        model = TipoDesempate
        fields = ["nome", "modalidades"]

    def clean_nome(self):
        nome = " ".join(self.cleaned_data["nome"].split())
        if TipoDesempate.objects.filter(nome__iexact=nome).exists():
            raise forms.ValidationError("Já existe um critério com este nome.")
        return nome
