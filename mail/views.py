"""Tela "Alunos": consulta com filtros e envio do e-mail aos selecionados."""
import logging

import openpyxl
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from core.templatetags.agendatec import can_see_students
from event import moodle_data
from event.schemas import StudentRow
from mail.inactivity import INACTIVE_AFTER_DAYS
from mail.tasks import send_inactivity_email

_logger = logging.getLogger(__name__)

ACCESS_FILTERS = {
    "5": (f"Há {INACTIVE_AFTER_DAYS} dias sem acessar", lambda s: s.days == INACTIVE_AFTER_DAYS),
    # Quem nunca acessou conta como a maior inatividade (StudentRow.days).
    "6+": (f"Há mais de {INACTIVE_AFTER_DAYS} dias sem acessar", lambda s: s.days > INACTIVE_AFTER_DAYS),
    "nunca": ("Nunca acessou", lambda s: s.last_access is None),
}


class Student(StudentRow):
    id: int
    course_ids: set[int]


def _students(courses, rosters) -> list[Student]:
    """Uma linha por aluno, mesmo matriculado em várias disciplinas."""
    today = timezone.localdate()
    by_id = {}
    for course, roster in zip(courses, rosters):
        for user in roster:
            if not user.is_student:
                continue
            student = by_id.get(user.id)
            if student is None:
                student = by_id[user.id] = Student(
                    id=user.id, name=user.fullname, email=user.email or "",
                    last_access=user.last_access, today=today, done=False, course_ids=set(), phone=user.phone,
                )
            student.course_ids.add(course.id)
    return sorted(by_id.values(), key=lambda s: s.name.lower())


def _send(request, recipients):
    sent = failed = 0
    for student in recipients:
        last_access = student.last_access_text if student.last_access else ""
        try:
            result = send_inactivity_email.delay(student.email, student.name, last_access, student.ago)
            # Sem worker (modo eager) o envio já terminou e a falha aparece aqui.
            if result.ready() and result.failed():
                raise result.result
            sent += 1
        except Exception:
            _logger.exception("Falha ao enviar o aviso de inatividade")
            failed += 1

    if not recipients:
        messages.warning(request, "Nenhum e-mail enviado: nenhum aluno selecionado.")
    if sent:
        total = f"{sent} e-mail" if sent == 1 else f"{sent} e-mails"
        if settings.EMAIL_BACKEND.endswith("console.EmailBackend"):
            messages.warning(request, f"Simulação: {total} apenas no log do servidor. Configure o SMTP para enviar.")
        else:
            messages.success(request, f"Envio de {total} iniciado.")
    if failed:
        total = "1 e-mail falhou" if failed == 1 else f"{failed} e-mails falharam"
        messages.error(request, f"{total}. Consulte o log do servidor.")


def _xlsx(students) -> HttpResponse:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Alunos"
    sheet.append(["Aluno", "E-mail", "Telefone", "Último acesso", "Dias sem acessar"])
    for s in students:
        sheet.append([s.name, s.email, s.phone, s.last_access_text, s.days if s.last_access else None])
        # Texto vindo do Moodle nunca vira fórmula na planilha.
        for cell in sheet[sheet.max_row][:3]:
            if cell.data_type == "f":
                cell.data_type = "s"
    for column, width in zip("ABCDE", (40, 40, 20, 20, 18)):
        sheet.column_dimensions[column].width = width

    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="alunos-{timezone.localdate():%Y-%m-%d}.xlsx"'
    workbook.save(response)
    return response


@require_http_methods(["GET", "POST"])
def students_view(request):
    # A lista traz dados de outras pessoas.
    if not can_see_students(request.user):
        raise PermissionDenied
    discipline = request.GET.get("disciplina", "")
    access = request.GET.get("acesso", "")

    courses, rosters, error = moodle_data.get_course_rosters(request.user)
    students = _students(courses, rosters)
    if discipline.isdigit():
        students = [s for s in students if int(discipline) in s.course_ids]
    if access in ACCESS_FILTERS:
        students = [s for s in students if ACCESS_FILTERS[access][1](s)]

    if request.method == "POST":
        # Só ids de quem está na lista filtrada; o e-mail vem do Moodle, não do navegador.
        selected = set(request.POST.get("ids", "").split(","))
        if not error:
            _send(request, [s for s in students if str(s.id) in selected and s.email])
        return redirect(request.get_full_path())

    if request.GET.get("exportar") == "xlsx" and not error:
        return _xlsx(students)

    return render(request, "mail/students.html", {
        **admin.site.each_context(request),
        "title": "Alunos",
        "students": students,
        "courses": sorted(courses, key=lambda c: c.name.lower()),
        "discipline": discipline,
        "access": access,
        "access_filters": [(value, label) for value, (label, _) in ACCESS_FILTERS.items()],
        "inactive_after_days": INACTIVE_AFTER_DAYS,
        "moodle_error": error,
    })
