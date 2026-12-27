"""Disciplinas e matrículas atualizadas pelo Moodle no login com a Microsoft.

O Moodle é simulado só na chamada HTTP; o resto (MoodleService, modelos e banco)
é o código real.
"""
from datetime import timedelta
from unittest.mock import patch

import requests
from django.contrib.auth.models import Group
from django.test import TestCase
from django.utils import timezone

from auth_user_custom.models import User
from auth_user_custom.signals import on_user_login
from event.models import Discipline, Event, Registration


class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FakeMoodle:
    """Responde às wsfunctions que o login usa."""

    def __init__(self):
        self.users = {}  # (campo, valor) -> id
        self.courses = []
        self.roles = {}  # id do curso -> papel da pessoa
        self.failing = None  # wsfunction que deve falhar
        self.calls = []

    def add_course(self, course_id, name, role="student", **extra):
        self.courses.append({"id": course_id, "shortname": f"c{course_id}", "fullname": name, **extra})
        self.roles[course_id] = role

    def post(self, url, data, **kwargs):
        function = data["wsfunction"]
        self.calls.append(function)
        if function == self.failing:
            raise requests.ConnectionError()
        if function == "core_user_get_users_by_field":
            user_id = self.users.get((data["field"], data["values[0]"]))
            return FakeResponse([{"id": user_id}] if user_id else [])
        if function == "core_enrol_get_users_courses":
            return FakeResponse(self.courses)
        if function == "core_user_get_course_user_profiles":
            role = self.roles[data["userlist[0][courseid]"]]
            return FakeResponse([{"id": data["userlist[0][userid]"], "roles": [{"shortname": role}]}])
        raise AssertionError(f"wsfunction inesperada: {function}")


class MoodleLoginTestCase(TestCase):
    group = "Aluno"
    username = "26230001"

    def setUp(self):
        self.moodle = FakeMoodle()
        self.moodle.users[("username", self.username)] = 7
        patcher = patch("moodle.services.requests.post", self.moodle.post)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = User.objects.create(username=self.username, email=f"{self.username}@example.com")
        self.user.groups.add(Group.objects.create(name=self.group))

    def login(self):
        on_user_login(sender=User, request=None, user=self.user, sociallogin=object())


class StudentLoginTests(MoodleLoginTestCase):
    def enrolled_codes(self):
        return set(Registration.objects.filter(student=self.user).values_list("discipline__code", flat=True))

    def enrol(self, **discipline):
        discipline = Discipline.objects.create(**discipline)
        Registration.objects.create(student=self.user, discipline=discipline)
        return discipline

    def test_enrols_only_in_active_courses_where_the_user_is_a_student(self):
        past = int((timezone.now() - timedelta(days=1)).timestamp())
        self.moodle.add_course(2, "Banco de Dados")
        self.moodle.add_course(3, "Oculta", visible=0)
        self.moodle.add_course(4, "Encerrada", enddate=past)
        self.moodle.add_course(5, "Monitoria", role="editingteacher")

        self.login()

        self.assertEqual(self.enrolled_codes(), {"moodle:2"})
        self.assertEqual(Discipline.objects.get(code="moodle:2").name, "Banco de Dados")

    def test_removes_enrolments_that_moodle_no_longer_has(self):
        self.enrol(name="Antiga", code="moodle:9")

        self.login()

        self.assertEqual(self.enrolled_codes(), set())

    def test_adopts_existing_discipline_with_the_same_name_and_keeps_its_events(self):
        old = self.enrol(name="Banco de Dados", code="ADS-123")
        event = Event.objects.create(
            title="Prova", event_date=timezone.now() + timedelta(days=3), event_local="Sala 1", discipline=old
        )
        self.moodle.add_course(2, "Banco de Dados")

        self.login()

        event.refresh_from_db()
        self.assertEqual(event.discipline.code, "moodle:2")
        self.assertEqual(Discipline.objects.count(), 1)

    def test_follows_a_course_rename(self):
        self.enrol(name="Nome antigo", code="moodle:2")
        self.moodle.add_course(2, "Nome novo")

        self.login()

        self.assertEqual(Discipline.objects.get().name, "Nome novo")

    def test_truncates_course_names_longer_than_the_column(self):
        self.moodle.add_course(2, "x" * 150)

        self.login()
        self.login()

        self.assertEqual(Discipline.objects.get().name, "x" * 100)

    def test_finds_the_user_by_email_when_the_username_is_unknown(self):
        self.moodle.users = {("email", "26230001@example.com"): 7}
        self.moodle.add_course(2, "Banco de Dados")

        self.login()

        self.assertEqual(self.enrolled_codes(), {"moodle:2"})

    def test_keeps_everything_when_the_user_is_not_in_moodle(self):
        self.enrol(name="Antiga", code="moodle:9")
        self.moodle.users = {}

        self.login()

        self.assertEqual(self.enrolled_codes(), {"moodle:9"})

    def test_keeps_everything_when_any_moodle_query_fails(self):
        self.enrol(name="Antiga", code="moodle:9")
        self.moodle.add_course(2, "Banco de Dados")

        for function in (
            "core_user_get_users_by_field",
            "core_enrol_get_users_courses",
            "core_user_get_course_user_profiles",
        ):
            with self.subTest(function):
                self.moodle.failing = function
                self.login()
                self.assertEqual(self.enrolled_codes(), {"moodle:9"})

    def test_password_login_does_not_query_moodle(self):
        on_user_login(sender=User, request=None, user=self.user)

        self.assertEqual(self.moodle.calls, [])


class TeacherLoginTests(MoodleLoginTestCase):
    group = "Professor"
    username = "professor.teste"

    def test_takes_the_courses_where_the_user_teaches_and_releases_the_others(self):
        Discipline.objects.create(name="Antiga", code="moodle:9", teacher=self.user)
        self.moodle.add_course(2, "Banco de Dados", role="editingteacher")
        self.moodle.add_course(3, "Redes", role="teacher")
        self.moodle.add_course(4, "Curso que faz como aluno", role="student")

        self.login()

        taught = Discipline.objects.filter(teacher=self.user).values_list("code", flat=True)
        self.assertEqual(set(taught), {"moodle:2", "moodle:3"})
        self.assertIsNone(Discipline.objects.get(code="moodle:9").teacher)
