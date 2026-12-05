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
            elif isinstance(w, (forms.Select, forms.SelectMultiple)) and not isinstance(w, forms.CheckboxSelectMultiple):
                classe = "form-select"
            elif isinstance(w, forms.CheckboxSelectMultiple):
                classe = ""
            else:
                classe = "form-control"
            if classe:
                w.attrs["class"] = (w.attrs.get("class", "") + " " + classe).strip()


class FormBase(BootstrapMixin, forms.ModelForm):
    pass


class UsuarioCriarForm(BootstrapMixin, UserCreationForm):
    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "email", "papel"]


class UsuarioEditarForm(FormBase):
    nova_senha = forms.CharField(
        label="Nova senha", required=False, widget=forms.PasswordInput, help_text="Deixe em branco para manter."
    )

    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "email", "papel", "is_active"]

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("nova_senha"):
            usuario.set_password(self.cleaned_data["nova_senha"])
        if commit:
            usuario.save()
        return usuario
