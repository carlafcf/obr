import datetime

from django import forms
from django.utils import timezone

from core.forms import BootstrapMixin

from .models import Slot


class SlotForm(BootstrapMixin, forms.ModelForm):
    hora = forms.TimeField(label="Horário de início", widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))

    class Meta:
        model = Slot
        fields = ["arena", "sala"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        m = self.instance.modalidade_evento
        self.fields["hora"].initial = timezone.localtime(self.instance.inicio).time()
        if self.instance.tipo == Slot.Tipo.RODADA:
            del self.fields["sala"]
            self.fields["arena"].queryset = m.arenas.all()
            self.fields["arena"].required = True
            self.fields["arena"].label = m.nome_arena
        else:
            del self.fields["arena"]
            self.fields["sala"].queryset = m.salas.all()
            self.fields["sala"].required = True

    def save(self, commit=True):
        slot = super().save(commit=False)
        duracao = slot.fim - slot.inicio
        data = timezone.localtime(slot.inicio).date()
        slot.inicio = timezone.make_aware(datetime.datetime.combine(data, self.cleaned_data["hora"]))
        slot.fim = slot.inicio + duracao
        if commit:
            slot.save()
        return slot
