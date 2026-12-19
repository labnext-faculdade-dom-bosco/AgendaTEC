from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.exceptions import PermissionDenied
from django.db import models
from django.urls import path
from django.shortcuts import get_object_or_404, render, redirect
from django.http import HttpResponseRedirect
from event.models import Event, Discipline, Registration, CalendarModelView
from event.forms import ExcelImportForm
from event.models import InactivityBatch, InactivityDashboard
from event.inactivity import can_send_inactivity, create_preview
from event.moodle import MoodleError
from django.db import transaction
from django.contrib import messages
from django.utils import timezone
from datetime import datetime
import openpyxl


class InactivityForm(forms.Form):
    discipline = forms.ModelChoiceField(queryset=Discipline.objects.order_by('name'), label='Disciplina')


@admin.register(InactivityDashboard)
class InactivityDashboardAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return can_send_inactivity(request.user)

    def has_view_permission(self, request, obj=None):
        return can_send_inactivity(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        return [
            path('', self.admin_site.admin_view(self.dashboard), name='event_inactivitydashboard_changelist'),
            path('<int:batch_id>/', self.admin_site.admin_view(self.batch_detail), name='event_inactivity_batch'),
        ]

    def dashboard(self, request):
        if not can_send_inactivity(request.user):
            raise PermissionDenied
        form = InactivityForm(request.POST or None)
        if request.method == 'POST' and form.is_valid():
            try:
                batch, _ = create_preview(form.cleaned_data['discipline'], request.user)
                return redirect('admin:event_inactivity_batch', batch.pk)
            except MoodleError as error:
                form.add_error(None, str(error))
        return render(request, 'event/inactivity_dashboard.html', {
            **self.admin_site.each_context(request), 'title': 'Alertas de inatividade',
            'form': form, 'batches': InactivityBatch.objects.filter(requested_by=request.user).select_related('discipline').order_by('-checked_at')[:20],
        })

    def batch_detail(self, request, batch_id):
        if not can_send_inactivity(request.user):
            raise PermissionDenied
        batch = get_object_or_404(InactivityBatch.objects.select_related('discipline'), pk=batch_id, requested_by=request.user)
        if request.method == 'POST':
            from message.tasks import send_inactivity_batch
            with transaction.atomic():
                batch = InactivityBatch.objects.select_for_update().get(pk=batch.pk)
                if batch.status == 'preview' and batch.recipients.exists():
                    batch.status = 'queued'
                    batch.save(update_fields=['status'])
                    transaction.on_commit(lambda: self.enqueue(request, batch.pk, send_inactivity_batch))
            return redirect('admin:event_inactivity_batch', batch.pk)
        from django.conf import settings
        return render(request, 'event/inactivity_batch.html', {
            **self.admin_site.each_context(request), 'title': 'Revisar alertas de inatividade',
            'batch': batch, 'recipients': batch.recipients.order_by('name'),
            'simulation': settings.EMAIL_BACKEND != 'django.core.mail.backends.smtp.EmailBackend',
        })

    @staticmethod
    def enqueue(request, batch_id, task):
        from django.conf import settings
        try:
            if settings.INACTIVITY_TASK_EAGER:
                task.apply(args=[batch_id], throw=True)
            else:
                task.delay(batch_id)
        except Exception:
            InactivityBatch.objects.filter(pk=batch_id, status='queued').update(status='failed', error='Não foi possível iniciar o envio. Confira o serviço de tarefas.')
            messages.error(request, 'Não foi possível iniciar o envio. Consulte o resultado abaixo.')


@admin.register(Discipline)
class DisciplineAdmin(admin.ModelAdmin):
    list_display = ('name', 'description',)
    search_fields = ('name',)
    list_filter = ()


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'description',)
    search_fields = ('title',)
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
class RegistrationAdmin(admin.ModelAdmin):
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
    template_name = "event/calendar.html"

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path("calendar/", self.admin_site.admin_view(self.get_calendar_view), name='calendar'),
        ]
        return custom_urls + urls

    def get_calendar_view(self, request, *args, **kwargs):
        context = {
            **self.admin_site.each_context(request),
            "title": "Calendário",
        }
        return render(request, self.template_name, context=context)

    def changelist_view(self, request, extra_context=None):
        return HttpResponseRedirect('calendar/')
