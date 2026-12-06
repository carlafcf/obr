"""Cria dados de demonstração: usuários, regras, formulário, um evento com equipes e cronogramas.

Uso: python manage.py popular_demo
"""
import datetime

from django.core.management.base import BaseCommand
from django.db import transaction

from core.choices import NIVEIS_POR_MODALIDADE, Modalidade
from core.models import Usuario
from cronograma.gerador import gerar_cronograma
from entrevistas.models import FormularioEntrevista, Pergunta
from equipes.models import Equipe
from eventos.models import Arena, Evento, ModalidadeEvento, SalaEntrevista
from pontuacao.models import ComponenteNota, CriterioDesempate, RegraNotaFinal, TipoDesempate
from rodadas.formula import gerar_codigo
from rodadas.models import FichaRodada, Parametro

# Parâmetros de exemplo (não são os oficiais): (nome, tipo, pontos, máximo, orientação)
PARAMETROS_EXEMPLO = [
    ("Gap", "contador", 10, None, "Cada gap superado"),
    ("Obstáculo", "contador", 15, None, "Cada obstáculo contornado"),
    ("Redutor de velocidade", "contador", 5, None, ""),
    ("Rampa", "contador", 10, 2, "Subida ou descida completa"),
    ("Vítima resgatada", "contador", 30, 3, "Vítima colocada na área de resgate"),
    ("Saída da arena", "marcar", 20, None, "Saiu da arena pela saída correta"),
    ("Falha de progresso", "contador", -5, None, "Cada vez que a equipe pediu para reiniciar"),
]


def criar_ficha_exemplo(ano):
    ficha, criada = FichaRodada.objects.get_or_create(
        nome=f"Ficha Resgate {ano} (exemplo)", ano=ano,
        defaults={"niveis": NIVEIS_POR_MODALIDADE[Modalidade.RESGATE], "tempo_maximo": 480,
                  "formula": "max(soma, 0)"},
    )
    if criada:
        for i, (nome, tipo, pontos, maximo, desc) in enumerate(PARAMETROS_EXEMPLO, start=1):
            Parametro.objects.create(ficha=ficha, ordem=i, nome=nome, codigo=gerar_codigo(nome), tipo=tipo,
                                     pontos=pontos, maximo=maximo, descricao=desc)
    return ficha

SENHA = "obr12345"


