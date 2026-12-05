"""Gerador de cronogramas de rodadas/apresentações e entrevistas.

O algoritmo é guloso e determinístico:

1. Rodadas: para cada rodada (1..N) e cada equipe, escolhe o primeiro horário livre
   (em qualquer arena) que respeite o intervalo mínimo desde a rodada anterior da equipe.
2. Entrevistas: para cada equipe, escolhe o primeiro horário livre (em qualquer sala)
   que não conflite com as rodadas da equipe, respeitando a folga configurada.

A parte de planejamento (`planejar`) é pura — não acessa o banco — para facilitar testes.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.db import transaction


@dataclass
class Parametros:
    inicio: datetime
    fim: datetime
    pausa: tuple | None = None
    num_rodadas: int = 3
    duracao_rodada: timedelta = timedelta(minutes=10)
    intervalo_rodadas: timedelta = timedelta(minutes=30)
    tem_entrevista: bool = True
    duracao_entrevista: timedelta = timedelta(minutes=10)
    folga_entrevista: timedelta = timedelta(minutes=15)


@dataclass
class Alocacao:
    equipe: object
    tipo: str  # "rodada" | "entrevista"
    numero: int
    recurso: object  # arena ou sala
    inicio: datetime
    fim: datetime


@dataclass
class Plano:
    alocacoes: list = field(default_factory=list)
    avisos: list = field(default_factory=list)

    @property
    def rodadas(self):
        return [a for a in self.alocacoes if a.tipo == "rodada"]

    @property
    def entrevistas(self):
        return [a for a in self.alocacoes if a.tipo == "entrevista"]


def _sobrepoe(a_ini, a_fim, b_ini, b_fim):
    return a_ini < b_fim and b_ini < a_fim


def grade_horarios(inicio, fim, duracao, pausa=None):
    """Lista de inícios possíveis em sequência, pulando a pausa."""
    horarios = []
    t = inicio
    while t + duracao <= fim:
        if pausa and _sobrepoe(t, t + duracao, *pausa):
            t = max(t, pausa[1])
            continue
        horarios.append(t)
        t += duracao
    return horarios


def planejar(equipes, arenas, salas, p: Parametros) -> Plano:
    plano = Plano()
    if not equipes:
        plano.avisos.append("Não há equipes cadastradas.")
        return plano

    # ---------------- Rodadas ----------------
    if not arenas:
        plano.avisos.append("Cadastre ao menos uma arena/palco para gerar as rodadas.")
    else:
        grade = grade_horarios(p.inicio, p.fim, p.duracao_rodada, p.pausa)
        candidatos = [(t, i) for t in grade for i in range(len(arenas))]
        ocupado = set()
        ultimo_fim = {}
        necessario = len(equipes) * p.num_rodadas
        if necessario > len(candidatos):
            plano.avisos.append(
                f"Capacidade insuficiente: são necessárias {necessario} rodadas, mas só cabem "
                f"{len(candidatos)} no horário com {len(arenas)} arena(s)."
            )
        for numero in range(1, p.num_rodadas + 1):
            for equipe in equipes:
                minimo = ultimo_fim.get(equipe, None)
                minimo = minimo + p.intervalo_rodadas if minimo else p.inicio
                escolhido = next(
                    ((t, i) for (t, i) in candidatos if (t, i) not in ocupado and t >= minimo), None
                )
                if escolhido is None:
                    plano.avisos.append(f"Sem horário para a rodada {numero} da equipe {equipe}.")
                    continue
                ocupado.add(escolhido)
                t, i = escolhido
                ultimo_fim[equipe] = t + p.duracao_rodada
                plano.alocacoes.append(Alocacao(equipe, "rodada", numero, arenas[i], t, t + p.duracao_rodada))

    # ---------------- Entrevistas ----------------
    if p.tem_entrevista:
        if not salas:
            plano.avisos.append("Cadastre ao menos uma sala de entrevista para gerar as entrevistas.")
            return plano
        grade = grade_horarios(p.inicio, p.fim, p.duracao_entrevista, p.pausa)
        candidatos = [(t, i) for t in grade for i in range(len(salas))]
        ocupado = set()
        ocupacao_equipe = {}
        for a in plano.rodadas:
            ocupacao_equipe.setdefault(a.equipe, []).append(
                (a.inicio - p.folga_entrevista, a.fim + p.folga_entrevista)
            )
        for equipe in equipes:
            bloqueios = ocupacao_equipe.get(equipe, [])
            escolhido = next(
                (
                    (t, i)
                    for (t, i) in candidatos
                    if (t, i) not in ocupado
                    and not any(_sobrepoe(t, t + p.duracao_entrevista, b0, b1) for b0, b1 in bloqueios)
                ),
                None,
            )
            if escolhido is None:
                plano.avisos.append(f"Sem horário de entrevista para a equipe {equipe}.")
                continue
            ocupado.add(escolhido)
            t, i = escolhido
            plano.alocacoes.append(Alocacao(equipe, "entrevista", 1, salas[i], t, t + p.duracao_entrevista))
    return plano


def parametros_de(modalidade_evento):
    m = modalidade_evento
    return Parametros(
        inicio=m.inicio,
        fim=m.fim,
        pausa=m.pausa,
        num_rodadas=m.num_rodadas,
        duracao_rodada=timedelta(minutes=m.duracao_rodada_min),
        intervalo_rodadas=timedelta(minutes=m.intervalo_rodadas_min),
        tem_entrevista=m.tem_entrevista,
        duracao_entrevista=timedelta(minutes=m.duracao_entrevista_min),
        folga_entrevista=timedelta(minutes=m.folga_entrevista_min),
    )


@transaction.atomic
def gerar_cronograma(modalidade_evento):
    """Apaga o cronograma atual da modalidade e grava um novo. Retorna o Plano."""
    from .models import Slot

    m = modalidade_evento
    plano = planejar(list(m.equipes.all()), list(m.arenas.all()), list(m.salas.all()), parametros_de(m))
    m.slots.all().delete()
    Slot.objects.bulk_create(
        Slot(
            modalidade_evento=m,
            equipe=a.equipe,
            tipo=a.tipo,
            numero=a.numero,
            arena=a.recurso if a.tipo == "rodada" else None,
            sala=a.recurso if a.tipo == "entrevista" else None,
            inicio=a.inicio,
            fim=a.fim,
        )
        for a in plano.alocacoes
    )
    return plano


def validar(modalidade_evento):
    """Verifica conflitos no cronograma gravado (útil após ajustes manuais)."""
    m = modalidade_evento
    p = parametros_de(m)
    problemas = []
    slots = list(m.slots.select_related("equipe", "arena", "sala"))

    for s in slots:
        if s.inicio < p.inicio or s.fim > p.fim:
            problemas.append(f"{s}: fora do horário da modalidade.")
        if p.pausa and _sobrepoe(s.inicio, s.fim, *p.pausa):
            problemas.append(f"{s}: coincide com a pausa.")

    for i, a in enumerate(slots):
        for b in slots[i + 1 :]:
            if a.local is not None and a.local == b.local and a.tipo == b.tipo and _sobrepoe(a.inicio, a.fim, b.inicio, b.fim):
                problemas.append(f"{a.local}: {a.equipe} e {b.equipe} no mesmo horário.")
            if a.equipe_id == b.equipe_id:
                folga = p.folga_entrevista if a.tipo != b.tipo else timedelta(0)
                if _sobrepoe(a.inicio - folga, a.fim + folga, b.inicio, b.fim):
                    problemas.append(f"{a.equipe}: '{a.descricao}' e '{b.descricao}' em conflito.")
                elif a.tipo == b.tipo == "rodada":
                    gap = abs((b.inicio - a.fim) if b.inicio >= a.fim else (a.inicio - b.fim))
                    if gap < p.intervalo_rodadas:
                        problemas.append(f"{a.equipe}: intervalo entre rodadas menor que o mínimo.")

    for equipe in m.equipes.all():
        n_rod = sum(1 for s in slots if s.equipe_id == equipe.pk and s.tipo == "rodada")
        n_ent = sum(1 for s in slots if s.equipe_id == equipe.pk and s.tipo == "entrevista")
        if n_rod < m.num_rodadas:
            problemas.append(f"{equipe}: {n_rod} de {m.num_rodadas} {m.nome_rodada.lower()}(s) agendada(s).")
        if m.tem_entrevista and n_ent == 0:
            problemas.append(f"{equipe}: sem entrevista agendada.")
    return problemas
