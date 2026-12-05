import io

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def _hora(dt):
    return timezone.localtime(dt).strftime("%H:%M")


def _cabecalho(ws, colunas, larguras):
    ws.append(colunas)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E79")
    for i, largura in enumerate(larguras):
        ws.column_dimensions[chr(65 + i)].width = largura
    ws.freeze_panes = "A2"


def exportar_xlsx(modalidade):
    slots = list(modalidade.slots.select_related("equipe", "arena", "sala").order_by("inicio"))
    wb = Workbook()

    ws = wb.active
    ws.title = f"{modalidade.nome_rodada}s"[:31]
    _cabecalho(ws, ["Início", "Fim", modalidade.nome_arena, "Equipe", modalidade.nome_rodada], [8, 8, 18, 35, 12])
    for s in slots:
        if s.tipo == "rodada":
            ws.append([_hora(s.inicio), _hora(s.fim), s.arena.nome, s.equipe.nome, s.numero])

    if modalidade.tem_entrevista:
        ws = wb.create_sheet("Entrevistas")
        _cabecalho(ws, ["Início", "Fim", "Sala", "Equipe"], [8, 8, 18, 35])
        for s in slots:
            if s.tipo == "entrevista":
                ws.append([_hora(s.inicio), _hora(s.fim), s.sala.nome, s.equipe.nome])

    ws = wb.create_sheet("Por equipe")
    _cabecalho(ws, ["Equipe", "Atividade", "Início", "Fim", "Local"], [35, 18, 8, 8, 18])
    for s in sorted(slots, key=lambda s: (s.equipe.nome.lower(), s.inicio)):
        ws.append([s.equipe.nome, s.descricao, _hora(s.inicio), _hora(s.fim), str(s.local)])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
