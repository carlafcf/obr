from decimal import Decimal

from django import forms
from django.utils import timezone

from core.choices import NIVEIS_POR_MODALIDADE, NIVEL_CHOICES
from core.forms import BootstrapMixin, FormBase

from .models import FormularioEntrevista, Pergunta


class FormularioEntrevistaForm(FormBase):
    niveis = forms.TypedMultipleChoiceField(
        label="Níveis", choices=NIVEL_CHOICES, coerce=int, widget=forms.CheckboxSelectMultiple,
        help_text="Artística: níveis 1 e 2. Resgate: níveis 0, 1 e 2.",
    )

    class Meta:
        model = FormularioEntrevista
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
            invalidos = [n for n in niveis if n not in validos]
            if invalidos:
                self.add_error(
                    "niveis",
                    f"{FormularioEntrevista(modalidade=modalidade).get_modalidade_display()} só tem os níveis "
                    + ", ".join(str(n) for n in validos) + ".",
                )
            dados["niveis"] = sorted(set(niveis))
        return dados


class PerguntaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Pergunta
        fields = ["ordem", "texto", "orientacao", "tipo", "escala_min", "escala_max", "opcoes", "peso", "obrigatoria"]
        widgets = {
            "ordem": forms.NumberInput(attrs={"min": 1, "class": "js-ordem", "aria-label": "Posição"}),
            "texto": forms.Textarea(attrs={"rows": 1, "placeholder": "Escreva a pergunta…", "class": "js-autoaltura"}),
            "orientacao": forms.Textarea(
                attrs={"rows": 1, "placeholder": "O que o avaliador deve observar (opcional)", "class": "js-autoaltura"}
            ),
            "tipo": forms.Select(attrs={"class": "js-tipo"}),
            "escala_min": forms.NumberInput(attrs={"class": "js-calc", "min": 0}),
            "escala_max": forms.NumberInput(attrs={"class": "js-calc", "min": 1}),
            "opcoes": forms.Textarea(attrs={"class": "d-none js-opcoes"}),
            "peso": forms.NumberInput(attrs={"step": "0.01", "min": "0", "class": "js-peso js-calc"}),
        }
        labels = {"texto": "Pergunta", "orientacao": "Orientação para o avaliador"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["peso"].initial = Decimal("1.00")
        self.fields["peso"].localize = False
        if self.instance.pk:
            self.initial["peso"] = f"{self.instance.peso:.2f}"


PerguntaFormSet = forms.inlineformset_factory(
    FormularioEntrevista, Pergunta, form=PerguntaForm, extra=0, can_delete=True
)


class DuplicarForm(BootstrapMixin, forms.Form):
    nome = forms.CharField(label="Nome da cópia", max_length=150)
