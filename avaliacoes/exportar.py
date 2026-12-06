import io

from openpyxl import Workbook

from cronograma.exportar import _cabecalho

from .models import Avaliacao
from .resultados import consolidar


def exportar_xlsx(modalidade):
    linhas = consolidar(modalidade)
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    _cabecalho(ws, ["Equipe", "Escola", "Sala", "Horário", "Enviadas", "Esperadas", "Média", "Máximo", "%",
                    "Divergência (p.p.)"], [32, 30, 16, 9, 9, 10, 9, 9, 8, 16])
    for l in linhas:
        ws.append([
            l.equipe.nome, l.equipe.escola, l.sala.nome if l.sala else "", l.hora.strftime("%H:%M") if l.hora else "",
            len(l.enviadas), len(l.esperados), float(l.media) if l.media is not None else None,
            float(l.maximo) if l.maximo is not None else None,
            round(l.percentual, 1) if l.percentual is not None else None,
            round(l.amplitude, 1) if len(l.enviadas) > 1 else None,
        ])

    ws = wb.create_sheet("Respostas")
    _cabecalho(ws, ["Equipe", "Avaliador(a)", "Situação", "Nº", "Pergunta", "Resposta", "Pontos", "Máx."],
               [30, 24, 10, 5, 50, 30, 8, 8])
    avaliacoes = (
        Avaliacao.objects.filter(equipe__modalidade_evento=modalidade, tipo=Avaliacao.Tipo.ENTREVISTA)
        .select_related("equipe", "avaliador").prefetch_related("respostas")
        .order_by("equipe__nome", "avaliador__first_name")
    )
    for a in avaliacoes:
        for r in a.respostas.all():
            ws.append([a.equipe.nome, str(a.avaliador), a.get_status_display(), r.ordem, r.pergunta_texto,
                       r.exibir(), float(r.pontos), float(r.pontos_max)])
        ws.append([a.equipe.nome, str(a.avaliador), a.get_status_display(), "", "TOTAL", "",
                   float(a.total), float(a.maximo)])

    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()
