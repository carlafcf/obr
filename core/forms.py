from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Usuario


class BootstrapMixin:
    """Aplica as classes do Bootstrap aos widgets do formulário."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            w = campo.widget
            if isinstance(w, (forms.CheckboxInput,)):
                classe = "form-check-input"
            elif isinstance(w, (forms.CheckboxSelectMultiple, forms.RadioSelect)):
                classe = ""
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                classe = "form-select"
            else:
                classe = "form-control"
            if classe:
                w.attrs["class"] = (w.attrs.get("class", "") + " " + classe).strip()


class FormBase(BootstrapMixin, forms.ModelForm):
    pass


class NomeObrigatorioMixin:
    """O nome aparece em todo o sistema (organizadores, avaliadores), então é obrigatório."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["first_name"].label = "Nome"
        self.fields["last_name"].label = "Sobrenome"
        self.fields["username"].label = "Login"


class UsuarioCriarForm(NomeObrigatorioMixin, BootstrapMixin, UserCreationForm):
    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "username", "email", "papel"]


class UsuarioEditarForm(NomeObrigatorioMixin, FormBase):
    nova_senha = forms.CharField(
        label="Nova senha", required=False, widget=forms.PasswordInput, help_text="Deixe em branco para manter."
    )

    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "username", "email", "papel", "is_active"]

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("nova_senha"):
            usuario.set_password(self.cleaned_data["nova_senha"])
        if commit:
            usuario.save()
        return usuario
