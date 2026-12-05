from django import forms

from core.forms import BootstrapMixin, FormBase

from .models import ComponenteNota, CriterioDesempate, RegraNotaFinal


class RegraForm(FormBase):
    class Meta:
        model = RegraNotaFinal
        fields = ["nome", "modalidade", "nivel", "ano", "descricao", "ativo"]
        widgets = {"descricao": forms.Textarea(attrs={"rows": 2})}


class ComponenteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ComponenteNota
        fields = ["ordem", "fonte", "agregacao", "n_melhores", "peso", "normalizar_100"]

    def clean(self):
        dados = super().clean()
        if dados.get("agregacao") in (
            ComponenteNota.Agregacao.SOMA_MELHORES,
            ComponenteNota.Agregacao.MEDIA_MELHORES,
        ) and not dados.get("n_melhores"):
            self.add_error("n_melhores", "Informe N.")
        return dados


class DesempateForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = CriterioDesempate
        fields = ["ordem", "tipo"]


ComponenteFormSet = forms.inlineformset_factory(
    RegraNotaFinal, ComponenteNota, form=ComponenteForm, extra=1, can_delete=True
)
DesempateFormSet = forms.inlineformset_factory(
    RegraNotaFinal, CriterioDesempate, form=DesempateForm, extra=1, can_delete=True
)
