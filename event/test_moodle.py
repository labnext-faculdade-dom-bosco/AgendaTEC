from unittest.mock import patch

import requests
from django.test import SimpleTestCase, override_settings

from .moodle import MoodleClient, MoodleError


@override_settings(MOODLE_API_BASE_URL='http://moodle-api:8000', MOODLE_TIMEOUT=2)
class MoodleClientTests(SimpleTestCase):
    @patch('event.moodle.requests.get')
    def test_requests_course_participants(self, get):
        get.return_value.is_redirect = False
        get.return_value.json.return_value = [{'id': 1, 'lastaccess': 0}, {'id': 2}]
        result = MoodleClient().enrolled_users(7)
        self.assertEqual(len(result), 2)
        self.assertNotIn('lastaccess', result[1])
        get.assert_called_once_with('http://moodle-api:8000/moodle/courses/7/users', timeout=2, allow_redirects=False)

    @patch('event.moodle.requests.get')
    def test_moodle_error_object_is_not_a_participant_list(self, get):
        get.return_value.is_redirect = False
        get.return_value.json.return_value = {'exception': 'error', 'message': 'secret'}
        with self.assertRaises(MoodleError) as error:
            MoodleClient().enrolled_users(7)
        self.assertNotIn('secret', str(error.exception))

    @patch('event.moodle.requests.get', side_effect=requests.Timeout('secret'))
    def test_timeout_is_safe(self, get):
        with self.assertRaises(MoodleError) as error:
            MoodleClient().enrolled_users(7)
        self.assertNotIn('secret', str(error.exception))

    @patch('event.moodle.requests.get')
    def test_duplicate_ids_are_rejected(self, get):
        get.return_value.is_redirect = False
        get.return_value.json.return_value = [{'id': 1}, {'id': 1}]
        with self.assertRaises(MoodleError):
            MoodleClient().enrolled_users(7)

    @override_settings(MOODLE_API_BASE_URL='')
    @patch('event.moodle.requests.get')
    def test_missing_configuration_does_not_call_network(self, get):
        with self.assertRaises(MoodleError):
            MoodleClient().enrolled_users(7)
        get.assert_not_called()

    @patch('event.moodle.requests.get')
    def test_redirect_is_not_followed(self, get):
        get.return_value.is_redirect = True
        with self.assertRaises(MoodleError):
            MoodleClient().enrolled_users(7)
        get.return_value.json.assert_not_called()
