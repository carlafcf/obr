from django import forms

from core.forms import BootstrapMixin, FormBase

from .models import Equipe


class EquipeForm(FormBase):
    class Meta:
        model = Equipe
        fields = ["nome", "escola", "cidade", "uf", "tecnico", "email", "integrantes"]
        widgets = {"integrantes": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, modalidade=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.modalidade = modalidade

    def clean_nome(self):
        nome = self.cleaned_data["nome"].strip()
        outras = Equipe.objects.filter(
            modalidade_evento__evento=self.modalidade.evento, nome__iexact=nome
        ).exclude(pk=self.instance.pk)
        if outras.exists():
            outra = outras.first()
            raise forms.ValidationError(
                f"Já existe uma equipe com este nome neste evento ({outra.modalidade_evento})."
            )
        return nome


class ImportarForm(BootstrapMixin, forms.Form):
    arquivo = forms.FileField(label="Planilha (.xlsx)", widget=forms.ClearableFileInput(attrs={"accept": ".xlsx"}))


class ConfirmarImportacaoForm(BootstrapMixin, forms.Form):
    atualizar_existentes = forms.BooleanField(
        label="Atualizar os dados das equipes que já existem nesta modalidade", required=False, initial=True
    )
    remover_ausentes = forms.BooleanField(
        label="Remover desta modalidade as equipes que não estão na planilha (apaga também seus horários)",
        required=False,
    )
