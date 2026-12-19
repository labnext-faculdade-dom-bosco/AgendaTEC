from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .inactivity import create_preview, deliver_batch
from .models import Discipline, InactivityBatch
from .moodle import MoodleError


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend', INACTIVITY_TASK_EAGER=False)
class InactivityTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.coordinator = User.objects.create_user(username='coordinator', is_staff=True)
        self.coordinator.groups.add(Group.objects.get(name='Coordenador'))
        self.teacher = User.objects.create_user(username='teacher', is_staff=True)
        self.teacher.groups.add(Group.objects.get_or_create(name='Professor')[0])
        self.discipline = Discipline.objects.create(name='Web', moodle_course_id=7)
        self.now = timezone.now().replace(microsecond=0)
        self.person = {'id': 12, 'fullname': 'Ana', 'email': 'ana@example.invalid',
                       'lastaccess': int((self.now - timedelta(days=6)).timestamp()),
                       'roles': [{'shortname': 'student'}]}
        self.url = reverse('admin:event_inactivitydashboard_changelist')

    def preview(self, people=None):
        with patch('event.inactivity.MoodleClient.enrolled_users', return_value=people if people is not None else [self.person]):
            with patch('event.inactivity.timezone.now', return_value=self.now):
                return create_preview(self.discipline, self.coordinator)[0]

    def test_strict_five_days_and_platform_access_not_course_access(self):
        people = [
            self.person,
            {**self.person, 'id': 13, 'lastaccess': int((self.now - timedelta(days=5)).timestamp())},
            {**self.person, 'id': 14, 'lastaccess': int((self.now - timedelta(days=5, seconds=1)).timestamp())},
            {**self.person, 'id': 15, 'lastaccess': int(self.now.timestamp()), 'lastcourseaccess': 1},
        ]
        batch = self.preview(people)
        self.assertEqual(set(batch.recipients.values_list('moodle_user_id', flat=True)), {12, 14})

    def test_never_missing_email_and_missing_access_are_not_alerted(self):
        missing = {**self.person, 'id': 13}
        del missing['lastaccess']
        batch = self.preview([
            {**self.person, 'lastaccess': 0}, missing,
            {**self.person, 'id': 14, 'email': ''},
            {**self.person, 'id': 15, 'roles': [{'shortname': 'editingteacher'}]},
        ])
        self.assertEqual(batch.recipients.count(), 0)
        self.assertEqual(len(batch.excluded), 3)

    def test_missing_course_mapping_and_api_errors_do_not_create_batch(self):
        self.discipline.moodle_course_id = None
        with self.assertRaises(MoodleError):
            create_preview(self.discipline, self.coordinator)
        self.discipline.moodle_course_id = 7
        with patch('event.inactivity.MoodleClient.enrolled_users', side_effect=MoodleError('Indisponível')):
            with self.assertRaises(MoodleError):
                create_preview(self.discipline, self.coordinator)
        self.assertFalse(InactivityBatch.objects.exists())

    def test_preview_never_sends_email(self):
        self.preview()
        self.assertEqual(len(mail.outbox), 0)

    def test_delivery_repeated_task_does_not_duplicate(self):
        batch = self.preview()
        batch.status = 'queued'
        batch.save()
        with patch('event.inactivity.MoodleClient.enrolled_users', return_value=[self.person]):
            deliver_batch(batch.pk)
            deliver_batch(batch.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['ana@example.invalid'])
        self.assertIn('Web', mail.outbox[0].body)
        self.assertEqual(batch.recipients.get().status, 'simulated')

    def test_student_who_returned_or_left_course_is_not_sent_alert(self):
        for people in [[], [{**self.person, 'lastaccess': int(self.now.timestamp())}]]:
            batch = self.preview()
            batch.status = 'queued'
            batch.save()
            with patch('event.inactivity.MoodleClient.enrolled_users', return_value=people):
                deliver_batch(batch.pk)
            self.assertEqual(batch.recipients.get().status, 'skipped')
        self.assertEqual(len(mail.outbox), 0)

    def test_mail_failure_is_recorded_without_automatic_retry(self):
        batch = self.preview()
        batch.status = 'queued'
        batch.save()
        with patch('event.inactivity.MoodleClient.enrolled_users', return_value=[self.person]):
            with patch('event.inactivity.send_mail', side_effect=OSError('smtp password')):
                deliver_batch(batch.pk)
        self.assertEqual(batch.recipients.get().status, 'failed')

    def test_permission_checked_again_before_delivery(self):
        batch = self.preview()
        batch.status = 'queued'
        batch.save()
        self.coordinator.groups.clear()
        deliver_batch(batch.pk)
        batch.refresh_from_db()
        self.assertEqual(batch.status, 'failed')
        self.assertEqual(len(mail.outbox), 0)

    def test_only_coordinator_and_admin_can_access_new_screen(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.coordinator)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_coordinator_menu_visible_without_other_admin_permissions(self):
        self.client.force_login(self.coordinator)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, self.url)

    def test_batch_is_private_to_requesting_coordinator(self):
        batch = self.preview()
        other = get_user_model().objects.create_user(username='other', is_staff=True)
        other.user_permissions.add(Permission.objects.get(codename='send_inactivity_alerts'))
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('admin:event_inactivity_batch', args=[batch.pk])).status_code, 404)

    def test_get_does_not_send_post_queues_once(self):
        batch = self.preview()
        url = reverse('admin:event_inactivity_batch', args=[batch.pk])
        self.client.force_login(self.coordinator)
        self.assertEqual(self.client.get(url).status_code, 200)
        batch.refresh_from_db()
        self.assertEqual(batch.status, 'preview')
        with patch('message.tasks.send_inactivity_batch.delay') as task:
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(url)
                self.client.post(url)
            task.assert_called_once_with(batch.pk)

    def test_api_error_shown_in_form(self):
        self.client.force_login(self.coordinator)
        with patch('event.inactivity.MoodleClient.enrolled_users', side_effect=MoodleError('Moodle indisponível')):
            response = self.client.post(self.url, {'discipline': self.discipline.pk})
        self.assertContains(response, 'Moodle indisponível')

    def test_csrf_required_for_send(self):
        from django.test import Client
        batch = self.preview()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.coordinator)
        self.assertEqual(client.post(reverse('admin:event_inactivity_batch', args=[batch.pk])).status_code, 403)

    @override_settings(INACTIVITY_TASK_EAGER=True)
    def test_local_flow_from_query_to_simulated_delivery(self):
        self.client.force_login(self.coordinator)
        with patch('event.inactivity.MoodleClient.enrolled_users', return_value=[self.person]):
            response = self.client.post(self.url, {'discipline': self.discipline.pk})
            self.assertEqual(response.status_code, 302)
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(response.url)
        batch = InactivityBatch.objects.get()
        self.assertEqual(batch.status, 'complete')
        self.assertEqual(batch.recipients.get().status, 'simulated')
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend')
    def test_smtp_acceptance_records_sent(self):
        batch = self.preview()
        batch.status = 'queued'
        batch.save()
        with patch('event.inactivity.MoodleClient.enrolled_users', return_value=[self.person]):
            with patch('event.inactivity.send_mail', return_value=1):
                deliver_batch(batch.pk)
        self.assertEqual(batch.recipients.get().status, 'sent')
        batch.refresh_from_db()
        self.assertFalse(batch.simulated)

    def test_recheck_failure_aborts_entire_send(self):
        batch = self.preview()
        batch.status = 'queued'
        batch.save()
        with patch('event.inactivity.MoodleClient.enrolled_users', side_effect=MoodleError('Moodle indisponível')):
            deliver_batch(batch.pk)
        batch.refresh_from_db()
        self.assertEqual(batch.status, 'failed')
        self.assertEqual(len(mail.outbox), 0)

    def test_queue_failure_is_visible(self):
        batch = self.preview()
        self.client.force_login(self.coordinator)
        with patch('message.tasks.send_inactivity_batch.delay', side_effect=OSError('broker credentials')):
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(reverse('admin:event_inactivity_batch', args=[batch.pk]))
        batch.refresh_from_db()
        self.assertEqual(batch.status, 'failed')
        self.assertNotIn('credentials', batch.error)
