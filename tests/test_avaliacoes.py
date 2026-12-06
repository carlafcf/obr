import datetime
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from avaliacoes.models import Avaliacao
from avaliacoes.resultados import consolidar
from core.models import Usuario
from entrevistas.models import FormularioEntrevista, Pergunta
from equipes.models import Equipe
from eventos.models import Evento, ModalidadeEvento, SalaEntrevista


class AvaliacaoTest(TestCase):
    def setUp(self):
        self.org = Usuario.objects.create_user("org", password="x", papel="organizador")
        self.av1 = Usuario.objects.create_user("av1", password="x", avaliador=True, first_name="Ana")
        self.av2 = Usuario.objects.create_user("av2", password="x", avaliador=True, first_name="Bruno")
        self.fora = Usuario.objects.create_user("av3", password="x", avaliador=True)
        self.form = FormularioEntrevista.objects.create(nome="F", modalidade="resgate", niveis=[1], ano=2026)
        self.p_escala = Pergunta.objects.create(formulario=self.form, ordem=1, texto="Clareza", escala_max=10)
        self.p_sim = Pergunta.objects.create(formulario=self.form, ordem=2, texto="Diário?", tipo="sim_nao", peso=2)
        self.p_mult = Pergunta.objects.create(formulario=self.form, ordem=3, texto="Problemas", tipo="multipla",
                                              opcoes="Ruim|0\nBom|5")
        self.p_texto = Pergunta.objects.create(formulario=self.form, ordem=4, texto="Obs", tipo="texto",
                                               obrigatoria=False)
        self.evento = Evento.objects.create(etapa="estadual", uf="PB", cidade="Campina Grande",
                                            data_inicio=datetime.date(2026, 9, 12))
        self.evento.organizadores.add(self.org)
        self.m = ModalidadeEvento.objects.create(
            evento=self.evento, modalidade="resgate", nivel=1, data=datetime.date(2026, 9, 12),
            hora_inicio=datetime.time(8), hora_fim=datetime.time(17), formulario=self.form,
        )
        self.sala = SalaEntrevista.objects.create(modalidade_evento=self.m, nome="Sala 1")
        self.sala.avaliadores.add(self.av1, self.av2)
        self.e1 = Equipe.objects.create(modalidade_evento=self.m, nome="Alfa")
        self.e2 = Equipe.objects.create(modalidade_evento=self.m, nome="Beta")

    def url(self, equipe):
        return reverse("avaliacoes:avaliar", args=[self.sala.pk, equipe.pk])

    def resp(self, escala="8", sim="1", mult="1", texto="ok"):
        return {f"p{self.p_escala.pk}": escala, f"p{self.p_sim.pk}": sim, f"p{self.p_mult.pk}": mult,
                f"p{self.p_texto.pk}": texto}

    def test_acesso(self):
        self.client.force_login(self.fora)
        self.assertEqual(self.client.get(reverse("avaliacoes:sala", args=[self.sala.pk])).status_code, 403)
        self.assertEqual(self.client.get(self.url(self.e1)).status_code, 403)
        self.assertEqual(self.client.get(reverse("avaliacoes:resultados", args=[self.evento.pk, self.m.pk])).status_code, 403)
        self.client.force_login(self.av1)
        for u in [reverse("avaliacoes:minhas_salas"), reverse("avaliacoes:sala", args=[self.sala.pk]), self.url(self.e1)]:
            self.assertEqual(self.client.get(u).status_code, 200, u)
        self.assertContains(self.client.get(reverse("core:inicio")), "Avaliar")
        self.assertEqual(self.client.get(reverse("avaliacoes:resultados", args=[self.evento.pk, self.m.pk])).status_code, 403)
        # Organizador vê a sala e o painel, mas não responde no lugar do avaliador.
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("avaliacoes:sala", args=[self.sala.pk])).status_code, 200)
        self.assertRedirects(self.client.get(self.url(self.e1)), reverse("avaliacoes:sala", args=[self.sala.pk]))
        self.assertEqual(self.client.post(self.url(self.e1), self.resp() | {"enviar": "1"}).status_code, 403)

    def test_rascunho_e_envio(self):
        self.client.force_login(self.av1)
        # Rascunho aceita respostas faltando.
        r = self.client.post(self.url(self.e1), {f"p{self.p_escala.pk}": "7", "salvar": "1"})
        self.assertRedirects(r, self.url(self.e1))
        a = Avaliacao.objects.get(avaliador=self.av1, equipe=self.e1)
        self.assertFalse(a.enviada)
        self.assertEqual(a.total, Decimal("7"))
        # Enviar exige as obrigatórias.
        r = self.client.post(self.url(self.e1), {f"p{self.p_escala.pk}": "7", "enviar": "1"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Responda esta pergunta antes de enviar.", count=2)
        # Valor fora da escala é recusado.
        r = self.client.post(self.url(self.e1), self.resp(escala="11") | {"enviar": "1"})
        self.assertEqual(r.status_code, 200)
        # Envio completo vai para a próxima equipe.
        r = self.client.post(self.url(self.e1), self.resp() | {"enviar": "1"})
        self.assertRedirects(r, self.url(self.e2))
        a.refresh_from_db()
        self.assertTrue(a.enviada)
        self.assertEqual(a.total, Decimal("15"))  # 8 + 1*2 + 5
        self.assertEqual(a.maximo, Decimal("17"))  # 10 + 2 + 5
        self.assertEqual(a.respostas.count(), 4)
        self.assertEqual(a.respostas.get(pergunta=self.p_mult).texto, "Bom")
        self.assertEqual(a.respostas.get(pergunta=self.p_texto).texto, "ok")
        # O formulário reabre com os valores salvos.
        r = self.client.get(self.url(self.e1))
        self.assertContains(r, f'value="8" data-pts="8" checked')
        self.assertContains(r, "Reenviar")
        # Mudar depois de enviado mantém enviada.
        self.client.post(self.url(self.e1), self.resp(escala="10") | {"salvar": "1"})
        a.refresh_from_db()
        self.assertTrue(a.enviada)
        self.assertEqual(a.total, Decimal("17"))
        # Última equipe: volta para a sala.
        r = self.client.post(self.url(self.e2), self.resp() | {"enviar": "1"})
        self.assertRedirects(r, reverse("avaliacoes:sala", args=[self.sala.pk]))

    def test_painel_organizador(self):
        for av, nota in [(self.av1, "10"), (self.av2, "2")]:
            self.client.force_login(av)
            self.client.post(self.url(self.e1), self.resp(escala=nota, mult="0") | {"enviar": "1"})
        linhas = {l.equipe.pk: l for l in consolidar(self.m)}
        l1 = linhas[self.e1.pk]
        self.assertEqual(l1.status, "completa")
        self.assertEqual(l1.media, Decimal("8"))  # (12 + 4) / 2
        self.assertTrue(l1.divergente)
        self.assertEqual(linhas[self.e2.pk].status, "pendente")
        self.client.force_login(self.org)
        base = reverse("avaliacoes:resultados", args=[self.evento.pk, self.m.pk])
        r = self.client.get(base)
        self.assertContains(r, "Alfa")
        self.assertEqual(r.context["resumo"]["divergentes"], 1)
        self.assertEqual([l.equipe.nome for l in self.client.get(base + "?situacao=pendente").context["linhas"]], ["Beta"])
        self.assertEqual([l.equipe.nome for l in self.client.get(base + "?situacao=divergente").context["linhas"]], ["Alfa"])
        r = self.client.get(reverse("avaliacoes:resultado_equipe", args=[self.evento.pk, self.m.pk, self.e1.pk]))
        self.assertContains(r, "Clareza")
        self.assertContains(r, "Ana")
        r = self.client.get(reverse("avaliacoes:exportar", args=[self.evento.pk, self.m.pk]))
        self.assertEqual(r["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        # Devolver para rascunho tira da média.
        a = Avaliacao.objects.get(avaliador=self.av2, equipe=self.e1)
        self.client.post(reverse("avaliacoes:reabrir", args=[self.evento.pk, self.m.pk, a.pk]))
        a.refresh_from_db()
        self.assertFalse(a.enviada)
        self.assertEqual(next(l for l in consolidar(self.m) if l.equipe == self.e1).media, Decimal("12"))

    def test_formulario_mudou_preserva_original(self):
        self.client.force_login(self.av1)
        self.client.post(self.url(self.e1), self.resp() | {"salvar": "1"})
        novo = self.form.duplicar("F2")
        self.m.formulario = novo
        self.m.save()
        r = self.client.get(self.url(self.e1))
        self.assertContains(r, "O formulário da modalidade mudou")
        self.assertEqual(Avaliacao.objects.get(avaliador=self.av1).formulario, self.form)
