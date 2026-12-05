from django import forms

from core.forms import BootstrapMixin, FormBase

from .models import FormularioEntrevista, Pergunta


class FormularioEntrevistaForm(FormBase):
    class Meta:
        model = FormularioEntrevista
        fields = ["nome", "modalidade", "nivel", "ano", "descricao", "ativo"]
        widgets = {"descricao": forms.Textarea(attrs={"rows": 2})}


class PerguntaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Pergunta
        fields = ["ordem", "texto", "orientacao", "tipo", "escala_min", "escala_max", "opcoes", "peso", "obrigatoria"]
        widgets = {
            "texto": forms.Textarea(attrs={"rows": 2}),
            "orientacao": forms.Textarea(attrs={"rows": 1}),
            "opcoes": forms.Textarea(attrs={"rows": 2, "placeholder": "texto|pontos"}),
        }


PerguntaFormSet = forms.inlineformset_factory(
    FormularioEntrevista, Pergunta, form=PerguntaForm, extra=1, can_delete=True
)
