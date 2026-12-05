from urllib.parse import urlsplit

import requests
from django.conf import settings


class MoodleError(Exception):
    """Falha ao consultar dados do Moodle."""


class MoodleClient:
    def _get(self, path, expected_type, **params):
        base = settings.MOODLE_API_BASE_URL.rstrip('/')
        try:
            parsed = urlsplit(base)
            if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.query or parsed.fragment:
                raise MoodleError('Configure o endereço da API do Moodle.')
            response = requests.get(
                f'{base}/moodle/{path}', params=params,
                timeout=settings.MOODLE_TIMEOUT, allow_redirects=False,
            )
            response.raise_for_status()
            if response.is_redirect:
                raise MoodleError('A API do Moodle redirecionou a consulta.')
            payload = response.json()
        except (requests.RequestException, ValueError):
            raise MoodleError('Não foi possível consultar o Moodle.') from None
        if not isinstance(payload, expected_type) or (
            isinstance(payload, dict) and ('exception' in payload or 'errorcode' in payload)
        ):
            raise MoodleError('O Moodle retornou uma resposta inválida.')
        return payload

    def enrolled_users(self, course_id):
        users = self._get(f'courses/{course_id}/users', list)
        if any(not isinstance(user, dict) or type(user.get('id')) is not int or user['id'] <= 0 for user in users):
            raise MoodleError('O Moodle retornou participantes inválidos.')
        return users

    def activities(self, course_id):
        sections = self._get('course-content', list, course_id=course_id)
        activities = []
        for section in sections:
            if not isinstance(section, dict) or not isinstance(section.get('modules'), list):
                raise MoodleError('O Moodle retornou atividades inválidas.')
            for module in section['modules']:
                if not isinstance(module, dict) or type(module.get('id')) is not int or not isinstance(module.get('name'), str):
                    raise MoodleError('O Moodle retornou atividades inválidas.')
                activities.append({'id': module['id'], 'name': module['name']})
        return activities

    def activity_completion(self, course_id, user_id, cmid):
        payload = self._get(f'courses/{course_id}/users/{user_id}/activities-completion', dict)
        if payload.get('warnings'):
            return 'unavailable'
        statuses = payload.get('statuses')
        if not isinstance(statuses, list):
            raise MoodleError('O Moodle retornou um status de conclusão inválido.')
        for status in statuses:
            if not isinstance(status, dict) or status.get('cmid') != cmid:
                continue
            tracking = status.get('tracking')
            if type(tracking) is int and tracking == 0:
                return 'untracked'
            state = status.get('state')
            if type(tracking) is int and tracking in (1, 2) and type(state) is int and state in (0, 1, 2, 3, 4):
                return 'pending' if state == 0 else 'complete'
            return 'unavailable'
        return 'untracked'
