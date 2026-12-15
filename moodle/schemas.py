from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, Field


def from_moodle_ts(ts: int | None) -> datetime | None:
    """Converte timestamp do Moodle (segundos) em datetime UTC. 0/None viram None."""
    if not ts:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc)


class ActivityType(str, Enum):
    ASSIGN = "assign"
    QUIZ = "quiz"


class ActivityStatus(str, Enum):
    SUBMITTED = "submitted"      # entregou a tarefa / finalizou a prova
    LATE = "late"                # entregou depois do prazo
    IN_PROGRESS = "in_progress"  # prova iniciada e ainda não finalizada
    PENDING = "pending"          # sem entrega, mas ainda dentro do prazo (ou sem prazo)
    MISSING = "missing"          # sem entrega e prazo vencido


class Activity(BaseModel):
    cmid: int = Field(description="ID do módulo no curso (course module id)")
    type: ActivityType
    name: str
    due_date: datetime | None = Field(
        default=None, description="Prazo de entrega/encerramento, se houver"
    )
    status: ActivityStatus
    submitted_at: datetime | None = Field(
        default=None, description="Quando o aluno entregou/finalizou, se já fez"
    )


class StudentTracking(BaseModel):
    user_id: int
    fullname: str
    last_access: datetime | None = Field(
        default=None, description="Último acesso ao Moodle; None = nunca acessou"
    )
    activities: list[Activity] = Field(default_factory=list)


class CourseTracking(BaseModel):
    course_id: int
    students: list[StudentTracking] = Field(default_factory=list)
