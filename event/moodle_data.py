"""Dados reais do Moodle para as telas de Dashboard, Calendário e Alunos.

Tudo vem de moodle.services.MoodleService. Este módulo só decide quais cursos
do Moodle o usuário enxerga e converte o acompanhamento (moodle/schemas.py)
nos modelos que as telas usam (event/schemas.py).

Quem vê o quê:
- superusuário: todos os cursos ativos do Moodle (visíveis e não encerrados);
- professor e aluno: os cursos em que estão matriculados no Moodle. O usuário
  do Moodle é localizado pelo nome de usuário e, se não achar, pelo e-mail.

No AgendaTEC, o curso do Moodle é a "Disciplina" e a categoria dele é o "Curso".
As consultas ficam em cache por CACHE_SECONDS para a tela não repetir dezenas
de chamadas ao Moodle a cada clique.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from django.core.cache import cache
from django.utils import timezone

from core.templatetags.agendatec import is_student
from event.schemas import (
    Activity,
    ActivityKind,
    ActivityList,
    ActivityState,
    Dashboard,
    DashboardSummary,
    DisciplineOption,
    KindInfo,
    MoodleCourse,
    PeriodOption,
    StudentRow,
)
from moodle.schemas import ActivityStatus, ActivityType, CourseActivity, CourseTracking, EnrolledUser, MoodleResult
from moodle.services import MoodleService

_logger = logging.getLogger(__name__)

CACHE_SECONDS = 120
LOOKUP_CACHE_SECONDS = 600

ACTIVITY_TYPES: dict[str, KindInfo] = {
    ActivityKind.TAREFA.value: KindInfo(label="Tarefa", color="blue"),
    ActivityKind.PROVA.value: KindInfo(label="Prova", color="orange"),
}
_KINDS = {ActivityType.ASSIGN: ActivityKind.TAREFA, ActivityType.QUIZ: ActivityKind.PROVA}

# Situações em que o aluno já fez a atividade.
_DONE = {ActivityStatus.SUBMITTED, ActivityStatus.LATE}

# Situação da atividade para o próprio aluno (rótulo, cor da etiqueta).
_STUDENT_STATUS = {
    ActivityStatus.SUBMITTED: ("Entregue", "ok"),
    ActivityStatus.LATE: ("Entregue com atraso", "amber"),
    ActivityStatus.IN_PROGRESS: ("Em andamento", "blue"),
    ActivityStatus.PENDING: ("Pendente", "teal"),
    ActivityStatus.MISSING: ("Não entregue", "red"),
}

ERROR_UNAVAILABLE = "Não foi possível consultar o Moodle agora. Tente novamente em instantes."
ERROR_USER_NOT_FOUND = "Seu usuário não foi encontrado no Moodle, por isso não há atividades para mostrar."


class MoodleUnavailable(Exception):
    """A consulta ao Moodle falhou."""


def _cached(key, loader, seconds=CACHE_SECONDS):
    value = cache.get(key)
    if value is None:
        value = loader()
        cache.set(key, value, seconds)
    return value


def _data(result: MoodleResult):
    """Conteúdo de uma resposta do MoodleService; levanta MoodleUnavailable se falhou."""
    if not result.ok:
        raise MoodleUnavailable(result.error)
    return result.data


def _moodle_user_id(service: MoodleService, user) -> int:
    """ID do usuário no Moodle; 0 se ele não existir lá."""
    def load():
        found = _data(service.find_user(user.get_username(), user.email))
        return found[0].id if found else 0

    return _cached(f"moodle:user:{user.pk}", load, LOOKUP_CACHE_SECONDS)


def _courses(service: MoodleService, user) -> list[MoodleCourse] | None:
    """Cursos do Moodle que o usuário enxerga; None se ele não existe no Moodle."""
    def load():
        categories = {c.id: c.name for c in _data(service.get_categories())}
        if user.is_superuser:
            rows = _data(service.get_courses())
        else:
            moodle_id = _moodle_user_id(service, user)
            if not moodle_id:
                return False
            rows = _data(service.get_user_courses(moodle_id))
        # Cursos ocultos ou já encerrados ficam de fora: cada curso custa várias
        # consultas ao Moodle, e o histórico de semestres antigos só cresce.
        now = timezone.now()
        rows = [c for c in rows if c.is_active(now)]
        return [
            MoodleCourse(id=c.id, name=c.fullname, course=categories.get(c.category_id, ""))
            for c in rows
        ]

    courses = _cached(f"moodle:courses:{user.pk}", load)
    return None if courses is False else courses


def _tracking(service: MoodleService, course_id: int, user_id: int | None = None) -> CourseTracking:
    """Acompanhamento do curso. Com `user_id`, só o desse aluno, que custa muito
    menos consultas; se o da turma inteira já estiver em cache, ele é reaproveitado."""
    whole_course = f"moodle:tracking:{course_id}"
    if user_id is None:
        return _cached(whole_course, lambda: _data(service.get_course_tracking(course_id)))
    cached = cache.get(whole_course)
    if cached is not None:
        return cached
    return _cached(
        f"{whole_course}:{user_id}",
        lambda: _data(service.get_course_tracking(course_id, user_id=user_id)),
    )


def _activity(
    course: MoodleCourse,
    item: CourseActivity,
    statuses: list[ActivityStatus],
    now: datetime,
    own_status: ActivityStatus | None = None,
) -> Activity:
    """Monta uma atividade. `statuses` são as situações dos alunos da turma."""
    kind = _KINDS[item.type]
    info = ACTIVITY_TYPES[kind.value]
    closed = bool(item.due_date and now > item.due_date)

    if own_status is not None:
        status_label, status_color = _STUDENT_STATUS[own_status]
    elif closed:
        status_label, status_color = "Prazo encerrado", "red"
    elif item.due_date:
        status_label, status_color = "No prazo", "ok"
    else:
        status_label, status_color = "Sem prazo", "teal"

    return Activity(
        id=item.cmid,
        course_id=course.id,
        name=item.name,
        type=kind,
        type_label=info.label,
        type_color=info.color,
        discipline=course.name,
        course=course.course,
        due=timezone.localtime(item.due_date) if item.due_date else None,
        today=timezone.localtime(now).date(),
        closed=closed,
        done=sum(1 for status in statuses if status in _DONE),
        total=len(statuses),
        status_label=status_label,
        status_color=status_color,
    )


def _course_activities(
    course: MoodleCourse, tracking: CourseTracking, now: datetime, own_moodle_id: int | None = None
) -> list[Activity]:
    by_student = {
        student.user_id: {activity.cmid: activity.status for activity in student.activities}
        for student in tracking.students
    }
    activities = []
    for item in tracking.activities:
        if own_moodle_id is None:
            statuses = [status[item.cmid] for status in by_student.values() if item.cmid in status]
            activities.append(_activity(course, item, statuses, now))
        else:
            # Aluno: só a própria situação, sem os números da turma.
            own = by_student.get(own_moodle_id, {}).get(item.cmid, ActivityStatus.PENDING)
            activities.append(_activity(course, item, [], now, own_status=own))
    return activities


def load(user) -> ActivityList:
    """Atividades do Moodle que o usuário enxerga.

    Em caso de falha a lista vem vazia e `error` diz o motivo, para a tela avisar.
    """
    service = MoodleService()
    now = timezone.now()
    try:
        courses = _courses(service, user)
        if courses is None:
            return ActivityList(error=ERROR_USER_NOT_FOUND)
        own_moodle_id = _moodle_user_id(service, user) if is_student(user) else None
        with ThreadPoolExecutor(max_workers=4) as workers:
            trackings = list(workers.map(lambda course: _tracking(service, course.id, own_moodle_id), courses))
    except MoodleUnavailable as error:
        _logger.error("Falha ao montar os dados do Moodle: %s", error)
        return ActivityList(error=ERROR_UNAVAILABLE)

    activities: list[Activity] = []
    for course, tracking in zip(courses, trackings):
        activities.extend(_course_activities(course, tracking, now, own_moodle_id))
    # Com prazo primeiro, do mais antigo ao mais novo; sem prazo no fim.
    activities.sort(key=lambda a: (a.due is None, a.start or "", a.name))
    return ActivityList(activities=activities)


def get_activity(user, activity_id: int) -> Activity | None:
    """Atividade pelo ID do módulo no Moodle, se o usuário tiver acesso a ela."""
    return next((a for a in load(user).activities if a.id == activity_id), None)


def get_students(activity: Activity) -> list[StudentRow]:
    """Alunos de uma atividade, com e-mail, último acesso e se concluíram."""
    try:
        tracking = _tracking(MoodleService(), activity.course_id)
    except MoodleUnavailable as error:
        _logger.error("Falha ao listar alunos no Moodle: %s", error)
        return []

    today = timezone.localdate()
    students = []
    for student in tracking.students:
        status = next((a.status for a in student.activities if a.cmid == activity.id), None)
        students.append(StudentRow(
            id=student.user_id,
            name=student.fullname,
            email=student.email or "",
            phone=student.phone,
            last_access=student.last_access,
            today=today,
            done=status in _DONE,
        ))
    students.sort(key=lambda s: s.name.lower())
    return students


def get_course_rosters(user) -> tuple[list[MoodleCourse], list[list[EnrolledUser]], str | None]:
    """Cursos que o usuário enxerga e os matriculados de cada um (mesma ordem).
    Devolve (cursos, listas, mensagem de erro ou None)."""
    service = MoodleService()

    def enrolled(course):
        return _cached(f"moodle:enrolled:{course.id}", lambda: _data(service.get_enrolled_users(course.id)))

    try:
        courses = _courses(service, user)
        if courses is None:
            return [], [], ERROR_USER_NOT_FOUND
        with ThreadPoolExecutor(max_workers=4) as workers:
            rosters = list(workers.map(enrolled, courses))
    except MoodleUnavailable as error:
        _logger.error("Falha ao listar alunos no Moodle: %s", error)
        return [], [], ERROR_UNAVAILABLE
    return courses, rosters, None


def get_dashboard(user) -> Dashboard:
    """Dados do Dashboard: atividades, resumo e opções dos filtros."""
    data = load(user)
    activities = data.activities

    disciplines = {a.discipline: a.course for a in activities}
    periods = {a.period: a.period_label for a in activities if a.period}
    states = [a.state for a in activities]

    return Dashboard(
        error=data.error,
        activities=activities,
        overdue=[a for a in activities if a.state == ActivityState.OVERDUE.value],
        summary=DashboardSummary(
            collected=len(activities),
            completed=states.count(ActivityState.COMPLETED.value),
            in_progress=states.count(ActivityState.IN_PROGRESS.value),
            overdue=states.count(ActivityState.OVERDUE.value),
        ),
        courses=sorted({a.course for a in activities if a.course}),
        disciplines=[DisciplineOption(name=name, course=course) for name, course in sorted(disciplines.items())],
        periods=[PeriodOption(value=value, label=label) for value, label in sorted(periods.items(), reverse=True)],
    )
