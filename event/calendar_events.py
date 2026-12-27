"""Eventos cadastrados no AgendaTEC, no formato que a tela de Calendário usa.

Eles aparecem junto das tarefas e provas do Moodle (event/moodle_data.py), mas
existem só no AgendaTEC.

Quem vê o quê:
- superusuário: todos os eventos;
- aluno: os das disciplinas em que está matriculado;
- demais (professor): os das disciplinas que ministra.
"""
from django.utils import timezone

from core.templatetags.agendatec import is_student
from event.models import Event
from event.schemas import CalendarEvent


def get_calendar_events(user) -> list[CalendarEvent]:
    events = Event.objects.select_related("discipline").order_by("event_date", "title")
    if user.is_superuser:
        pass
    elif is_student(user):
        events = events.filter(discipline__registration__student=user)
    else:
        events = events.filter(discipline__teacher=user)

    return [
        CalendarEvent(
            id=f"evento-{event.pk}",
            name=event.title,
            discipline=event.discipline.name,
            date=timezone.localtime(event.event_date),
            location=event.event_local or "",
            description=event.description or "",
        )
        for event in events
    ]
