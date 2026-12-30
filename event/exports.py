"""Planilha de alunos, usada pela tela "Alunos" e pela de alunos da atividade."""
import openpyxl
from django.http import HttpResponse
from django.utils import timezone


def students_xlsx(students, filename: str = "alunos", status: bool = False) -> HttpResponse:
    """`status` acrescenta a coluna "Situação" (se o aluno concluiu a atividade)."""
    header = ["Aluno", "E-mail", "Telefone", "Último acesso", "Dias sem acessar"]
    widths = [40, 40, 20, 20, 18]
    if status:
        header.append("Situação")
        widths.append(16)

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Alunos"
    sheet.append(header)
    for s in students:
        row = [s.name, s.email, s.phone, s.last_access_text, s.days if s.last_access else None]
        if status:
            row.append("Concluiu" if s.done else "Não concluiu")
        sheet.append(row)
        # Texto vindo do Moodle nunca vira fórmula na planilha.
        for cell in sheet[sheet.max_row][:3]:
            if cell.data_type == "f":
                cell.data_type = "s"
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[openpyxl.utils.get_column_letter(index)].width = width

    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="{filename}-{timezone.localdate():%Y-%m-%d}.xlsx"'
    workbook.save(response)
    return response
