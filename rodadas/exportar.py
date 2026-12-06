import io

from openpyxl import Workbook

from cronograma.exportar import _cabecalho

from .models import RegistroRodada
from .servico import consolidar


def exportar_xlsx(modalidade):
    linhas, componente = consolidar(modalidade)
    n = modalidade.num_rodadas
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    colunas = ["Equipe", "Escola"] + [f"Rodada {i}" for i in range(1, n + 1)] + ["Melhor", "Soma"]
    if componente:
        colunas.append("Pela regra")
    _cabecalho(ws, colunas, [32, 30] + [11] * n + [10, 10, 12])
    for l in linhas:
        ws.append([l.equipe.nome, l.equipe.escola]
                  + [float(r.pontos) if r else None for r in l.rodadas]
                  + [float(l.melhor) if l.melhor is not None else None, float(l.soma) if l.soma is not None else None]
                  + ([float(l.nota_regra) if l.nota_regra is not None else None] if componente else []))

    ws = wb.create_sheet("Detalhe")
    _cabecalho(ws, ["Equipe", "Rodada", "Arena", "Juiz(a)", "Tempo", "Parâmetro", "Quantidade", "Pontos cada", "Pontos",
                    "Nota da rodada", "Alterada?"], [30, 8, 14, 22, 8, 26, 11, 11, 9, 13, 10])
    registros = (RegistroRodada.objects.filter(equipe__modalidade_evento=modalidade)
                 .select_related("equipe", "arena", "juiz").prefetch_related("itens")
                 .order_by("equipe__nome", "numero"))
    for r in registros:
        for i in r.itens.all():
            ws.append([r.equipe.nome, r.numero, r.arena.nome if r.arena else "", str(r.juiz), r.tempo_display,
                       i.nome, i.quantidade, float(i.pontos_unidade), float(i.pontos), float(r.pontos),
                       "sim" if r.historico else ""])
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()
