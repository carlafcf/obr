import datetime
import io

from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook

from core.models import Usuario
from equipes.models import Equipe
from eventos.models import Arena, Evento, ModalidadeEvento, SalaEntrevista


class ViewsTest(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("adm", password="x", papel="admin")
        self.org = Usuario.objects.create_user("org", password="x", papel="organizador")
        self.outro = Usuario.objects.create_user("org2", password="x", papel="organizador")
        self.aval = Usuario.objects.create_user("av", password="x", avaliador=True)
        self.evento = Evento.objects.create(
            etapa="estadual", uf="PB", cidade="Campina Grande",
            data_inicio=datetime.date(2026, 9, 12), data_fim=datetime.date(2026, 9, 13),
        )
        self.evento.organizadores.add(self.org)
        self.m = ModalidadeEvento.objects.create(
            evento=self.evento, modalidade="resgate", nivel=1, data=datetime.date(2026, 9, 12),
            hora_inicio=datetime.time(8), hora_fim=datetime.time(17),
        )

    def test_paginas_principais(self):
        self.client.force_login(self.org)
        urls = [
            reverse("core:inicio"),
            reverse("eventos:lista"),
            reverse("eventos:criar"),
            reverse("eventos:detalhe", args=[self.evento.pk]),
            reverse("eventos:modalidade_criar", args=[self.evento.pk]),
            reverse("eventos:modalidade_editar", args=[self.evento.pk, self.m.pk]),
            reverse("equipes:lista", args=[self.evento.pk, self.m.pk]),
            reverse("equipes:importar", args=[self.evento.pk, self.m.pk]),
            reverse("equipes:modelo", args=[self.evento.pk, self.m.pk]),
            reverse("cronograma:modalidade", args=[self.evento.pk, self.m.pk]),
            reverse("cronograma:evento", args=[self.evento.pk]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_criar_evento(self):
        self.client.force_login(self.admin)
        self.org.first_name, self.org.last_name = "Carla", "Silva"
        self.org.save()
        r = self.client.get(reverse("eventos:criar"))
        self.assertContains(r, "Carla Silva")
        r = self.client.get(reverse("eventos:municipios") + "?uf=PB")
        self.assertIn("Campina Grande", r.json()["cidades"])
        r = self.client.post(reverse("eventos:criar"), {
            "etapa": "regional", "uf": "PB", "cidade": "João Pessoa", "data_inicio": "2026-10-03",
            "organizadores": [self.org.pk],
        })
        self.assertEqual(r.status_code, 302)
        e = Evento.objects.get(uf="PB", cidade="João Pessoa")
        self.assertEqual(e.nome, "Etapa Regional PB – João Pessoa – 03/10/2026")
        self.assertCountEqual(e.organizadores.all(), [self.org, self.admin])
        r = self.client.post(reverse("eventos:criar"), {
            "etapa": "regional", "uf": "PB", "cidade": "Recife", "data_inicio": "2026-10-03",
        })
        self.assertEqual(r.status_code, 200)

    def test_permissoes(self):
        self.client.force_login(self.outro)
        self.assertEqual(self.client.get(reverse("eventos:detalhe", args=[self.evento.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("core:administracao")).status_code, 403)
        self.client.force_login(self.aval)
        self.assertEqual(self.client.get(reverse("eventos:lista")).status_code, 403)
        self.client.force_login(self.admin)
        for nome in ["core:administracao", "core:usuarios", "entrevistas:lista", "entrevistas:criar",
                     "pontuacao:lista", "pontuacao:criar"]:
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200, nome)
        self.assertEqual(self.client.get(reverse("eventos:detalhe", args=[self.evento.pk])).status_code, 200)

    def test_criar_modalidade_com_arenas_e_salas(self):
        self.client.force_login(self.org)
        dados = {
            "modalidade": "artistica", "nivel": "2", "data": "2026-09-13", "hora_inicio": "08:00", "hora_fim": "12:00",
            "num_rodadas": "1", "duracao_rodada_min": "15", "intervalo_rodadas_min": "30", "tem_entrevista": "on",
            "duracao_entrevista_min": "10", "folga_entrevista_min": "15",
            "arenas-TOTAL_FORMS": "1", "arenas-INITIAL_FORMS": "0", "arenas-0-nome": "Palco 1",
            "salas-TOTAL_FORMS": "1", "salas-INITIAL_FORMS": "0", "salas-0-nome": "Sala A", "salas-0-avaliadores": [self.aval.pk],
        }
        r = self.client.post(reverse("eventos:modalidade_criar", args=[self.evento.pk]), dados)
        self.assertEqual(r.status_code, 302, r.content.decode()[:2000])
        m = self.evento.modalidades.get(modalidade="artistica")
        self.assertEqual(m.arenas.count(), 1)
        self.assertEqual(list(m.salas.get().avaliadores.all()), [self.aval])
        # Repetir a mesma modalidade/nível deve dar erro de formulário, não exceção.
        r = self.client.post(reverse("eventos:modalidade_criar", args=[self.evento.pk]), dados)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "já existe neste evento")

    def test_importar_equipes_e_gerar_cronograma(self):
        outra = ModalidadeEvento.objects.create(
            evento=self.evento, modalidade="resgate", nivel=2, data=datetime.date(2026, 9, 12),
            hora_inicio=datetime.time(8), hora_fim=datetime.time(17),
        )
        Equipe.objects.create(modalidade_evento=outra, nome="Já Inscrita")
        wb = Workbook()
        wb.active.append(["Equipe", "Escola"])
        for i in range(6):
            wb.active.append([f"Time {i}", "Escola X"])
        wb.active.append(["já inscrita", "Escola Y"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        buf.name = "equipes.xlsx"
        url = reverse("equipes:importar", args=[self.evento.pk, self.m.pk])
        self.client.force_login(self.org)
        r = self.client.post(url, {"arquivo": buf})
        self.assertContains(r, "Confirmar importação")
        self.assertContains(r, "já em Resgate N2")
        r = self.client.post(url, {"confirmar": "1", "atualizar_existentes": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.m.equipes.count(), 6)

        Arena.objects.create(modalidade_evento=self.m, nome="Arena 1")
        SalaEntrevista.objects.create(modalidade_evento=self.m, nome="Sala 1")
        url = reverse("cronograma:modalidade", args=[self.evento.pk, self.m.pk])
        self.client.post(url)
        self.assertEqual(self.m.slots.count(), 6 * 4)
        r = self.client.get(url)
        self.assertContains(r, "Nenhum conflito encontrado")
        r = self.client.get(reverse("cronograma:exportar", args=[self.evento.pk, self.m.pk]))
        self.assertEqual(r.status_code, 200)

    def test_admin_cria_formulario_e_regra(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("entrevistas:criar"), {
            "nome": "Entrevista", "modalidade": "resgate", "niveis": ["0", "2"], "ano": "2026", "ativo": "on",
            "perguntas-TOTAL_FORMS": "1", "perguntas-INITIAL_FORMS": "0",
            "perguntas-0-ordem": "1", "perguntas-0-texto": "Explique o robô", "perguntas-0-tipo": "escala",
            "perguntas-0-escala_min": "0", "perguntas-0-escala_max": "10", "perguntas-0-peso": "2",
            "perguntas-0-obrigatoria": "on",
        })
        self.assertEqual(r.status_code, 302)
        r = self.client.post(reverse("pontuacao:criar"), {
            "nome": "Regra", "modalidade": "resgate", "niveis": ["0", "1"], "ano": "2026", "ativo": "on",
            "componentes-TOTAL_FORMS": "1", "componentes-INITIAL_FORMS": "0",
            "componentes-0-ordem": "1", "componentes-0-fonte": "rodadas", "componentes-0-agregacao": "soma_melhores",
            "componentes-0-peso": "1",
            "desempates-TOTAL_FORMS": "0", "desempates-INITIAL_FORMS": "0",
        })
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Informe N.")


class FormularioEntrevistaViewsTest(TestCase):
    def setUp(self):
        from entrevistas.models import FormularioEntrevista, Pergunta

        self.admin = Usuario.objects.create_user("adm", password="x", papel="admin", first_name="Ad")
        self.client.force_login(self.admin)
        self.f26 = FormularioEntrevista.objects.create(nome="Resgate 26", modalidade="resgate", niveis=[0, 1, 2], ano=2026)
        self.f27 = FormularioEntrevista.objects.create(nome="Artística 27", modalidade="artistica", niveis=[2], ano=2027)
        for i, t in enumerate(["A", "B", "C"], start=1):
            Pergunta.objects.create(formulario=self.f26, ordem=i, texto=t)

    def test_lista_ordenada_por_ano_e_filtros(self):
        r = self.client.get(reverse("entrevistas:lista"))
        self.assertEqual([f.nome for f in r.context["object_list"]], ["Artística 27", "Resgate 26"])
        nomes = lambda q: [f.nome for f in self.client.get(reverse("entrevistas:lista") + q).context["object_list"]]
        self.assertEqual(nomes("?ano=2026"), ["Resgate 26"])
        self.assertEqual(nomes("?modalidade=artistica"), ["Artística 27"])
        self.assertEqual(nomes("?nivel=0"), ["Resgate 26"])
        self.assertEqual(nomes("?nivel=2"), ["Artística 27", "Resgate 26"])
        self.assertEqual(nomes("?q=artís"), ["Artística 27"])

    def test_duplicar(self):
        r = self.client.post(reverse("entrevistas:duplicar", args=[self.f26.pk]), {"nome": "Resgate 27"})
        copia = self.f26.__class__.objects.get(nome="Resgate 27")
        self.assertRedirects(r, reverse("entrevistas:editar", args=[copia.pk]))
        self.assertEqual(list(copia.perguntas.values_list("texto", flat=True)), ["A", "B", "C"])
        self.assertEqual(copia.niveis, [0, 1, 2])
        self.assertEqual(self.f26.perguntas.count(), 3)

    def test_niveis_invalidos_para_artistica(self):
        r = self.client.post(reverse("entrevistas:criar"), {
            "nome": "X", "modalidade": "artistica", "niveis": ["0", "1"], "ano": "2026",
            "perguntas-TOTAL_FORMS": "0", "perguntas-INITIAL_FORMS": "0",
        })
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "só tem os níveis 1, 2")

    def test_reordenar_e_excluir_perguntas(self):
        ps = list(self.f26.perguntas.order_by("ordem"))
        dados = {
            "nome": "Resgate 26", "modalidade": "resgate", "niveis": ["0", "1", "2"], "ano": "2026", "ativo": "on",
            "perguntas-TOTAL_FORMS": "3", "perguntas-INITIAL_FORMS": "3",
        }
        # Nova ordem: C, A; B excluída
        for i, (p, ordem) in enumerate(zip(ps, [2, 9, 1])):
            dados.update({f"perguntas-{i}-id": p.pk, f"perguntas-{i}-formulario": self.f26.pk,
                          f"perguntas-{i}-ordem": ordem, f"perguntas-{i}-texto": p.texto, f"perguntas-{i}-tipo": "escala",
                          f"perguntas-{i}-escala_min": 0, f"perguntas-{i}-escala_max": 10, f"perguntas-{i}-peso": "1.00"})
        dados["perguntas-1-DELETE"] = "on"
        r = self.client.post(reverse("entrevistas:editar", args=[self.f26.pk]), dados)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(list(self.f26.perguntas.order_by("ordem").values_list("texto", "ordem")), [("C", 1), ("A", 2)])


class AlternarAtivoTest(TestCase):
    def test_inativar_e_ativar_formulario(self):
        from entrevistas.models import FormularioEntrevista

        admin = Usuario.objects.create_user("adm", password="x", papel="admin", first_name="Ad")
        self.client.force_login(admin)
        f = FormularioEntrevista.objects.create(nome="F", modalidade="resgate", niveis=[0], ano=2026)
        url = reverse("entrevistas:alternar_ativo", args=[f.pk])
        r = self.client.post(url, {"next": "/administracao/formularios/?ano=2026"})
        self.assertRedirects(r, "/administracao/formularios/?ano=2026", fetch_redirect_response=False)
        f.refresh_from_db()
        self.assertFalse(f.ativo)
        r = self.client.post(url, {"next": "https://outro-site.com/"})
        self.assertRedirects(r, reverse("entrevistas:lista"), fetch_redirect_response=False)
        f.refresh_from_db()
        self.assertTrue(f.ativo)
        self.assertContains(self.client.get(reverse("entrevistas:lista")), "Inativar")


class RegraViewsTest(TestCase):
    def setUp(self):
        from pontuacao.models import ComponenteNota, CriterioDesempate, RegraNotaFinal, TipoDesempate

        self.admin = Usuario.objects.create_user("adm", password="x", papel="admin", first_name="Ad")
        self.client.force_login(self.admin)
        self.r26 = RegraNotaFinal.objects.create(nome="Resgate 26", modalidade="resgate", niveis=[0, 1, 2], ano=2026)
        self.r27 = RegraNotaFinal.objects.create(nome="Artística 27", modalidade="artistica", niveis=[2], ano=2027)
        ComponenteNota.objects.create(regra=self.r26, ordem=1, fonte="rodadas", agregacao="soma_melhores", n_melhores=2)
        self.maior_rodada = TipoDesempate.objects.get(codigo="maior_rodada")
        self.menor_tempo = TipoDesempate.objects.get(codigo="menor_tempo")
        CriterioDesempate.objects.create(regra=self.r26, ordem=1, tipo=self.maior_rodada)

    def dados(self, **extra):
        d = {
            "nome": "Regra", "modalidade": "resgate", "niveis": ["0", "2"], "ano": "2026", "ativo": "on",
            "componentes-TOTAL_FORMS": "0", "componentes-INITIAL_FORMS": "0",
            "desempates-TOTAL_FORMS": "0", "desempates-INITIAL_FORMS": "0",
        }
        d.update(extra)
        return d

    def test_lista_ordenada_por_ano_e_filtros(self):
        nomes = lambda q="": [r.nome for r in self.client.get(reverse("pontuacao:lista") + q).context["object_list"]]
        self.assertEqual(nomes(), ["Artística 27", "Resgate 26"])
        self.assertEqual(nomes("?ano=2026"), ["Resgate 26"])
        self.assertEqual(nomes("?modalidade=artistica"), ["Artística 27"])
        self.assertEqual(nomes("?nivel=0"), ["Resgate 26"])
        self.assertEqual(nomes("?q=resg"), ["Resgate 26"])

    def test_ano_padrao_e_niveis(self):
        from django.utils import timezone

        r = self.client.get(reverse("pontuacao:criar"))
        self.assertEqual(r.context["form"]["ano"].value(), timezone.localdate().year)
        r = self.client.post(reverse("pontuacao:criar"), self.dados(modalidade="artistica", niveis=["0", "1"]))
        self.assertContains(r, "Artística só tem os níveis 1, 2")

    def test_fontes_por_modalidade_e_outro(self):
        base = {"componentes-TOTAL_FORMS": "1", "componentes-0-ordem": "1", "componentes-0-agregacao": "soma_todas",
                "componentes-0-peso": "1"}
        r = self.client.post(reverse("pontuacao:criar"), self.dados(**base, **{"componentes-0-fonte": "apresentacao"}))
        self.assertContains(r, "não se aplica a Resgate")
        r = self.client.post(reverse("pontuacao:criar"), self.dados(**base, **{"componentes-0-fonte": "outro"}))
        self.assertContains(r, "Dê um nome para esta fonte")
        r = self.client.post(reverse("pontuacao:criar"), self.dados(
            **base, **{"componentes-0-fonte": "outro", "componentes-0-fonte_nome": "Diário de bordo"}))
        self.assertEqual(r.status_code, 302)
        from pontuacao.models import RegraNotaFinal

        regra = RegraNotaFinal.objects.get(nome="Regra")
        self.assertEqual(regra.niveis, [0, 2])
        self.assertIn("Diário de bordo", regra.descricao_formula())

    def test_reordenar_desempates(self):
        url = reverse("pontuacao:editar", args=[self.r26.pk])
        c = self.r26.desempates.get()
        r = self.client.post(url, self.dados(**{
            "desempates-TOTAL_FORMS": "2", "desempates-INITIAL_FORMS": "1",
            "desempates-0-id": str(c.pk), "desempates-0-ordem": "5", "desempates-0-tipo": str(self.maior_rodada.pk),
            "desempates-1-ordem": "1", "desempates-1-tipo": str(self.menor_tempo.pk),
        }))
        self.assertRedirects(r, url, fetch_redirect_response=False)
        self.assertEqual([(d.ordem, d.tipo.codigo) for d in self.r26.desempates.all()],
                         [(1, "menor_tempo"), (2, "maior_rodada")])

    def test_linha_nova_excluida_nao_atrapalha(self):
        # Linha nova apagada na tela vai marcada para exclusão, sem dados.
        r = self.client.post(reverse("pontuacao:criar"), self.dados(**{
            "desempates-TOTAL_FORMS": "2",
            "desempates-0-ordem": "3", "desempates-0-DELETE": "on",
            "desempates-1-ordem": "1", "desempates-1-tipo": str(self.menor_tempo.pk),
        }))
        self.assertEqual(r.status_code, 302)

    def test_desempate_de_outra_modalidade_e_repetido(self):
        from pontuacao.models import TipoDesempate

        apresentacao = TipoDesempate.objects.get(codigo="maior_apresentacao")
        r = self.client.post(reverse("pontuacao:criar"), self.dados(**{
            "desempates-TOTAL_FORMS": "3",
            "desempates-0-ordem": "1", "desempates-0-tipo": str(apresentacao.pk),
            "desempates-1-ordem": "2", "desempates-1-tipo": str(self.menor_tempo.pk),
            "desempates-2-ordem": "3", "desempates-2-tipo": str(self.menor_tempo.pk),
        }))
        self.assertContains(r, "não se aplica a Resgate")
        self.assertContains(r, "Critério repetido")

    def test_novo_tipo_de_desempate(self):
        url = reverse("pontuacao:tipo_desempate_criar")
        r = self.client.post(url, {"nome": "Menor número de intervenções", "modalidades": ["resgate"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["modalidades"], ["resgate"])
        r = self.client.post(url, {"nome": "menor número  de intervenções", "modalidades": ["resgate"]})
        self.assertEqual(r.status_code, 400)
        # O novo tipo aparece no editor de qualquer regra.
        self.assertContains(self.client.get(reverse("pontuacao:editar", args=[self.r27.pk])), "Menor número de intervenções")

    def test_duplicar(self):
        r = self.client.post(reverse("pontuacao:duplicar", args=[self.r26.pk]), {"nome": "Cópia"})
        from pontuacao.models import RegraNotaFinal

        copia = RegraNotaFinal.objects.get(nome="Cópia")
        self.assertRedirects(r, reverse("pontuacao:editar", args=[copia.pk]), fetch_redirect_response=False)
        self.assertEqual(copia.niveis, [0, 1, 2])
        self.assertEqual(copia.componentes.count(), 1)
        self.assertEqual(copia.desempates.count(), 1)
        self.assertEqual(self.r26.componentes.count(), 1)


class CadastroEAcessoTest(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("adm", password="x", papel="admin", first_name="Ad")
        self.org = Usuario.objects.create_user("org", password="x", papel="organizador", first_name="Org")

    def cadastrar(self, **extra):
        dados = {"first_name": "Maria", "last_name": "Silva", "email": "maria@escola.br", "username": "maria",
                 "password1": "senha-forte-123", "password2": "senha-forte-123", "pedido": "avaliador"}
        dados.update(extra)
        return self.client.post(reverse("core:cadastro"), dados)

    def test_cadastro_cria_conta_sem_funcao_e_entra(self):
        r = self.cadastrar()
        self.assertRedirects(r, reverse("core:inicio"), fetch_redirect_response=False)
        u = Usuario.objects.get(username="maria")
        self.assertEqual((u.papel, u.avaliador, u.pedido), ("usuario", False, "avaliador"))
        self.assertTrue(u.sem_acesso)
        r = self.client.get(reverse("core:inicio"))
        self.assertContains(r, "Aguardando liberação")
        # Sem função: não vê eventos nem a lista de avaliadores.
        self.assertEqual(self.client.get(reverse("eventos:lista")).status_code, 403)
        self.assertEqual(self.client.get(reverse("core:avaliadores")).status_code, 403)

    def test_cadastro_nao_escolhe_papel_e_email_unico(self):
        self.cadastrar(papel="admin")
        self.assertEqual(Usuario.objects.get(username="maria").papel, "usuario")
        self.client.logout()
        r = self.cadastrar(username="outra", email="MARIA@escola.br")
        self.assertContains(r, "Já existe uma conta com este e-mail")

    def test_organizador_aprova_pedido_de_avaliador_mas_nao_de_organizador(self):
        quer_avaliar = Usuario.objects.create_user("a", password="x", pedido="avaliador")
        quer_organizar = Usuario.objects.create_user("o", password="x", pedido="organizador")
        self.client.force_login(self.org)
        r = self.client.get(reverse("core:avaliadores"))
        self.assertContains(r, "Pedidos para ser avaliador")
        self.client.post(reverse("core:pedido_responder", args=[quer_avaliar.pk, "aprovar"]))
        quer_avaliar.refresh_from_db()
        self.assertTrue(quer_avaliar.avaliador)
        self.assertEqual((quer_avaliar.pedido, quer_avaliar.avaliador_marcado_por), ("", self.org))
        r = self.client.post(reverse("core:pedido_responder", args=[quer_organizar.pk, "aprovar"]))
        self.assertEqual(r.status_code, 403)

    def test_admin_aprova_e_recusa_organizador(self):
        quer = Usuario.objects.create_user("o", password="x", pedido="organizador")
        outro = Usuario.objects.create_user("o2", password="x", pedido="organizador")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("core:usuarios")), "Pedidos de acesso")
        self.client.post(reverse("core:pedido_responder", args=[quer.pk, "aprovar"]))
        self.client.post(reverse("core:pedido_responder", args=[outro.pk, "recusar"]))
        quer.refresh_from_db(); outro.refresh_from_db()
        self.assertEqual((quer.papel, quer.pedido), ("organizador", ""))
        self.assertEqual((outro.papel, outro.pedido), ("usuario", ""))

    def test_organizador_marca_e_desmarca_avaliador(self):
        pessoa = Usuario.objects.create_user("p", password="x", first_name="Pessoa")
        self.client.force_login(self.org)
        self.client.post(reverse("core:avaliadores"), {"usuarios": [pessoa.pk]})
        pessoa.refresh_from_db()
        self.assertTrue(pessoa.avaliador)
        self.client.post(reverse("core:avaliador_remover", args=[pessoa.pk]))
        pessoa.refresh_from_db()
        self.assertFalse(pessoa.avaliador)

    def test_sala_so_aceita_avaliadores_marcados(self):
        from eventos.forms import SalaForm

        marcado = Usuario.objects.create_user("m", password="x", avaliador=True)
        nao = Usuario.objects.create_user("n", password="x")
        form = SalaForm()
        self.assertIn(marcado, form.fields["avaliadores"].queryset)
        self.assertNotIn(nao, form.fields["avaliadores"].queryset)
        self.assertFalse(SalaForm({"nome": "S", "avaliadores": [nao.pk]}).is_valid())
        self.assertTrue(SalaForm({"nome": "S", "avaliadores": [marcado.pk]}).is_valid())
