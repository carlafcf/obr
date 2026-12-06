"""Views genéricas de criar/editar um objeto com formsets aninhados."""
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect
from django.views.generic import CreateView, UpdateView


class ComFormsetsMixin:
    """Defina `formsets = {"nome": FormSetClass, ...}` na subclasse."""

    formsets = {}
    mensagem_sucesso = "Salvo com sucesso."

    def montar_formsets(self, instancia):
        dados = self.request.POST if self.request.method == "POST" else None
        return {
            nome: cls(dados, instance=instancia, prefix=nome) for nome, cls in self.formsets.items()
        }

    def validar_juntos(self, form, formsets):
        """Validação que depende do formulário e dos formsets ao mesmo tempo (padrão: nada)."""
        return True

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.setdefault("formsets", self.montar_formsets(self.object))
        return ctx

    def post(self, request, *args, **kwargs):
        self.object = self.get_object_or_none()
        form = self.get_form()
        objeto = form.instance
        formsets = self.montar_formsets(objeto)
        valido = form.is_valid() & all([fs.is_valid() for fs in formsets.values()])
        if valido and self.validar_juntos(form, formsets):
            with transaction.atomic():
                self.object = form.save()
                for fs in formsets.values():
                    fs.instance = self.object
                    fs.save()
            messages.success(request, self.mensagem_sucesso)
            return redirect(self.get_success_url())
        return self.render_to_response(self.get_context_data(form=form, formsets=formsets))


class CriarComFormsets(ComFormsetsMixin, CreateView):
    def get_object_or_none(self):
        return None

    def get(self, request, *args, **kwargs):
        self.object = None
        return super().get(request, *args, **kwargs)


class EditarComFormsets(ComFormsetsMixin, UpdateView):
    def get_object_or_none(self):
        return self.get_object()
