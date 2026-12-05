import datetime
from datetime import timedelta

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from cronograma.gerador import Parametros, gerar_cronograma, grade_horarios, planejar, validar
from equipes.models import Equipe
from eventos.models import Arena, Evento, ModalidadeEvento, SalaEntrevista

TZ = timezone.get_default_timezone()


def dt(h, m=0):
    return datetime.datetime(2026, 9, 12, h, m, tzinfo=TZ)


class GradeTest(SimpleTestCase):
    def test_pula_pausa(self):
        grade = grade_horarios(dt(11), dt(14), timedelta(minutes=30), (dt(12), dt(13)))
        self.assertEqual([t.hour * 100 + t.minute for t in grade], [1100, 1130, 1300, 1330])


class PlanejarTest(SimpleTestCase):
    def params(self, **kw):
        base = dict(inicio=dt(8), fim=dt(17), pausa=(dt(12), dt(13)), num_rodadas=3)
        base.update(kw)
        return Parametros(**base)

    def test_todas_as_rodadas_e_entrevistas_sem_conflito(self):
        equipes = [f"E{i}" for i in range(20)]
        p = self.params()
        plano = planejar(equipes, ["A1", "A2"], ["S1"], p)
        self.assertEqual(plano.avisos, [])
        self.assertEqual(len(plano.rodadas), 60)
        self.assertEqual(len(plano.entrevistas), 20)
        for e in equipes:
            rodadas = sorted((a for a in plano.rodadas if a.equipe == e), key=lambda a: a.inicio)
            self.assertEqual([a.numero for a in rodadas], [1, 2, 3])
            for a, b in zip(rodadas, rodadas[1:]):
                self.assertGreaterEqual(b.inicio - a.fim, p.intervalo_rodadas)
            entrevista = next(a for a in plano.entrevistas if a.equipe == e)
            for r in rodadas:
                livre = entrevista.fim + p.folga_entrevista <= r.inicio or r.fim + p.folga_entrevista <= entrevista.inicio
                self.assertTrue(livre, f"entrevista de {e} conflita com rodada")
        recursos = {}
        for a in plano.alocacoes:
            chave = (a.recurso, a.inicio)
            self.assertNotIn(chave, recursos)
            recursos[chave] = a
        for a in plano.alocacoes:
            self.assertFalse(a.inicio < dt(13) and dt(12) < a.fim, "horário dentro da pausa")

    def test_avisa_capacidade_insuficiente(self):
        plano = planejar([f"E{i}" for i in range(50)], ["A1"], ["S1"], self.params(fim=dt(10), pausa=None))
        self.assertTrue(any("Capacidade insuficiente" in a for a in plano.avisos))

    def test_sem_arenas_e_salas(self):
        plano = planejar(["E1"], [], [], self.params())
        self.assertEqual(len(plano.avisos), 2)


class GerarNoBancoTest(TestCase):
    def test_gera_e_valida(self):
        evento = Evento.objects.create(
            etapa="estadual", uf="PB", cidade="Campina Grande",
            data_inicio=datetime.date(2026, 9, 12), data_fim=datetime.date(2026, 9, 13),
        )
        m = ModalidadeEvento.objects.create(
            evento=evento, modalidade="resgate", nivel=1, data=datetime.date(2026, 9, 12),
            hora_inicio=datetime.time(8), hora_fim=datetime.time(17),
        )
        Arena.objects.create(modalidade_evento=m, nome="Arena 1")
        SalaEntrevista.objects.create(modalidade_evento=m, nome="Sala 1")
        for i in range(10):
            Equipe.objects.create(modalidade_evento=m, nome=f"Equipe {i}")
        plano = gerar_cronograma(m)
        self.assertEqual(plano.avisos, [])
        self.assertEqual(m.slots.count(), 40)
        self.assertEqual(validar(m), [])

        # Ajuste manual que cria conflito deve ser apontado pela validação.
        s1, s2 = m.slots.filter(tipo="rodada").order_by("inicio")[:2]
        s2.inicio, s2.fim = s1.inicio, s1.fim
        s2.arena = s1.arena
        s2.save()
        self.assertTrue(any("mesmo horário" in p for p in validar(m)))
