import io

from django.test import SimpleTestCase
from openpyxl import Workbook, load_workbook

from equipes.planilha import ErroPlanilha, gerar_modelo, ler_planilha


def xlsx(linhas):
    wb = Workbook()
    for l in linhas:
        wb.active.append(l)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


class PlanilhaTest(SimpleTestCase):
    def test_cabecalho_com_acentos_e_sinonimos(self):
        arquivo = xlsx([
            ["Lista de equipes"],
            ["Nome da Equipe", "Instituição", "Município", "Estado", "Técnico Responsável", "Membros"],
            ["Robôs", "EE A", "Recife", "pe", "Ana", "João; Maria"],
            [None, None],
            ["Robôs ", "dup"],
            ["", "EE B"],
        ])
        linhas, erros = ler_planilha(arquivo)
        self.assertEqual(len(linhas), 1)
        l = linhas[0]
        self.assertEqual((l["nome"], l["escola"], l["cidade"], l["uf"], l["tecnico"]), ("Robôs", "EE A", "Recife", "PE", "Ana"))
        self.assertEqual(l["integrantes"], "João\nMaria")
        self.assertEqual(len(erros), 2)  # duplicada + nome vazio

    def test_sem_coluna_equipe(self):
        with self.assertRaises(ErroPlanilha):
            ler_planilha(xlsx([["Escola", "Cidade"], ["A", "B"]]))

    def test_arquivo_invalido(self):
        with self.assertRaises(ErroPlanilha):
            ler_planilha(io.BytesIO(b"isto nao e um xlsx"))

    def test_modelo_e_lido_pelo_importador(self):
        wb = load_workbook(io.BytesIO(gerar_modelo()))
        self.assertIn("Equipes", wb.sheetnames)
        linhas, erros = ler_planilha(io.BytesIO(gerar_modelo()))
        self.assertEqual(len(linhas), 1)
        self.assertEqual(erros, [])
