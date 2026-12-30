from datetime import datetime, timezone
from enum import Enum
from typing import Annotated

from pydantic import AliasChoices, BaseModel, BeforeValidator, ConfigDict, Field, field_validator


def from_moodle_ts(ts: int | None) -> datetime | None:
    """Converte timestamp do Moodle (segundos) em datetime UTC. 0/None viram None."""
    if not ts:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def _parse_ts(value):
    """Aceita o timestamp cru do Moodle; datetimes já prontos passam direto."""
    return from_moodle_ts(value) if isinstance(value, (int, float)) or value is None else value


# Data vinda do Moodle como timestamp em segundos; 0 significa "sem data".
MoodleDatetime = Annotated[datetime | None, BeforeValidator(_parse_ts)]


class MoodleResult(BaseModel):
    """Base do retorno das consultas do MoodleService.

    Cada consulta tem o seu resultado (CoursesResult, CourseTrackingResult...,
    no fim deste arquivo), que acrescenta `data`: o modelo da consulta se `ok`,
    ou None, com o motivo em `error`/`errorcode`.
    """
    ok: bool
    error: str | None = None
    errorcode: str | None = None


class MoodleModel(BaseModel):
    """Base das respostas do Moodle: fica só com os campos declarados."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class SiteInfo(MoodleModel):
    sitename: str
    siteurl: str = ""
    release: str = Field(default="", description="Versão do Moodle, ex.: 5.2.2")
    user_id: int = Field(validation_alias="userid", description="Usuário dono do token")
    username: str
    fullname: str = ""


class Category(MoodleModel):
    """Categoria de cursos (no AgendaTEC, o "Curso" de uma disciplina)."""
    id: int
    name: str
    parent: int = 0


class Course(MoodleModel):
    """Curso do Moodle (no AgendaTEC, a disciplina)."""
    id: int
    shortname: str
    fullname: str
    idnumber: str = Field(default="", description="Número de identificação do curso")
    # core_course_get_courses chama de "categoryid"; core_enrol_get_users_courses, de "category".
    category_id: int | None = Field(default=None, validation_alias=AliasChoices("categoryid", "category"))
    format: str = Field(default="", description='"site" é a página inicial, não um curso de verdade')
    visible: bool = Field(default=True, description="False se o curso está oculto para os alunos")
    end_date: MoodleDatetime = Field(default=None, validation_alias="enddate", description="None = sem data de término")

    def is_active(self, now: datetime) -> bool:
        """Curso de verdade, visível e que ainda não terminou."""
        return self.format != "site" and self.visible and (self.end_date is None or self.end_date > now)


class CourseModule(MoodleModel):
    id: int = Field(description="ID do módulo no curso (course module id)")
    name: str
    modname: str = Field(description='Tipo do módulo: "assign", "quiz", "forum"...')


class CourseSection(MoodleModel):
    id: int
    name: str
    modules: list[CourseModule] = Field(default_factory=list)


class MoodleUser(MoodleModel):
    id: int
    username: str = ""
    fullname: str = ""
    email: str | None = None


class EnrolledUser(MoodleModel):
    id: int
    fullname: str
    email: str | None = None
    # O Moodle só manda os telefones preenchidos; "phone2" é o campo de celular.
    phone1: str = ""
    phone2: str = ""
    last_access: MoodleDatetime = Field(default=None, validation_alias="lastaccess")
    roles: list[str] = Field(default_factory=list, description='Papéis no curso, ex.: "student"')

    @property
    def phone(self) -> str:
        """Celular; na falta dele, o telefone fixo."""
        return self.phone2 or self.phone1

    @property
    def is_student(self) -> bool:
        return "student" in self.roles

    @field_validator("roles", mode="before")
    @classmethod
    def _role_shortnames(cls, roles):
        """O Moodle manda cada papel como objeto; aqui só interessa o shortname."""
        return [role.get("shortname", "") if isinstance(role, dict) else role for role in roles or []]


class Role(MoodleModel):
    """Papel de uma pessoa em um curso."""
    shortname: str = Field(description='Ex.: "student", "editingteacher", "teacher"')


class CourseProfile(MoodleModel):
    """Perfil de uma pessoa dentro de um curso."""
    roles: list[Role] = Field(default_factory=list)


class CompletionCriterion(MoodleModel):
    title: str = ""
    complete: bool = False
    time_completed: MoodleDatetime = Field(default=None, validation_alias="timecompleted")


class CourseCompletion(MoodleModel):
    completed: bool
    time_completed: MoodleDatetime = Field(default=None, validation_alias="timecompleted")
    criteria: list[CompletionCriterion] = Field(default_factory=list, validation_alias="completions")


class ActivityCompletion(MoodleModel):
    cmid: int
    modname: str = ""
    state: int = Field(description="0 = não concluída; 1 = concluída; 2 = aprovado; 3 = reprovado")
    time_completed: MoodleDatetime = Field(default=None, validation_alias="timecompleted")

    @property
    def completed(self) -> bool:
        return self.state in (1, 2)


class GradeItem(MoodleModel):
    id: int
    name: str | None = Field(default=None, validation_alias="itemname", description="None no total do curso")
    type: str = Field(default="", validation_alias="itemtype", description='"mod", "course"...')
    module: str | None = Field(default=None, validation_alias="itemmodule")
    cmid: int | None = None
    grade: float | None = Field(default=None, validation_alias="graderaw")
    grade_formatted: str = Field(default="", validation_alias="gradeformatted")
    grade_max: float | None = Field(default=None, validation_alias="grademax")


class QuizAttempt(MoodleModel):
    id: int
    quiz_id: int = Field(validation_alias="quiz")
    user_id: int = Field(validation_alias="userid")
    attempt: int = Field(default=1, description="Número da tentativa")
    state: str = Field(description='"inprogress", "overdue", "finished" ou "abandoned"')
    time_start: MoodleDatetime = Field(default=None, validation_alias="timestart")
    time_finish: MoodleDatetime = Field(default=None, validation_alias="timefinish")
    sum_grades: float | None = Field(default=None, validation_alias="sumgrades")

    @property
    def finished(self) -> bool:
        return self.state == "finished"

    @property
    def open(self) -> bool:
        """Iniciada e ainda não finalizada."""
        return self.state in ("inprogress", "overdue")


class Assignment(MoodleModel):
    """Tarefa do curso."""
    id: int
    cmid: int = Field(description="ID do módulo no curso (course module id)")
    name: str
    due_date: MoodleDatetime = Field(default=None, validation_alias="duedate")


class Submission(MoodleModel):
    """Entrega de um aluno em uma tarefa."""
    user_id: int = Field(validation_alias="userid")
    status: str = Field(description='"submitted" quando entregue; "new" ou "draft" antes disso')
    time_modified: MoodleDatetime = Field(default=None, validation_alias="timemodified")

    @property
    def submitted(self) -> bool:
        return self.status == "submitted"


class Quiz(MoodleModel):
    """Prova do curso."""
    id: int
    cmid: int = Field(validation_alias="coursemodule", description="ID do módulo no curso")
    name: str
    time_close: MoodleDatetime = Field(default=None, validation_alias="timeclose")


# ---------- Envelopes das respostas ----------
# Algumas wsfunctions embrulham a lista que interessa em um objeto. Estes modelos
# descrevem esse embrulho, para que a resposta inteira seja validada.

class AssignmentCourse(MoodleModel):
    assignments: list[Assignment] = Field(default_factory=list)


class AssignmentsResponse(MoodleModel):
    courses: list[AssignmentCourse] = Field(default_factory=list)


class AssignmentSubmissions(MoodleModel):
    assignment_id: int = Field(validation_alias="assignmentid")
    submissions: list[Submission] = Field(default_factory=list)


class SubmissionsResponse(MoodleModel):
    assignments: list[AssignmentSubmissions] = Field(default_factory=list)


class QuizzesResponse(MoodleModel):
    quizzes: list[Quiz] = Field(default_factory=list)


class QuizAttemptsResponse(MoodleModel):
    attempts: list[QuizAttempt] = Field(default_factory=list)


class CourseCompletionResponse(MoodleModel):
    status: CourseCompletion = Field(validation_alias="completionstatus")


class ActivitiesCompletionResponse(MoodleModel):
    statuses: list[ActivityCompletion] = Field(default_factory=list)


class UserGrades(MoodleModel):
    items: list[GradeItem] = Field(default_factory=list, validation_alias="gradeitems")


class GradesResponse(MoodleModel):
    users: list[UserGrades] = Field(default_factory=list, validation_alias="usergrades")


# ---------- Acompanhamento das atividades ----------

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
    email: str | None = Field(
        default=None, description="E-mail no Moodle; None se o Moodle não o expõe"
    )
    last_access: datetime | None = Field(
        default=None, description="Último acesso ao Moodle; None = nunca acessou"
    )
    phone: str = ""
    activities: list[Activity] = Field(default_factory=list)


class CourseActivity(BaseModel):
    """Tarefa ou prova do curso, sem os dados de um aluno específico."""
    cmid: int = Field(description="ID do módulo no curso (course module id)")
    type: ActivityType
    name: str
    due_date: datetime | None = Field(
        default=None, description="Prazo de entrega/encerramento, se houver"
    )


class CourseTracking(BaseModel):
    course_id: int
    activities: list[CourseActivity] = Field(
        default_factory=list, description="Tarefas e provas do curso, mesmo sem alunos matriculados"
    )
    students: list[StudentTracking] = Field(default_factory=list)


# ---------- Resultados das consultas do MoodleService ----------

class SiteInfoResult(MoodleResult):
    data: SiteInfo | None = None


class CoursesResult(MoodleResult):
    data: list[Course] | None = None


class CategoriesResult(MoodleResult):
    data: list[Category] | None = None


class CourseContentResult(MoodleResult):
    data: list[CourseSection] | None = None


class CourseCompletionResult(MoodleResult):
    data: CourseCompletion | None = None


class UsersResult(MoodleResult):
    data: list[MoodleUser] | None = None


class CourseRolesResult(MoodleResult):
    data: list[str] | None = None


class EnrolledUsersResult(MoodleResult):
    data: list[EnrolledUser] | None = None


class ActivitiesCompletionResult(MoodleResult):
    data: list[ActivityCompletion] | None = None


class GradesResult(MoodleResult):
    data: list[GradeItem] | None = None


class QuizAttemptsResult(MoodleResult):
    data: list[QuizAttempt] | None = None


class CourseTrackingResult(MoodleResult):
    data: CourseTracking | None = None
