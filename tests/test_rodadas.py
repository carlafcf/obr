import datetime
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from core.models import Usuario
from equipes.models import Equipe
from eventos.models import Arena, Evento, ModalidadeEvento
from rodadas import formula
from rodadas.models import FichaRodada, Parametro, RegistroRodada


class FormulaTest(TestCase):
    def test_calculo(self):
        v = {"soma": 100, "gap": 30, "n_gap": 3, "n_saida": 1, "tempo": 400, "tempo_max": 480}
        self.assertEqual(formula.calcular("", v), Decimal("100.00"))
        self.assertEqual(formula.calcular("soma * se(n_saida, 1.2, 1)", v), Decimal("120.00"))
        self.assertEqual(formula.calcular("(gap + 10) × 2", v), Decimal("80.00"))
        self.assertEqual(formula.calcular("se(tempo <= tempo_max e n_gap > 2, 1, 0)", v), Decimal("1.00"))
        self.assertEqual(formula.calcular("max(soma - 200, 0)", v), Decimal("0.00"))
        self.assertEqual(formula.calcular("soma / 0", v), Decimal("0.00"))
        self.assertEqual(formula.substituir("gap * 2 + soma", v), "30 * 2 + 100")

    def test_validacao(self):
        nomes = ["soma", "gap", "n_gap"]
        self.assertIsNone(formula.validar("gap * 2", nomes))
        self.assertIn("não é um parâmetro", formula.validar("vitima * 2", nomes))
        self.assertIn("bem escrita", formula.validar("(gap + 2", nomes))
        self.assertIsNotNone(formula.validar("__import__('os')", nomes))
        self.assertIsNotNone(formula.validar("gap.real", nomes))
        self.assertIsNotNone(formula.validar("[gap]", nomes))
        self.assertEqual(formula.gerar_codigo("Vítima viva!"), "vitima_viva")
        self.assertEqual(formula.gerar_codigo("Soma"), "p_soma")


