import logging

from allauth.account.signals import user_signed_up, user_logged_in
from django.contrib.auth.models import Group
from django.dispatch import receiver
from django.utils import timezone

from event.models import Discipline, Registration
from moodle.schemas import Course
from moodle.services import MoodleService

_logger = logging.getLogger(__name__)

STUDENT_ROLES = {"student"}
TEACHER_ROLES = {"editingteacher", "teacher"}
# Marca em Discipline.code das disciplinas vindas do Moodle.
MOODLE_CODE_PREFIX = "moodle:"

def _get_user_group(email: str) -> str:
    prefix = email.split('@')[0]
    return "Aluno" if prefix.isdigit() else "Professor"

def _get_or_create_discipline(course: Course) -> Discipline:
    """ Busca a disciplina pelo código (id do curso no Moodle).
    Se não achar, adota uma disciplina com o mesmo nome e sem código do Moodle
    (evita duplicar as antigas e mantém os eventos delas).
    Também mantém o nome atualizado se ele mudar na origem. """
    code = f"{MOODLE_CODE_PREFIX}{course.id}"
    name = course.fullname[:Discipline._meta.get_field("name").max_length]
    discipline = Discipline.objects.filter(code=code).first()
    if discipline is None:
        discipline = (
            Discipline.objects.filter(name=name)
            .exclude(code__startswith=MOODLE_CODE_PREFIX)
            .order_by("pk")
            .first()
        )
        if discipline is None:
            return Discipline.objects.create(code=code, name=name)
    if discipline.code != code or discipline.name != name:
        discipline.code = code
        discipline.name = name
        discipline.save(update_fields=["code", "name"])
    return discipline

def _set_disciplines_registration(user, courses: list[Course]):
    """ Atualiza o vínculo do aluno com as disciplinas cursadas """
    current = [_get_or_create_discipline(course) for course in courses]
    for discipline in current:
        Registration.objects.get_or_create(student=user, discipline=discipline)
    Registration.objects.filter(student=user).exclude(discipline__in=current).delete()

def _set_teacher_disciplines(user, courses: list[Course]):
    """ Atualiza o vínculo do professor com as disciplinas que ministra """
    current = [_get_or_create_discipline(course) for course in courses]
    for discipline in current:
        if discipline.teacher_id != user.id:
            discipline.teacher = user
            discipline.save(update_fields=["teacher"])
    Discipline.objects.filter(teacher=user).exclude(
        pk__in=[discipline.pk for discipline in current]
    ).update(teacher=None)

def _active_courses_with_role(user, roles: set[str]) -> list[Course] | None:
    """ Cursos ativos do Moodle em que a pessoa tem um dos papéis.

    None se não deu para saber (Moodle falhou ou a pessoa não existe lá): quem
    chama não deve alterar nada, porque uma lista vazia apaga os vínculos. """
    service = MoodleService()

    found = service.find_user(user.get_username(), user.email)
    if not found.ok:
        return None
    if not found.data:
        _logger.warning(f"User {user.pk} not found in Moodle; disciplines left unchanged")
        return None
    moodle_id = found.data[0].id

    courses = service.get_user_courses(moodle_id)
    if not courses.ok:
        return None

    now = timezone.now()
    selected = []
    for course in courses.data:
        if not course.is_active(now):
            continue
        course_roles = service.get_course_roles(course.id, moodle_id)
        if not course_roles.ok:
            return None
        if roles.intersection(course_roles.data):
            selected.append(course)
    return selected

@receiver(user_signed_up)
def set_user_staff_on_signup(sender, request, user, **kwargs):
    user.is_staff = True
    user.save()

    group_name = _get_user_group(user.email)
    group, state = Group.objects.get_or_create(name=group_name)
    user.groups.add(group)


@receiver(user_logged_in)
def on_user_login(sender, request, user, sociallogin=None, **kwargs):
    if sociallogin is None:  # login por usuário/senha
        return None

    is_teacher = user.groups.filter(name="Professor").exists()
    courses = _active_courses_with_role(user, TEACHER_ROLES if is_teacher else STUDENT_ROLES)
    if courses is None:
        return None

    if is_teacher:
        _set_teacher_disciplines(user, courses)
    else:
        _set_disciplines_registration(user, courses)
