from django.core.exceptions import ValidationError


class SenhaGestorValidator:
    """Administradores e organizadores precisam de senha mais longa."""

    def __init__(self, min_length=10):
        self.min_length = min_length

    def validate(self, password, user=None):
        if user is not None and getattr(user, "eh_organizador", False) and len(password) < self.min_length:
            raise ValidationError(
                f"Para administradores e organizadores, a senha precisa ter pelo menos {self.min_length} caracteres.",
                code="senha_gestor_curta",
            )

    def get_help_text(self):
        return f"Administradores e organizadores: pelo menos {self.min_length} caracteres."
