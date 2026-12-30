from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.urls import path
from django.shortcuts import render, redirect
from django.http import Http404, HttpResponseRedirect
from django.utils.text import slugify
from event.models import Event, Discipline, Registration, CalendarModelView
from event.forms import ExcelImportForm
from event import moodle_data
from event.calendar_events import get_calendar_events
from event.exports import students_xlsx
from core.admin import RowDeleteMixin
from core.templatetags.agendatec import is_student
from django.utils import timezone
from datetime import datetime
import openpyxl


@admin.register(Discipline)
class DisciplineAdmin(RowDeleteMixin, admin.ModelAdmin):
    list_display = ('name', 'description',)
    search_fields = ('name',)
    list_filter = ()


@admin.register(Event)
class EventAdmin(RowDeleteMixin, admin.ModelAdmin):
    list_display = ('title', 'description',)
    search_fields = ('title',)
    search_placeholder = "Título ou descrição"
    list_filter = ()

    change_list_template = "event/event_changelist.html"

    # Substitui o widget padrão (data e hora separadas, com o ícone de atalhos
    # do Django Admin) por um único input nativo do navegador, que já informa
    # o formato esperado e não tem o popup de atalhos de horário.
    formfield_overrides = {
        models.DateTimeField: {
            "form_class": forms.DateTimeField,
            "widget": forms.DateTimeInput(
                attrs={"type": "datetime-local", "class": "vDateField", "style": "width: 100%"},
                format="%Y-%m-%dT%H:%M",
            ),
        },
    }

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "discipline":
            if request.user.is_superuser:
                # Administradores veem todas as disciplinas.
                kwargs["queryset"] = Discipline.objects.all()
            else:
                # Professores veem somente suas disciplinas.
                kwargs["queryset"] = Discipline.objects.filter(
                    teacher=request.user
                )

        return super().formfield_for_foreignkey(
            db_field, request, **kwargs
        )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('excel-import/', self.admin_site.admin_view(self.view_excel_import), name='excel_import'),
        ]
        return custom_urls + urls

    def view_excel_import(self, request):
        form = ExcelImportForm()

        if request.method == 'POST':
            form = ExcelImportForm(request.POST, request.FILES)
            if form.is_valid():
                wb = openpyxl.load_workbook(request.FILES['file'])
                ws = wb.active

                errors = []
                for i, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                    title = row[0]
                    description = row[1]
                    event_date_str = row[2]
                    event_local = row[3]
                    discipline_name = row[4]

                    try:
                        # A célula pode já vir como datetime (quando a coluna está formatada
                        # como data/hora no Excel) ou como texto "AAAA-MM-DD HH:MM".
                        if isinstance(event_date_str, datetime):
                            event_date = event_date_str
                        else:
                            event_date = datetime.strptime(str(event_date_str).strip(), "%Y-%m-%d %H:%M")
                        if timezone.is_naive(event_date):
                            event_date = timezone.make_aware(event_date)

                        if event_date.date() < timezone.localdate():
                            errors.append(f"Linha {i}: data no passado ({event_date.strftime('%d/%m/%Y')})")
                            continue

                        discipline_queryset = Discipline.objects.all()
                        if not request.user.is_superuser:
                            # Professor só pode importar eventos pras disciplinas que ministra.
                            discipline_queryset = discipline_queryset.filter(teacher=request.user)

                        # Busca por nome "contém" (equivalente a LIKE %valor%), pro
                        # professor não precisar digitar o nome exato da disciplina.
                        matches = discipline_queryset.filter(name__icontains=str(discipline_name).strip())
                        match_count = matches.count()
                        if match_count == 0:
                            errors.append(f"Linha {i}: disciplina '{discipline_name}' não encontrada")
                            continue
                        if match_count > 1:
                            errors.append(
                                f"Linha {i}: '{discipline_name}' corresponde a {match_count} disciplinas, "
                                f"seja mais específico"
                            )
                            continue
                        discipline = matches.first()

                        Event.objects.create(
                            title=title,
                            description=description,
                            event_date=event_date,
                            event_local=event_local,
                            discipline=discipline,
                        )
                    except (ValueError, TypeError):
                        errors.append(
                            f"Linha {i}: data/horário inválido ('{event_date_str}'), "
                            f"use o formato AAAA-MM-DD HH:MM"
                        )
                    except ValidationError as e:
                        errors.append(f"Linha {i}: {'; '.join(e.messages)}")

                # Adiciona as mensagens de erro ao template
                if errors:
                    form.add_error(None, f"Algumas linhas foram ignoradas: {'; '.join(errors)}")
                else:
                    return redirect('admin:event_event_changelist')

        context = {
            **self.admin_site.each_context(request),  # mantém sidebar, usuário etc.
            "form": form,
            "title": "Importar Excel",
            "opts": self.model._meta,  # mantém o breadcrumb correto
        }
        return render(request, 'event/excel_import.html', context)


