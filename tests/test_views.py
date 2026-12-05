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
        self.aval = Usuario.objects.create_user("av", password="x", papel="avaliador")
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
            "nome": "Regra", "modalidade": "resgate", "ano": "2026", "ativo": "on",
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