class Command(BaseCommand):
    help = "Cria dados de demonstração (não use em produção)."

    @transaction.atomic
    def handle(self, *args, **opts):
        ano = datetime.date.today().year

        def usuario(username, nome, papel, **extra):
            nome, _, sobrenome = nome.partition(" ")
            extra["last_name"] = sobrenome
            u, criado = Usuario.objects.get_or_create(
                username=username, defaults={"first_name": nome, "papel": papel, **extra}
            )
            if criado:
                u.set_password(SENHA)
                u.save()
            return u

        usuario("admin", "Administração OBR", Usuario.Papel.ADMIN, is_staff=True, is_superuser=True)
        org = usuario("organizador", "Carla Organizadora", Usuario.Papel.ORGANIZADOR)
        nomes = ["Ana Souza", "Bruno Lima", "Carlos Melo", "Daniela Rocha", "Eduardo Alves", "Fernanda Dias",
                 "Gabriel Costa", "Helena Martins"]
        # Pedidos de acesso de exemplo, para ver as aprovações funcionando.
        usuario("pedido.avaliador", "Igor Nunes", Usuario.Papel.USUARIO, pedido=Usuario.Pedido.AVALIADOR)
        usuario("pedido.organizador", "Júlia Prado", Usuario.Papel.USUARIO, pedido=Usuario.Pedido.ORGANIZADOR)
        avaliadores = [usuario(f"avaliador{i}", n, Usuario.Papel.USUARIO, avaliador=True, avaliador_marcado_por=org) for i, n in enumerate(nomes, start=1)]

        # Regras de nota final (valores de exemplo — ajuste na Administração).
        resgate, criada = RegraNotaFinal.objects.get_or_create(
            nome="Resgate – padrão", modalidade=Modalidade.RESGATE, ano=ano,
            defaults={"niveis": NIVEIS_POR_MODALIDADE[Modalidade.RESGATE], "descricao": "Exemplo: soma das 2 melhores de 3 rodadas. Entrevista à parte."},
        )
        if criada:
            ComponenteNota.objects.create(
                regra=resgate, fonte=ComponenteNota.Fonte.RODADAS,
                agregacao=ComponenteNota.Agregacao.SOMA_MELHORES, n_melhores=2, peso=1,
            )
            CriterioDesempate.objects.create(regra=resgate, ordem=1, tipo=TipoDesempate.objects.get(codigo="maior_rodada"))
            CriterioDesempate.objects.create(regra=resgate, ordem=2, tipo=TipoDesempate.objects.get(codigo="menor_tempo"))
        artistica, criada = RegraNotaFinal.objects.get_or_create(
            nome="Artística – padrão", modalidade=Modalidade.ARTISTICA, ano=ano,
            defaults={"niveis": NIVEIS_POR_MODALIDADE[Modalidade.ARTISTICA], "descricao": "Exemplo: 70% apresentação + 30% entrevista, ambas em escala 0–100."},
        )
        if criada:
            ComponenteNota.objects.create(
                regra=artistica, ordem=1, fonte=ComponenteNota.Fonte.APRESENTACAO,
                agregacao=ComponenteNota.Agregacao.MEDIA_TODAS, peso="0.7", normalizar_100=True,
            )
            ComponenteNota.objects.create(
                regra=artistica, ordem=2, fonte=ComponenteNota.Fonte.ENTREVISTA,
                agregacao=ComponenteNota.Agregacao.MEDIA_TODAS, peso="0.3", normalizar_100=True,
            )
            CriterioDesempate.objects.create(
                regra=artistica, ordem=1, tipo=TipoDesempate.objects.get(codigo="maior_apresentacao")
            )

        # Formulários de entrevista de exemplo.
        for modalidade in Modalidade:
            form, criado = FormularioEntrevista.objects.get_or_create(
                nome=f"Entrevista {modalidade.label}", modalidade=modalidade, ano=ano,
                defaults={"niveis": NIVEIS_POR_MODALIDADE[modalidade]},
            )
            if criado:
                perguntas = [
                    "A equipe explicou com clareza a estratégia de programação?",
                    "Todos os integrantes participaram da construção do robô?",
                    "A equipe documentou o processo (diário de bordo, fotos, versões)?",
                ]
                for i, texto in enumerate(perguntas, start=1):
                    Pergunta.objects.create(formulario=form, ordem=i, texto=texto, escala_max=10)
                n = len(perguntas)
                Pergunta.objects.create(
                    formulario=form, ordem=n + 1, texto="A equipe trouxe o diário de bordo impresso ou digital?",
                    tipo=Pergunta.Tipo.SIM_NAO, peso=2,
                )
                Pergunta.objects.create(
                    formulario=form, ordem=n + 2, texto="Como a equipe lidou com os problemas encontrados?",
                    tipo=Pergunta.Tipo.MULTIPLA,
                    orientacao="Peça um exemplo concreto de um problema e de como foi resolvido.",
                    opcoes="Não soube explicar|0\nResolveu por tentativa e erro|3\nTestou hipóteses de forma organizada|6\nTestou, mediu e documentou as mudanças|8",
                )
                Pergunta.objects.create(
                    formulario=form, ordem=n + 3, texto="Observações do avaliador",
                    tipo=Pergunta.Tipo.TEXTO, obrigatoria=False,
                )

        ficha = criar_ficha_exemplo(ano)

        # Evento de exemplo.
        dia = datetime.date.today() + datetime.timedelta(days=30)
        evento = Evento.objects.filter(organizadores=org).first()
        criado = evento is None
        if criado:
            evento = Evento(
                etapa=Evento.Etapa.ESTADUAL, uf="PB", cidade="Campina Grande", local="Ginásio",
                data_inicio=dia, data_fim=dia + datetime.timedelta(days=1),
            )
            evento.save()
        evento.organizadores.add(org)
        if criado:
            config = [
                (Modalidade.RESGATE, 1, dia, 24, 3),
                (Modalidade.RESGATE, 2, dia, 14, 2),
                (Modalidade.ARTISTICA, 1, dia + datetime.timedelta(days=1), 12, 1),
            ]
            idx_av = 0
            for modalidade, nivel, data, n_equipes, n_arenas in config:
                artistica_ = modalidade == Modalidade.ARTISTICA
                m = ModalidadeEvento(
                    evento=evento, modalidade=modalidade, nivel=nivel, data=data,
                    hora_inicio=datetime.time(8), hora_fim=datetime.time(17),
                    pausa_inicio=datetime.time(12), pausa_fim=datetime.time(13),
                    num_rodadas=1 if artistica_ else 3, duracao_rodada_min=15 if artistica_ else 8,
                    formulario=FormularioEntrevista.objects.get(modalidade=modalidade, ano=ano, nome__startswith="Entrevista"),
                    regra=artistica if artistica_ else resgate,
                    ficha_rodada=None if artistica_ else ficha,
                )
                m.save()
                for a in range(1, n_arenas + 1):
                    arena = Arena.objects.create(modalidade_evento=m, nome=f"{m.nome_arena} {a}")
                    arena.juizes.add(avaliadores[(a + 3) % 8])
                for s in range(1, 3):
                    sala = SalaEntrevista.objects.create(modalidade_evento=m, nome=f"Sala {m} – {s}")
                    sala.avaliadores.add(*avaliadores[idx_av % 8 : idx_av % 8 + 2])
                    idx_av += 2
                for e in range(1, n_equipes + 1):
                    Equipe.objects.create(
                        modalidade_evento=m, nome=f"{'Arte' if artistica_ else 'Resgate'}Bot N{nivel}-{e:02d}",
                        escola=f"Escola {e % 7 + 1}", cidade="Campina Grande", uf="PB",
                    )
                gerar_cronograma(m)

        self.stdout.write(self.style.SUCCESS(
            f"Pronto! Usuários: admin, organizador, avaliador1..8 — senha: {SENHA}"
        ))
