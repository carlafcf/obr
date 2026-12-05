"""Importação e modelo de planilha de equipes (.xlsx)."""
import io
import unicodedata

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

# Coluna canônica -> nomes aceitos no cabeçalho (sem acento, minúsculos)
COLUNAS = {
    "nome": ["equipe", "nome", "nome da equipe", "time"],
    "escola": ["escola", "instituicao", "instituicao de ensino"],
    "cidade": ["cidade", "municipio"],
    "uf": ["uf", "estado"],
    "tecnico": ["tecnico", "tecnico responsavel", "professor", "orientador"],
    "email": ["email", "e-mail", "email de contato", "e-mail de contato"],
    "integrantes": ["integrantes", "membros", "alunos", "participantes"],
}
CABECALHO_MODELO = ["Equipe", "Escola", "Cidade", "UF", "Técnico", "E-mail", "Integrantes"]


def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return " ".join(texto.lower().strip().split())


def gerar_modelo():
    """Retorna os bytes de um .xlsx modelo para preenchimento."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Equipes"
    ws.append(CABECALHO_MODELO)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E79")
    ws.append(["Robôs do Sertão", "EE Exemplo", "Campina Grande", "PB", "Maria Silva", "maria@exemplo.com",
               "Ana; João; Pedro"])
    for col, largura in zip("ABCDEFG", [30, 35, 20, 6, 25, 30, 45]):
        ws.column_dimensions[col].width = largura
    ws2 = wb.create_sheet("Instruções")
    for linha in [
        "Preencha uma equipe por linha na aba 'Equipes'. Apenas a coluna 'Equipe' é obrigatória.",
        "Integrantes: separe os nomes por ponto e vírgula (;) ou quebra de linha.",
        "Apague a linha de exemplo antes de enviar.",
        "Envie uma planilha por modalidade/nível.",
    ]:
        ws2.append([linha])
    ws2.column_dimensions["A"].width = 100
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class ErroPlanilha(Exception):
    pass


def ler_planilha(arquivo):
    """Lê o .xlsx e retorna (linhas, erros).

    linhas: lista de dicts com as colunas canônicas + "linha" (nº da linha na planilha).
    erros: lista de mensagens por linha.
    """
    try:
        wb = load_workbook(arquivo, read_only=True, data_only=True)
    except Exception as exc:  # arquivo corrompido ou não-xlsx
        raise ErroPlanilha("Não foi possível ler o arquivo. Envie uma planilha .xlsx válida.") from exc

    ws = wb["Equipes"] if "Equipes" in wb.sheetnames else wb.worksheets[0]
    linhas_brutas = list(ws.iter_rows(values_only=True))
    wb.close()

    # Encontra a linha de cabeçalho (a primeira que contém uma coluna de nome de equipe).
    mapa, idx_cab = None, None
    for idx, linha in enumerate(linhas_brutas[:10]):
        normalizados = [_normalizar(c) for c in linha]
        candidato = {}
        for chave, apelidos in COLUNAS.items():
            for pos, valor in enumerate(normalizados):
                if valor in apelidos:
                    candidato[chave] = pos
                    break
        if "nome" in candidato:
            mapa, idx_cab = candidato, idx
            break
    if mapa is None:
        raise ErroPlanilha("Cabeçalho não encontrado: a planilha precisa de uma coluna 'Equipe'.")

    linhas, erros, vistos = [], [], set()
    for num, linha in enumerate(linhas_brutas[idx_cab + 1 :], start=idx_cab + 2):
        if not any(c not in (None, "") for c in linha):
            continue
        dados = {}
        for chave, pos in mapa.items():
            valor = linha[pos] if pos < len(linha) else None
            dados[chave] = "" if valor is None else str(valor).strip()
        dados["uf"] = dados.get("uf", "")[:2].upper()
        integrantes = dados.get("integrantes", "").replace(";", "\n")
        dados["integrantes"] = "\n".join(n.strip() for n in integrantes.splitlines() if n.strip())
        dados["linha"] = num
        if not dados["nome"]:
            erros.append(f"Linha {num}: nome da equipe vazio.")
            continue
        chave_nome = _normalizar(dados["nome"])
        if chave_nome in vistos:
            erros.append(f"Linha {num}: equipe '{dados['nome']}' repetida na planilha.")
            continue
        vistos.add(chave_nome)
        linhas.append(dados)
    if not linhas and not erros:
        erros.append("A planilha não tem equipes.")
    return linhas, erros


def nome_normalizado(nome):
    return _normalizar(nome)