class RodadasTest(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("adm", password="x", papel="admin")
        self.org = Usuario.objects.create_user("org", password="x", papel="organizador")
        self.org2 = Usuario.objects.create_user("org2", password="x", papel="organizador")
        self.juiz = Usuario.objects.create_user("juiz", password="x", avaliador=True, first_name="Júlio")
        self.outro = Usuario.objects.create_user("outro", password="x", avaliador=True)
        self.ficha = FichaRodada.objects.create(nome="Ficha 2026", niveis=[0, 1, 2], ano=2026, tempo_maximo=300,
                                                formula="soma * se(n_saida, 1.5, 1)")
        self.gap = Parametro.objects.create(ficha=self.ficha, ordem=1, nome="Gap", codigo="gap", tipo="contador",
                                            pontos=10, maximo=5)
        self.saida = Parametro.objects.create(ficha=self.ficha, ordem=2, nome="Saída", codigo="saida", tipo="marcar",
                                              pontos=20)
        self.evento = Evento.objects.create(etapa="estadual", uf="PB", cidade="Campina Grande",
                                            data_inicio=datetime.date(2026, 9, 12))
        self.evento.organizadores.add(self.org)
        self.m = ModalidadeEvento.objects.create(
            evento=self.evento, modalidade="resgate", nivel=1, data=datetime.date(2026, 9, 12),
            hora_inicio=datetime.time(8), hora_fim=datetime.time(17), num_rodadas=2, ficha_rodada=self.ficha,
        )
        self.arena = Arena.objects.create(modalidade_evento=self.m, nome="Arena 1")
        self.arena.juizes.add(self.juiz)
        self.e1 = Equipe.objects.create(modalidade_evento=self.m, nome="Alfa")
        self.e2 = Equipe.objects.create(modalidade_evento=self.m, nome="Beta")

    def url(self, equipe=None, n=1):
        return reverse("rodadas:pontuar", args=[self.arena.pk, (equipe or self.e1).pk, n])

    def dados(self, gap=3, saida=1, tempo=250):
        return {f"q{self.gap.pk}": gap, f"q{self.saida.pk}": saida, "tempo": tempo, "observacoes": "ok"}

    # ------------------------------------------------------------ administração das fichas
    def test_admin_ficha_criar_e_copiar(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("rodadas:fichas")).status_code, 200)
        dados = {
            "nome": "Nova", "niveis": ["1", "2"], "ano": "2026", "tempo_maximo": "8:00", "formula": "gap + vitima_viva",
            "ativo": "on",
            "parametros-TOTAL_FORMS": "2", "parametros-INITIAL_FORMS": "0",
            "parametros-0-ordem": "1", "parametros-0-nome": "Gap", "parametros-0-codigo": "", "parametros-0-tipo": "contador",
            "parametros-0-pontos": "10", "parametros-0-maximo": "", "parametros-0-descricao": "",
            "parametros-1-ordem": "2", "parametros-1-nome": "Vítima viva", "parametros-1-codigo": "",
            "parametros-1-tipo": "marcar", "parametros-1-pontos": "30", "parametros-1-maximo": "4", "parametros-1-descricao": "",
        }
        r = self.client.post(reverse("rodadas:ficha_criar"), dados)
        self.assertEqual(r.status_code, 302, r.content.decode()[:3000] if r.status_code == 200 else "")
        f = FichaRodada.objects.get(nome="Nova")
        self.assertEqual(f.tempo_maximo, 480)
        self.assertEqual([p.codigo for p in f.parametros.all()], ["gap", "vitima_viva"])
        self.assertIsNone(f.parametros.get(codigo="vitima_viva").maximo)
        # Fórmula com parâmetro inexistente é recusada.
        r = self.client.post(reverse("rodadas:ficha_criar"), dados | {"nome": "Ruim", "formula": "gap + rampa"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "“rampa” não é um parâmetro")
        # Códigos repetidos.
        r = self.client.post(reverse("rodadas:ficha_criar"), dados | {"nome": "Rep", "parametros-1-nome": "Gap", "formula": ""})
        self.assertContains(r, "Repetido")
        # Copiar para o ano seguinte.
        r = self.client.post(reverse("rodadas:ficha_duplicar", args=[f.pk]), {"nome": "Nova 2027", "ano": "2027"})
        copia = FichaRodada.objects.get(nome="Nova 2027")
        self.assertRedirects(r, reverse("rodadas:ficha_editar", args=[copia.pk]))
        self.assertEqual(copia.ano, 2027)
        self.assertEqual(copia.parametros.count(), 2)
        self.assertEqual(copia.formula, f.formula)
        # Organizador não acessa a administração das fichas.
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("rodadas:fichas")).status_code, 403)

    # ------------------------------------------------------------ juiz
    def test_acesso(self):
        self.client.force_login(self.outro)
        self.assertEqual(self.client.get(reverse("rodadas:arena", args=[self.arena.pk])).status_code, 403)
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.client.force_login(self.juiz)
        self.assertEqual(self.client.get(reverse("rodadas:arena", args=[self.arena.pk])).status_code, 200)
        self.assertContains(self.client.get(reverse("avaliacoes:minhas_salas")), "Arena 1")
        r = self.client.get(self.url())
        self.assertContains(r, "Gap")
        self.assertContains(r, "5:00")
        self.assertEqual(self.client.get(self.url(n=3)).status_code, 403)
        self.assertEqual(self.client.get(reverse("rodadas:resultados", args=[self.evento.pk, self.m.pk])).status_code, 403)

    def test_juiz_salva_e_nao_altera(self):
        self.client.force_login(self.juiz)
        r = self.client.post(self.url(), self.dados())
        self.assertRedirects(r, self.url() + "?salvo=1", fetch_redirect_response=False)
        reg = RegistroRodada.objects.get(equipe=self.e1, numero=1)
        self.assertEqual(reg.soma, Decimal("50"))  # 3×10 + 20
        self.assertEqual(reg.pontos, Decimal("75"))  # 50 × 1,5
        self.assertEqual(reg.tempo, 250)
        self.assertEqual(reg.juiz, self.juiz)
        self.assertEqual(reg.formula_com_valores(), "50 * se(1, 1.5, 1)")
        # Depois de salvo, o juiz só vê o cálculo.
        r = self.client.get(self.url())
        self.assertContains(r, "Nota da rodada")
        self.assertContains(r, "3 × 10")
        self.assertNotContains(r, "Salvar rodada")
        r = self.client.post(self.url(), self.dados(gap=5))
        reg.refresh_from_db()
        self.assertEqual(reg.pontos, Decimal("75"))
        # Quantidade acima do máximo e rodada inexistente.
        r = self.client.post(self.url(self.e2), self.dados(gap=9))
        self.assertContains(r, "entre 0 e 5")
        self.assertFalse(RegistroRodada.objects.filter(equipe=self.e2).exists())
        # Arena mostra a nota.
        self.assertContains(self.client.get(reverse("rodadas:arena", args=[self.arena.pk])), "75 pts")

    def test_organizador_altera_com_historico(self):
        self.client.force_login(self.juiz)
        self.client.post(self.url(), self.dados())
        reg = RegistroRodada.objects.get(equipe=self.e1, numero=1)
        editar = reverse("rodadas:editar", args=[self.evento.pk, self.m.pk, reg.pk])
        self.assertEqual(self.client.get(editar).status_code, 403)
        # Organizador de outro evento também não.
        self.client.force_login(self.org2)
        self.assertEqual(self.client.post(editar, self.dados(gap=0)).status_code, 403)
        self.client.force_login(self.org)
        self.assertContains(self.client.get(editar), "Salvar alteração")
        r = self.client.post(editar, self.dados(gap=1, saida=0, tempo=280))
        self.assertRedirects(r, reverse("rodadas:detalhe", args=[self.evento.pk, self.m.pk, reg.pk]))
        reg.refresh_from_db()
        self.assertEqual(reg.pontos, Decimal("10"))
        self.assertEqual(reg.juiz, self.juiz)
        self.assertEqual(reg.alterado_por, self.org)
        self.assertEqual(reg.historico[0]["pontos_antes"], "75.00")
        r = self.client.get(reverse("rodadas:detalhe", args=[self.evento.pk, self.m.pk, reg.pk]))
        self.assertContains(r, "Alterada pelo organizador")
        # Resultados e Excel.
        r = self.client.get(reverse("rodadas:resultados", args=[self.evento.pk, self.m.pk]))
        self.assertContains(r, "Alfa")
        self.assertEqual(r.context["feitas"], 1)
        r = self.client.get(reverse("rodadas:exportar", args=[self.evento.pk, self.m.pk]))
        self.assertEqual(r.status_code, 200)
        # Ficha usada não pode ser excluída.
        self.client.force_login(self.admin)
        self.client.post(reverse("rodadas:ficha_excluir", args=[self.ficha.pk]))
        self.assertTrue(FichaRodada.objects.filter(pk=self.ficha.pk).exists())

    def test_juiz_precisa_ser_avaliador(self):
        from eventos.forms import ArenaForm

        leigo = Usuario.objects.create_user("leigo", password="x")
        f = ArenaForm({"nome": "A", "juizes": [leigo.pk]}, instance=Arena(modalidade_evento=self.m))
        self.assertFalse(f.is_valid())
        f = ArenaForm({"nome": "A", "juizes": [self.juiz.pk]}, instance=Arena(modalidade_evento=self.m))
        self.assertTrue(f.is_valid(), f.errors)
