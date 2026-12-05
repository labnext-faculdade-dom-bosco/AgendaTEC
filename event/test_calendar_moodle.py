from datetime import timedelta
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .forms import EventAdminForm
from .models import Discipline, Event
from .moodle import MoodleClient, MoodleError


class CalendarMoodleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        teachers = Group.objects.create(name='Professor')
        cls.teacher = users.create_user(username='professor')
        cls.teacher.groups.add(teachers)
        cls.other_teacher = users.create_user(username='outro-professor')
        cls.other_teacher.groups.add(teachers)
        cls.student = users.create_user(username='aluno')
        cls.student.groups.add(Group.objects.create(name='Aluno'))
        cls.outsider = users.create_user(username='sem-perfil')
        cls.discipline = Discipline.objects.create(name='Web', teacher=cls.teacher, moodle_course_id=51)
        cls.event = Event.objects.create(
            title='Trabalho', event_date=timezone.now() + timedelta(days=1),
            event_local='Sala 1', discipline=cls.discipline, moodle_activity_id=80,
        )
        cls.students_url = reverse('event-students', args=[cls.event.pk])
        cls.activities_url = reverse('moodle-activities', args=[cls.discipline.pk])

    def test_calendar_is_public_but_student_roster_remains_private(self):
        url = reverse('event-list')
        self.assertEqual(self.client.get('/calendar/').status_code, 200)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]['title'], 'Trabalho')
        self.assertIsNone(response.json()[0]['extendedProps']['students_url'])
        self.assertEqual(self.client.get(self.students_url).status_code, 302)
        self.client.force_login(self.outsider)
        self.assertIsNone(self.client.get(url).json()[0]['extendedProps']['students_url'])
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(url).json()[0]['extendedProps']['students_url'], self.students_url)
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(url).json(), [])

    def test_date_range_is_inclusive_at_start_and_exclusive_at_end(self):
        self.client.force_login(self.teacher)
        url = reverse('event-list')
        event_date = self.event.event_date
        inside = {'start': event_date.isoformat(), 'end': (event_date + timedelta(days=1)).isoformat()}
        outside = {'start': (event_date - timedelta(days=1)).isoformat(), 'end': event_date.isoformat()}
        self.assertEqual([event['title'] for event in self.client.get(url, inside).json()], ['Trabalho'])
        self.assertEqual(self.client.get(url, outside).json(), [])
        self.assertEqual(self.client.get(url, {'start': '2026-12-01'}).status_code, 400)

    @patch('event.views.MoodleClient')
    def test_roster_requires_teacher_of_discipline(self, moodle):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.students_url).status_code, 403)
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(self.students_url).status_code, 404)
        moodle.assert_not_called()

    @patch('event.views.MoodleClient')
    def test_roster_filters_roles_and_keeps_partial_results(self, moodle):
        moodle.return_value.enrolled_users.return_value = [
            {'id': 2, 'fullname': 'João', 'roles': [{'shortname': 'student'}]},
            {'id': 3, 'fullname': 'Ana', 'roles': [{'shortname': 'student'}]},
            {'id': 4, 'fullname': 'Professor', 'roles': [{'shortname': 'editingteacher'}]},
        ]

        def completion(course_id, user_id, cmid):
            self.assertEqual((course_id, cmid), (51, 80))
            if user_id == 2:
                raise MoodleError('timeout')
            self.assertEqual(user_id, 3)
            return 'complete'

        moodle.return_value.activity_completion.side_effect = completion
        self.client.force_login(self.teacher)
        response = self.client.get(self.students_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'students': [{'name': 'Ana', 'completion': 'complete'}, {'name': 'João', 'completion': 'unavailable'}],
            'total': 2, 'page': 1, 'pages': 1, 'source': 'moodle',
        })
        self.assertEqual(self.client.get(self.students_url, {'page': 'inválida'}).status_code, 400)

    @patch('event.views.MoodleClient')
    def test_moodle_unavailable_is_not_an_empty_roster(self, moodle):
        moodle.return_value.enrolled_users.side_effect = MoodleError('timeout')
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.students_url).status_code, 502)

    @patch('event.views.MoodleClient')
    def test_activities_require_permission_and_discipline(self, moodle):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.activities_url).status_code, 403)
        permission = Permission.objects.get(content_type__app_label='event', codename='add_event')
        self.other_teacher.user_permissions.add(permission)
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(self.activities_url).status_code, 404)
        self.teacher.user_permissions.add(permission)
        self.client.force_login(self.teacher)
        moodle.return_value.activities.return_value = [{'id': 80, 'name': 'Trabalho'}]
        self.assertEqual(self.client.get(self.activities_url).json(), {
            'activities': [{'id': 80, 'name': 'Trabalho'}], 'linked': True,
        })

    @patch('event.forms.MoodleClient')
    def test_form_rejects_activity_from_another_course(self, moodle):
        moodle.return_value.activities.return_value = [{'id': 80, 'name': 'Trabalho'}]
        form = EventAdminForm(data={
            'title': 'Prova', 'event_date': self.event.event_date.isoformat(),
            'event_local': 'Sala', 'discipline': self.discipline.pk, 'moodle_activity_id': 99,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('moodle_activity_id', form.errors)


@override_settings(MOODLE_API_BASE_URL='http://moodle-api:8000', MOODLE_TIMEOUT=12)
class MoodleClientTests(SimpleTestCase):
    @patch('event.moodle.requests.get')
    def test_completion_uses_the_linked_module_id(self, get):
        get.return_value = Mock(is_redirect=False)
        get.return_value.json.return_value = {
            'statuses': [
                {'cmid': 31, 'state': 0, 'tracking': 2},
                {'cmid': 80, 'state': 2, 'tracking': 2},
            ],
            'warnings': [],
        }
        self.assertEqual(MoodleClient().activity_completion(51, 3, 80), 'complete')
        self.assertEqual(MoodleClient().activity_completion(51, 3, 31), 'pending')
        self.assertEqual(MoodleClient().activity_completion(51, 3, 12), 'untracked')
        get.assert_called_with(
            'http://moodle-api:8000/moodle/courses/51/users/3/activities-completion',
            params={}, timeout=12, allow_redirects=False,
        )

    @patch('event.moodle.requests.get')
    def test_moodle_exception_from_http_200_is_a_failure(self, get):
        get.return_value = Mock(is_redirect=False)
        get.return_value.json.return_value = {'exception': 'moodle_exception', 'errorcode': 'invalidtoken'}
        with self.assertRaises(MoodleError):
            MoodleClient().activity_completion(51, 3, 80)
