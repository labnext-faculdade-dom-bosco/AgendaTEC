"""Modelos (pydantic) dos dados que as telas de acompanhamento recebem.

São montados por event/moodle_data.py a partir do Moodle. Os campos calculados
(@computed_field) também entram em model_dump(), que é o que vai para o
JavaScript das telas.
"""
from datetime import date, datetime
from enum import Enum

from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field, computed_field

_MONTHS = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


class ActivityKind(str, Enum):
    TAREFA = "tarefa"
    PROVA = "prova"


class ActivityState(str, Enum):
    """Andamento da atividade na turma."""
    COMPLETED = "completed"      # todos os alunos entregaram
    IN_PROGRESS = "in_progress"  # ainda há pendentes e o prazo não venceu
    OVERDUE = "overdue"          # prazo vencido com alunos pendentes


class KindInfo(BaseModel):
    label: str
    color: str


class MoodleCourse(BaseModel):
    """Curso do Moodle: no AgendaTEC, a disciplina. A categoria dele é o curso."""
    id: int
    name: str
    course: str = Field(default="", description="Nome da categoria no Moodle")


class Activity(BaseModel):
    """Tarefa ou prova do Moodle, com o andamento da turma."""
    # Os enums ficam guardados pelo valor ("tarefa"), que é o que os templates exibem.
    model_config = ConfigDict(use_enum_values=True)

    id: int = Field(description="ID do módulo no Moodle (course module id)")
    course_id: int = Field(description="ID do curso no Moodle")
    name: str
    type: ActivityKind
    type_label: str
    type_color: str
    discipline: str
    course: str
    due: datetime | None = Field(default=None, description="Prazo, no fuso do AgendaTEC")
    today: date = Field(description="Data usada para contar os dias de atraso")
    closed: bool = Field(description="O prazo já venceu")
    done: int = Field(description="Alunos que entregaram")
    total: int = Field(description="Alunos matriculados")
    status_label: str
    status_color: str

    @computed_field
    @property
    def start(self) -> str | None:
        """Prazo no formato que o calendário da tela espera."""
        return self.due.strftime("%Y-%m-%dT%H:%M:%S") if self.due else None

    @computed_field
    @property
    def due_short(self) -> str:
        return self.due.strftime("%d/%m %H:%M") if self.due else "Sem prazo"

    @computed_field
    @property
    def due_long(self) -> str:
        return self.due.strftime("%d/%m/%Y, %H:%M") if self.due else "Sem prazo"

    @computed_field
    @property
    def period(self) -> str:
        return self.due.strftime("%Y-%m") if self.due else ""

    @computed_field
    @property
    def period_label(self) -> str:
        return f"{_MONTHS[self.due.month - 1]} de {self.due.year}" if self.due else ""

    @computed_field
    @property
    def pending(self) -> int:
        return self.total - self.done

    @computed_field
    @property
    def percent(self) -> int:
        return round(self.done * 100 / self.total) if self.total else 0

    @computed_field
    @property
    def state(self) -> str:
        """Valor de ActivityState."""
        if self.total and not self.pending:
            return ActivityState.COMPLETED.value
        if self.closed and self.pending:
            return ActivityState.OVERDUE.value
        return ActivityState.IN_PROGRESS.value

    @computed_field
    @property
    def overdue_days(self) -> int:
        return (self.today - self.due.date()).days if self.closed and self.due else 0

    @computed_field
    @property
    def overdue_text(self) -> str:
        if self.overdue_days == 0:
            return "venceu hoje"
        return "venceu há " + _plural(self.overdue_days, "dia", "dias")

    @computed_field
    @property
    def pending_text(self) -> str:
        return _plural(self.pending, "aluno pendente", "alunos pendentes")


class ActivityList(BaseModel):
    """Atividades que o usuário enxerga; `error` explica uma lista vazia por falha."""
    activities: list[Activity] = Field(default_factory=list)
    error: str | None = None


class StudentRow(BaseModel):
    """Aluno na lista de uma atividade."""
    id: int = 0
    name: str
    email: str = ""
    phone: str = ""
    last_access: datetime | None = Field(default=None, description="None se nunca acessou")
    today: date
    done: bool

    @computed_field
    @property
    def days(self) -> int:
        """Dias sem acessar; quem nunca acessou conta como a maior inatividade."""
        if self.last_access is None:
            return 9999
        return (self.today - timezone.localtime(self.last_access).date()).days

    @computed_field
    @property
    def last_access_text(self) -> str:
        if self.last_access is None:
            return "Nunca acessou"
        return timezone.localtime(self.last_access).strftime("%d/%m/%Y %H:%M")

    @computed_field
    @property
    def ago(self) -> str:
        if self.last_access is None:
            return ""
        return "hoje" if self.days == 0 else "há " + _plural(self.days, "dia", "dias")


class DisciplineOption(BaseModel):
    name: str
    course: str


class PeriodOption(BaseModel):
    value: str
    label: str


class DashboardSummary(BaseModel):
    collected: int = 0
    completed: int = 0
    in_progress: int = 0
    overdue: int = 0


class Dashboard(BaseModel):
    error: str | None = None
    activities: list[Activity] = Field(default_factory=list)
    overdue: list[Activity] = Field(default_factory=list)
    summary: DashboardSummary = Field(default_factory=DashboardSummary)
    courses: list[str] = Field(default_factory=list)
    disciplines: list[DisciplineOption] = Field(default_factory=list)
    periods: list[PeriodOption] = Field(default_factory=list)


class CalendarEvent(BaseModel):
    """Evento cadastrado no AgendaTEC, como aparece na tela de Calendário."""
    id: str = Field(description='"evento-<id>", para não colidir com os IDs das atividades do Moodle')
    name: str
    discipline: str
    date: datetime = Field(description="Data e hora, no fuso do AgendaTEC")
    location: str = ""
    description: str = ""
    is_event: bool = True
    type_label: str = "Evento"
    type_color: str = "purple"

    @computed_field
    @property
    def start(self) -> str:
        """Data no formato que o calendário da tela espera."""
        return self.date.strftime("%Y-%m-%dT%H:%M:%S")

    @computed_field
    @property
    def due_long(self) -> str:
        return self.date.strftime("%d/%m/%Y, %H:%M")
