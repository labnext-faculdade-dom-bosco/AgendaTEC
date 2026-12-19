"""Cliente da API de integração com o Moodle."""
from urllib.parse import urlsplit

import requests
from django.conf import settings


class MoodleError(Exception):
    """Erro seguro para exibição ao usuário."""


class MoodleClient:
    def enrolled_users(self, course_id):
        base = settings.MOODLE_API_BASE_URL.rstrip('/')
        parsed = urlsplit(base)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.query or parsed.fragment:
            raise MoodleError('Configure uma URL válida para a API do Moodle.')
        try:
            response = requests.get(
                f'{base}/moodle/courses/{course_id}/users',
                timeout=settings.MOODLE_TIMEOUT, allow_redirects=False,
            )
            response.raise_for_status()
            if response.is_redirect:
                raise MoodleError('A API do Moodle redirecionou a consulta. Confira a URL configurada.')
            users = response.json()
        except (requests.RequestException, ValueError):
            raise MoodleError('Não foi possível consultar a API do Moodle. Tente novamente mais tarde.') from None
        if not isinstance(users, list):
            raise MoodleError('A API do Moodle não retornou uma lista de participantes.')
        seen = set()
        for user in users:
            if (not isinstance(user, dict) or type(user.get('id')) is not int
                    or user['id'] <= 0 or user['id'] in seen):
                raise MoodleError('A API do Moodle retornou uma lista de participantes inválida.')
            seen.add(user['id'])
        return users
