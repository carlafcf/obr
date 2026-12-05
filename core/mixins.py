from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin


class AdminRequeridoMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Acesso restrito ao administrador do sistema."""

    def test_func(self):
        return self.request.user.eh_admin


class OrganizadorRequeridoMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Acesso para organizadores (e administradores)."""

    def test_func(self):
        return self.request.user.eh_organizador