@admin.register(Registration)
class RegistrationAdmin(RowDeleteMixin, admin.ModelAdmin):
    list_display = ('discipline', 'get_teacher_name')
    list_display_links = None
    search_fields = ('student__username',)
    list_filter = ()

    @admin.display(description="Professor")
    def get_teacher_name(self, record):
        return record.discipline.teacher

    def has_module_permission(self, request):
        """ Mostra o menu somente para usuários do grupo Aluno """
        return request.user.groups.filter(name="Aluno").exists()

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(student=request.user)


@admin.register(CalendarModelView)
class CalendarViewAdmin(admin.ModelAdmin):
    """Calendário de atividades e lista de alunos por atividade.

    As tarefas e provas vêm do Moodle (event/moodle_data.py); os eventos
    cadastrados no AgendaTEC vêm de event/calendar_events.py.
    """
    template_name = "event/calendar.html"
    students_template_name = "event/activity_students.html"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path("calendar/", self.admin_site.admin_view(self.get_calendar_view), name='calendar'),
            path(
                "calendar/atividade/<int:activity_id>/alunos/",
                self.admin_site.admin_view(self.get_students_view),
                name='activity_students',
            ),
            path(
                "calendar/atividade/<int:activity_id>/alunos/exportar/",
                self.admin_site.admin_view(self.export_students_view),
                name='export_activity_students',
            ),
        ]
        return custom_urls + urls

    def get_calendar_view(self, request, *args, **kwargs):
        data = moodle_data.load(request.user)
        events = get_calendar_events(request.user)
        items = [a.model_dump(mode="json") for a in data.activities]
        items += [e.model_dump(mode="json") for e in events]
        context = {
            **self.admin_site.each_context(request),
            "title": "Calendário",
            "activities": items,
            "moodle_error": data.error,
            "disciplines": sorted({a.discipline for a in data.activities} | {e.discipline for e in events}),
            "activity_types": moodle_data.ACTIVITY_TYPES,
            "reference_date": timezone.localdate().strftime("%Y-%m-%d"),
        }
        return render(request, self.template_name, context=context)

    def _activity_for_students(self, request, activity_id):
        # A lista traz dados de outros alunos: o perfil Aluno não tem acesso.
        if is_student(request.user):
            raise PermissionDenied
        activity = moodle_data.get_activity(request.user, activity_id)
        if activity is None:
            raise Http404("Atividade não encontrada.")
        return activity

    def get_students_view(self, request, activity_id, *args, **kwargs):
        activity = self._activity_for_students(request, activity_id)
        context = {
            **self.admin_site.each_context(request),
            "title": "Alunos",
            "activity": activity,
            "students": [s.model_dump(mode="json") for s in moodle_data.get_students(activity)],
        }
        return render(request, self.students_template_name, context=context)

    def export_students_view(self, request, activity_id):
        activity = self._activity_for_students(request, activity_id)
        # Os filtros rodam no navegador, que manda os ids dos alunos filtrados.
        ids = set(request.GET.get("ids", "").split(","))
        students = [s for s in moodle_data.get_students(activity) if str(s.id) in ids]
        return students_xlsx(students, f"alunos-{slugify(activity.name)}", status=True)

    def changelist_view(self, request, extra_context=None):
        return HttpResponseRedirect('calendar/')
