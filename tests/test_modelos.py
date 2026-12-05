import datetime

from django.core.exceptions import ValidationError
from django.test import TestCase

from eventos.models import Evento, ModalidadeEvento
from pontuacao.models import ComponenteNota, RegraNotaFinal


class ModalidadesPorDiaTest(TestCase):
    def test_agrupa_e_detecta_simultaneas(self):
        e = Evento.objects.create(
            etapa="regional", uf="PB", cidade="Campina Grande",
            data_inicio=datetime.date(2026, 9, 12), data_fim=datetime.date(2026, 9, 13),
        )
        d1, d2 = datetime.date(2026, 9, 12), datetime.date(2026, 9, 13)
        r1 = ModalidadeEvento.objects.create(evento=e, modalidade="resgate", nivel=1, data=d1,
                                             hora_inicio=datetime.time(8), hora_fim=datetime.time(12))
        a1 = ModalidadeEvento.objects.create(evento=e, modalidade="artistica", nivel=1, data=d1,
                                             hora_inicio=datetime.time(11), hora_fim=datetime.time(17))
        r2 = ModalidadeEvento.objects.create(evento=e, modalidade="resgate", nivel=2, data=d1,
                                             hora_inicio=datetime.time(13), hora_fim=datetime.time(17))
        ModalidadeEvento.objects.create(evento=e, modalidade="resgate", nivel=0, data=d2,
                                        hora_inicio=datetime.time(8), hora_fim=datetime.time(17))
        dias = e.modalidades_por_dia()
        self.assertEqual(list(dias), [d1, d2])
        self.assertEqual(len(dias[d1]["modalidades"]), 3)
        self.assertCountEqual(dias[d1]["simultaneas"], [(r1, a1), (a1, r2)])
        self.assertEqual(dias[d2]["simultaneas"], [])

    def test_nivel_invalido(self):
        e = Evento.objects.create(
            etapa="estadual", uf="PB", cidade="Campina Grande",
            data_inicio=datetime.date(2026, 9, 12), data_fim=datetime.date(2026, 9, 13),
        )
        m = ModalidadeEvento(evento=e, modalidade="artistica", nivel=0, data=datetime.date(2026, 1, 1),
                             hora_inicio=datetime.time(8), hora_fim=datetime.time(9))
        with self.assertRaises(ValidationError):
            m.full_clean()


class AgregacaoTest(TestCase):
    def setUp(self):
        self.regra = RegraNotaFinal.objects.create(nome="R", modalidade="resgate", ano=2026)

    def comp(self, **kw):
        return ComponenteNota(regra=self.regra, fonte="rodadas", **kw)

    def test_agregacoes(self):
        notas = [100, 250, 180]
        self.assertEqual(self.comp(agregacao="soma_todas").agregar(notas), 530)
        self.assertEqual(self.comp(agregacao="soma_melhores", n_melhores=2).agregar(notas), 430)
        self.assertEqual(self.comp(agregacao="media_melhores", n_melhores=2).agregar(notas), 215)
        self.assertEqual(self.comp(agregacao="melhor").agregar(notas), 250)
        self.assertEqual(self.comp(agregacao="melhor", peso=0.5).agregar(notas), 125)
        self.assertEqual(self.comp(agregacao="media_todas", normalizar_100=True).agregar([5, 7], maximo=10), 60)
        self.assertEqual(self.comp(agregacao="soma_todas").agregar([]), 0)


class EventoNomeTest(TestCase):
    def test_nome_gerado_e_cidade_oficial(self):
        e = Evento(etapa="estadual", uf="PE", cidade="sao jose do egito", data_inicio=datetime.date(2026, 9, 12))
        e.full_clean()
        e.save()
        self.assertEqual(e.cidade, "São José do Egito")
        self.assertEqual(e.nome, "Etapa Estadual PE – São José do Egito – 12/09/2026")
        self.assertEqual(e.ano, 2026)
        e.data_fim = datetime.date(2026, 9, 13)
        e.save()
        self.assertEqual(e.nome, "Etapa Estadual PE – São José do Egito – 12–13/09/2026")

    def test_cidade_de_outro_estado(self):
        e = Evento(etapa="regional", uf="PB", cidade="Recife", data_inicio=datetime.date(2026, 9, 12))
        with self.assertRaises(ValidationError) as ctx:
            e.full_clean()
        self.assertIn("cidade", ctx.exception.message_dict)

    def test_data_da_modalidade_fora_do_evento(self):
        e = Evento.objects.create(etapa="estadual", uf="PB", cidade="Patos", data_inicio=datetime.date(2026, 9, 12))
        m = ModalidadeEvento(evento=e, modalidade="resgate", nivel=1, data=datetime.date(2026, 9, 14),
                             hora_inicio=datetime.time(8), hora_fim=datetime.time(9))
        with self.assertRaises(ValidationError) as ctx:
            m.full_clean()
        self.assertIn("data", ctx.exception.message_dict)
