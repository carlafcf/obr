import datetime
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import Usuario
from equipes.models import Equipe
from eventos.models import Arena, Evento, ModalidadeEvento
from rodadas.models import FichaRodada, Parametro, RegistroRodada
from seguranca import servico, totp
from seguranca.models import Aparelho, Atividade, DoisFatores


def _evento(dias_a_frente=1):
    hoje = timezone.localdate() + datetime.timedelta(days=dias_a_frente)
    evento = Evento.objects.create(etapa="estadual", uf="PB", cidade="Campina Grande", data_inicio=hoje)
    ficha = FichaRodada.objects.create(nome="Ficha", niveis=[1], ano=hoje.year, tempo_maximo=300)
    Parametro.objects.create(ficha=ficha, ordem=1, nome="Gap", codigo="gap", tipo="contador", pontos=10, maximo=5)
    m = ModalidadeEvento.objects.create(evento=evento, modalidade="resgate", nivel=1, data=hoje,
                                        hora_inicio=datetime.time(8), hora_fim=datetime.time(17), num_rodadas=1,
                                        ficha_rodada=ficha)
    return evento, m


@override_settings(OBR_SEGURANCA=True)
class LiberacaoTest(TestCase):
    def setUp(self):
        self.org = Usuario.objects.create_user("org", password="x", papel="organizador")
        self.juiz = Usuario.objects.create_user("juiz", password="x", avaliador=True)
        self.estranho = Usuario.objects.create_user("estranho", password="x", avaliador=True)
        self.evento, self.m = _evento()
        self.evento.organizadores.add(self.org)
        self.arena = Arena.objects.create(modalidade_evento=self.m, nome="Arena 1")
        self.arena.juizes.add(self.juiz)
        self.equipe = Equipe.objects.create(modalidade_evento=self.m, nome="Alfa")
        self.config = servico.config_de(self.evento)
        self.url_arena = reverse("rodadas:arena", args=[self.arena.pk])
        self.url_pontuar = reverse("rodadas:pontuar", args=[self.arena.pk, self.equipe.pk, 1])

    def dados(self, gap):
        return {f"q{self.m.ficha_rodada.parametros.get().pk}": gap, "tempo": 60}

    def entrar_org(self):
        self.client.force_login(self.org)
        sessao = self.client.session
        sessao["2fa_ok"] = self.org.pk
        sessao.save()

    def test_sem_liberacao_nao_abre_nem_salva(self):
        self.client.force_login(self.juiz)
        r = self.client.get(self.url_arena)
        self.assertRedirects(r, reverse("seguranca:liberar", args=[self.evento.pk]) + "?next=" + self.url_arena,
                             fetch_redirect_response=False)
        r = self.client.post(self.url_pontuar, self.dados(2))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(RegistroRodada.objects.exists())

    def test_qr_libera_e_permite_salvar(self):
        servico.manter_qr_aberto(self.config)
        codigo = servico.codigo_rotativo(self.config)
        self.client.force_login(self.juiz)
        r = self.client.get(reverse("seguranca:liberar", args=[self.evento.pk]) + f"?c={codigo}&next={self.url_arena}")
        self.assertRedirects(r, self.url_arena, fetch_redirect_response=False)
        ap = Aparelho.objects.get()
        self.assertTrue(ap.valido)
        self.assertEqual(ap.metodo, "qr")
        self.assertEqual(timezone.localtime(ap.valido_ate).date(), self.evento.data_inicio)
        self.assertEqual(self.client.get(self.url_arena).status_code, 200)
        self.client.post(self.url_pontuar, self.dados(2))
        self.assertEqual(RegistroRodada.objects.get().pontos, 20)
        nota = Atividade.objects.get(tipo=Atividade.Tipo.NOTA)
        self.assertEqual(nota.aparelho, ap)
        self.assertIn("menos de 5 minutos", nota.alerta)

    def test_outro_navegador_nao_herda(self):
        servico.manter_qr_aberto(self.config)
        self.client.force_login(self.juiz)
        self.client.get(reverse("seguranca:liberar", args=[self.evento.pk]) + f"?c={servico.codigo_rotativo(self.config)}")
        self.client.cookies.pop(servico.COOKIE_APARELHO)
        self.assertEqual(self.client.get(self.url_arena).status_code, 302)

    def test_codigo_errado_vencido_e_qr_fechado(self):
        self.client.force_login(self.juiz)
        url = reverse("seguranca:liberar", args=[self.evento.pk])
        codigo = servico.codigo_rotativo(self.config)
        self.client.post(url, {"codigo": codigo})  # tela do QR não está aberta
        self.assertFalse(Aparelho.objects.filter(status="liberado").exists())
        servico.manter_qr_aberto(self.config)
        antigo = servico.codigo_rotativo(self.config, int(timezone.now().timestamp() // 30) - 5)
        self.client.post(url, {"codigo": antigo})
        self.assertFalse(Aparelho.objects.filter(status="liberado").exists())
        for _ in range(4):
            self.client.post(url, {"codigo": "000000"})
        r = self.client.post(url, {"codigo": codigo})  # certo, mas bloqueado por excesso de erros
        self.assertContains(r, "Muitos códigos errados")
        self.assertFalse(Aparelho.objects.filter(status="liberado").exists())

    def test_quem_nao_esta_no_evento_nao_libera(self):
        servico.manter_qr_aberto(self.config)
        self.client.force_login(self.estranho)
        r = self.client.get(reverse("seguranca:liberar", args=[self.evento.pk]) + f"?c={servico.codigo_rotativo(self.config)}")
        self.assertContains(r, "não está em nenhuma arena")
        self.assertFalse(Aparelho.objects.exists())

    def test_plano_b_lista_e_revogacao(self):
        self.client.force_login(self.juiz)
        url = reverse("seguranca:liberar", args=[self.evento.pk])
        self.client.post(url, {"pedir": "1"})
        ap = Aparelho.objects.get()
        self.assertEqual(ap.status, "pendente")
        self.assertContains(self.client.get(url), ap.codigo_pedido)
        # o juiz não aprova o próprio pedido
        r = self.client.post(reverse("seguranca:aparelho_acao", args=[self.evento.pk, ap.pk, "aprovar"]))
        self.assertEqual(r.status_code, 403)
        juiz_cookies = self.client.cookies
        self.entrar_org()
        self.client.post(reverse("seguranca:aparelho_acao", args=[self.evento.pk, ap.pk, "aprovar"]))
        ap.refresh_from_db()
        self.assertTrue(ap.valido)
        self.assertEqual(ap.liberado_por, self.org)
        self.client.post(reverse("seguranca:aparelho_acao", args=[self.evento.pk, ap.pk, "revogar"]))
        ap.refresh_from_db()
        self.assertEqual(ap.status, "revogado")
        self.client.cookies = juiz_cookies
        self.client.force_login(self.juiz)
        self.assertEqual(self.client.get(self.url_arena).status_code, 302)

    def test_validade_e_organizador_dispensado(self):
        self.entrar_org()
        self.assertEqual(self.client.get(self.url_arena).status_code, 200)
        ap = Aparelho.objects.create(evento=self.evento, usuario=self.juiz, chave_hash="x")
        ap.liberar("lista", ate=timezone.now() + datetime.timedelta(days=1))
        novo = timezone.localtime() + datetime.timedelta(hours=2)
        self.client.post(reverse("seguranca:evento", args=[self.evento.pk]), {
            "exigir_liberacao": "on", "validade": novo.strftime("%Y-%m-%dT%H:%M"), "janela_margem_min": 30})
        ap.refresh_from_db()
        self.assertEqual(timezone.localtime(ap.valido_ate).strftime("%H:%M"), novo.strftime("%H:%M"))
        self.assertEqual(self.client.get(reverse("seguranca:evento", args=[self.evento.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("seguranca:qr", args=[self.evento.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("seguranca:qr_codigo", args=[self.evento.pk])).json()["codigo"].replace(" ", ""),
                         servico.codigo_rotativo(servico.config_de(self.evento)))

    def test_janela_de_horario(self):
        self.config.exigir_liberacao = False
        self.config.janela_ativa = True
        self.config.save()
        self.client.force_login(self.juiz)
        self.client.post(self.url_pontuar, self.dados(1))  # evento é amanhã
        self.assertFalse(RegistroRodada.objects.exists())
        self.assertTrue(Atividade.objects.filter(tipo=Atividade.Tipo.BLOQUEIO).exists())


@override_settings(OBR_SEGURANCA=True)
class LoginEDoisFatoresTest(TestCase):
    def setUp(self):
        self.org = Usuario.objects.create_user("org", password="senha-forte-123", papel="organizador")

    def test_bloqueio_apos_5_erros(self):
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "org", "password": "errada"})
        r = self.client.post(reverse("login"), {"username": "org", "password": "senha-forte-123"})
        self.assertContains(r, "bloqueado")
        self.assertNotIn("_auth_user_id", self.client.session)
        servico.limpar_erros("login", "org")
        r = self.client.post(reverse("login"), {"username": "org", "password": "senha-forte-123"})
        self.assertEqual(r.status_code, 302)

    def test_dois_fatores(self):
        self.client.force_login(self.org)
        r = self.client.get(reverse("eventos:lista"))
        self.assertTrue(r["Location"].startswith(reverse("seguranca:2fa_configurar")))
        self.client.get(reverse("seguranca:2fa_configurar"))
        df = DoisFatores.objects.get(usuario=self.org)
        r = self.client.post(reverse("seguranca:2fa_configurar"), {"codigo": "000000" if totp.codigo_atual(df.segredo) != "000000" else "111111"})
        self.assertContains(r, "não confere")
        r = self.client.post(reverse("seguranca:2fa_configurar"), {"codigo": totp.codigo_atual(df.segredo)})
        self.assertContains(r, "códigos de recuperação")
        codigos = r.context["codigos"]
        self.assertEqual(self.client.get(reverse("eventos:lista")).status_code, 200)
        # nova sessão, sem o aparelho lembrado: pede o código; o mesmo código não vale duas vezes
        self.client.logout()
        self.client.cookies.clear()
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("eventos:lista")).status_code, 302)
        r = self.client.post(reverse("seguranca:2fa_verificar"), {"codigo": totp.codigo_atual(df.segredo)})
        self.assertContains(r, "não confere")
        r = self.client.post(reverse("seguranca:2fa_verificar"), {"codigo": codigos[0], "lembrar": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get(reverse("eventos:lista")).status_code, 200)
        df.refresh_from_db()
        self.assertEqual(len(df.codigos_recuperacao), 7)
        # aparelho lembrado: nova sessão entra direto (logout() do cliente de teste apaga os cookies)
        lembrete = self.client.cookies["obr_2fa"].value
        self.client.logout()
        self.client.cookies["obr_2fa"] = lembrete
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("eventos:lista")).status_code, 200)
        # redefinir invalida o aparelho lembrado
        df.ativo, df.versao = False, df.versao + 1
        df.save()
        self.client.logout()
        self.client.cookies["obr_2fa"] = lembrete
        self.client.force_login(self.org)
        self.assertEqual(self.client.get(reverse("eventos:lista")).status_code, 302)

    def test_senha_minima_gestor(self):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            validate_password("abc12345xy"[:9], self.org)
        validate_password("Robotica-2026", self.org)

    def test_totp_rfc(self):
        import base64
        s = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(totp.codigo_atual(s, 59), "287082")
        self.assertEqual(totp.conferir(s, "287082", agora=59), 1)
        self.assertIsNone(totp.conferir(s, "287082", ultimo_passo=1, agora=59))
