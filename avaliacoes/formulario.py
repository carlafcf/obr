"""Monta o formulário de resposta a partir das perguntas e calcula os pontos."""
from decimal import Decimal, InvalidOperation

from django import forms
from django.db import transaction

from entrevistas.models import Pergunta

from .models import Avaliacao, Resposta

T = Pergunta.Tipo


def _dec(v):
    return Decimal(str(v)).quantize(Decimal("0.01"))


def campo(p):
    nome_obr = {"required": False, "label": p.texto, "help_text": p.orientacao}
    if p.tipo == T.ESCALA:
        return forms.DecimalField(min_value=p.escala_min, max_value=p.escala_max, decimal_places=2, **nome_obr)
    if p.tipo == T.SIM_NAO:
        return forms.ChoiceField(choices=[("1", "Sim"), ("0", "Não")], widget=forms.RadioSelect, **nome_obr)
    if p.tipo == T.MULTIPLA:
        escolhas = [(str(i), f"{texto}") for i, (texto, _) in enumerate(p.lista_opcoes())]
        return forms.ChoiceField(choices=escolhas, widget=forms.RadioSelect, **nome_obr)
    return forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), **nome_obr)


class RespostasForm(forms.Form):
    """Um campo `p<id>` por pergunta. Ao enviar, as obrigatórias passam a ser exigidas."""

    def __init__(self, *args, perguntas=(), exigir=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.perguntas = list(perguntas)
        self.exigir = exigir
        for p in self.perguntas:
            self.fields[f"p{p.pk}"] = campo(p)

    def clean(self):
        dados = super().clean()
        if self.exigir:
            for p in self.perguntas:
                nome = f"p{p.pk}"
                if p.obrigatoria and nome not in self.errors and dados.get(nome) in (None, ""):
                    self.add_error(nome, "Responda esta pergunta antes de enviar.")
        return dados

    def itens(self):
        """Dados prontos para o template: pergunta, campo, valor atual e opções do controle."""
        itens = []
        for p in self.perguntas:
            bf = self[f"p{p.pk}"]
            valor = _texto(bf.value())
            item = {"p": p, "campo": bf, "valor": valor, "nome": bf.html_name, "peso": p.peso,
                    "max": _dec(p.pontuacao_maxima), "opcoes": [], "erros": bf.errors}
            if p.tipo == T.ESCALA:
                item["chips"] = p.escala_max - p.escala_min <= 10
                item["opcoes"] = [(str(n), str(n), n) for n in range(p.escala_min, p.escala_max + 1)]
            elif p.tipo == T.SIM_NAO:
                item["opcoes"] = [("1", "Sim", 1), ("0", "Não", 0)]
            elif p.tipo == T.MULTIPLA:
                item["opcoes"] = [(str(i), t, pts) for i, (t, pts) in enumerate(p.lista_opcoes())]
            partes = [f"{p.escala_min} a {p.escala_max}"] if p.tipo == T.ESCALA else []
            if p.peso != 1:
                partes.append(f"peso {p.peso.normalize():f}".replace(".", ","))
            partes.append(f"até {item['max'].normalize():f} pts".replace(".", ","))
            item["meta"] = " · ".join(partes)
            itens.append(item)
        return itens


def _texto(v):
    """Normaliza o valor do campo para comparar com as opções ("7.00" → "7")."""
    if v is None:
        return ""
    if isinstance(v, (Decimal, int, float)) or (isinstance(v, str) and v.replace(".", "", 1).replace("-", "", 1).isdigit()):
        try:
            d = Decimal(str(v)).normalize()
            return format(d, "f")
        except InvalidOperation:
            return str(v)
    return str(v)


def inicial(avaliacao):
    """Valores atuais da avaliação, no formato do formulário."""
    if not avaliacao or not avaliacao.pk:
        return {}
    valores = {}
    for r in avaliacao.respostas.all():
        if r.pergunta_id is None:
            continue
        if r.tipo == T.TEXTO:
            valores[f"p{r.pergunta_id}"] = r.texto
        elif r.tipo == T.MULTIPLA:
            valores[f"p{r.pergunta_id}"] = str(int(r.valor)) if r.valor is not None else ""
        elif r.tipo == T.SIM_NAO:
            valores[f"p{r.pergunta_id}"] = str(int(r.valor)) if r.valor is not None else ""
        elif r.valor is not None:
            valores[f"p{r.pergunta_id}"] = r.valor.normalize()
    return valores


def pontuar(p, bruto):
    """(valor, texto, pontos) de uma resposta."""
    peso = Decimal(p.peso)
    if bruto in (None, ""):
        return None, "", Decimal("0")
    if p.tipo == T.TEXTO:
        return None, str(bruto).strip(), Decimal("0")
    if p.tipo == T.MULTIPLA:
        i = int(bruto)
        texto, pts = p.lista_opcoes()[i]
        return Decimal(i), texto, _dec(Decimal(str(pts)) * peso)
    try:
        valor = Decimal(str(bruto))
    except InvalidOperation:
        return None, "", Decimal("0")
    return valor, "", _dec(valor * peso)


@transaction.atomic
def salvar(avaliacao: Avaliacao, form: RespostasForm, enviar=False):
    total = Decimal("0")
    maximo = Decimal("0")
    avaliacao.save()
    existentes = {r.pergunta_id: r for r in avaliacao.respostas.all()}
    for p in form.perguntas:
        valor, texto, pontos = pontuar(p, form.cleaned_data.get(f"p{p.pk}"))
        r = existentes.get(p.pk) or Resposta(avaliacao=avaliacao, pergunta=p)
        r.ordem, r.pergunta_texto, r.tipo = p.ordem, p.texto, p.tipo
        r.valor, r.texto, r.pontos, r.pontos_max = valor, texto, pontos, _dec(p.pontuacao_maxima)
        r.save()
        total += pontos
        maximo += r.pontos_max
    avaliacao.total, avaliacao.maximo = total, maximo
    if enviar:
        avaliacao.enviar()
    avaliacao.save()
    return avaliacao
