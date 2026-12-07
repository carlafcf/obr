from django import forms
from django.utils import timezone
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


class EmailUnicoMixin:
    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if email and Usuario.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Já existe uma conta com este e-mail.")
        return email


class CadastroForm(EmailUnicoMixin, NomeObrigatorioMixin, BootstrapMixin, UserCreationForm):
    """Cadastro aberto: a conta nasce sem função; o pedido vai para quem pode aprovar."""

    pedido = forms.ChoiceField(
        label="Como você vai participar?",
        choices=[
            (Usuario.Pedido.AVALIADOR, "Avaliador(a)"),
            (Usuario.Pedido.ORGANIZADOR, "Organizador(a) de evento"),
            ("", "Ainda não sei"),
        ],
        initial=Usuario.Pedido.AVALIADOR,
        required=False,
        widget=forms.RadioSelect,
    )

    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "email", "username"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        self.fields["email"].label = "E-mail"
        self.fields["username"].help_text = "Usado para entrar. Letras, números e . _ - @ +"
        self.fields["password1"].help_text = "Pelo menos 8 caracteres, sem ser só números."
        self.fields["password2"].label = "Confirme a senha"
        self.fields["password2"].help_text = ""
        placeholders = {"first_name": "Maria", "last_name": "Silva", "email": "voce@escola.edu.br", "username": "maria.silva"}
        for nome, texto in placeholders.items():
            self.fields[nome].widget.attrs["placeholder"] = texto
        self.fields["username"].widget.attrs.pop("autofocus", None)
        self.fields["first_name"].widget.attrs["autofocus"] = True

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.papel = Usuario.Papel.USUARIO
        usuario.pedido = self.cleaned_data.get("pedido") or ""
        usuario.pedido_em = timezone.now() if usuario.pedido else None
        if commit:
            usuario.save()
        return usuario


class UsuarioCriarForm(EmailUnicoMixin, NomeObrigatorioMixin, BootstrapMixin, UserCreationForm):
    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "username", "email", "papel", "avaliador"]


class UsuarioEditarForm(EmailUnicoMixin, NomeObrigatorioMixin, FormBase):
    nova_senha = forms.CharField(
        label="Nova senha", required=False, widget=forms.PasswordInput, help_text="Deixe em branco para manter."
    )

    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "username", "email", "papel", "avaliador", "is_active"]

    def _post_clean(self):
        super()._post_clean()
        senha = self.cleaned_data.get("nova_senha")
        if senha:
            from django.contrib.auth.password_validation import validate_password
            from django.core.exceptions import ValidationError

            try:
                validate_password(senha, self.instance)
            except ValidationError as e:
                self.add_error("nova_senha", e)

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("nova_senha"):
            usuario.set_password(self.cleaned_data["nova_senha"])
        if "avaliador" in self.changed_data:
            usuario.avaliador_marcado_por = self.editor if usuario.avaliador else None
            usuario.avaliador_desde = timezone.now() if usuario.avaliador else None
            if usuario.avaliador and usuario.pedido == Usuario.Pedido.AVALIADOR:
                usuario.pedido = ""
        if "papel" in self.changed_data and usuario.eh_organizador and usuario.pedido == Usuario.Pedido.ORGANIZADOR:
            usuario.pedido = ""
        if commit:
            usuario.save()
        return usuario

    editor = None


class MarcarAvaliadoresForm(forms.Form):
    usuarios = forms.ModelMultipleChoiceField(
        label="Pessoas", queryset=Usuario.objects.none(),
        widget=forms.SelectMultiple(attrs={"class": "form-select", "data-tom": "multi",
                                           "data-placeholder": "Buscar pelo nome, login ou e-mail…"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["usuarios"].queryset = Usuario.objects.filter(is_active=True, avaliador=False)
        self.fields["usuarios"].label_from_instance = lambda u: f"{u} · {u.username}" + (f" · {u.email}" if u.email else "")
