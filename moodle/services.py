import logging
from datetime import datetime, timezone

import requests
from decouple import config

from moodle.tracking import build_course_tracking
from moodle.exceptions import MoodleError

_logger = logging.getLogger(__name__)


class MoodleService:
    def __init__(self, base_url: str = None):
        self.base_url = (base_url or config("MOODLE_BASE_URL")).rstrip("/")
        self.token = config("MOODLE_API_KEY")
        self.ws_endpoint = "/webservice/rest/server.php"

    def call(self, wsfunction: str, **params):
        """Chama uma wsfunction e devolve o JSON. Levanta MoodleError em caso de falha."""
        # POST mantém o token fora da URL (e, portanto, dos logs de acesso).
        payload = {
            "wstoken": self.token,
            "wsfunction": wsfunction,
            "moodlewsrestformat": "json",
            **params,
        }
        # O texto das exceções do requests pode trazer dados da requisição,
        # então a mensagem é montada sem reaproveitá-lo.
        try:
            response = requests.post(
                f"{self.base_url}{self.ws_endpoint}", data=payload, timeout=10, allow_redirects=False
            )
            response.raise_for_status()
            if response.status_code >= 300:
                raise MoodleError("O Moodle redirecionou a consulta. Confira o MOODLE_BASE_URL.")
            data = response.json()
        except requests.HTTPError:
            raise MoodleError(f"Moodle respondeu HTTP {response.status_code}") from None
        except requests.RequestException as error:
            raise MoodleError(f"Falha ao comunicar com o Moodle ({type(error).__name__})") from None
        except ValueError:
            raise MoodleError("Resposta do Moodle não é um JSON válido") from None

        # O Moodle responde HTTP 200 mesmo em erro, com "exception", "errorcode" e "message".
        if isinstance(data, dict) and "exception" in data:
            raise MoodleError(data.get("message", "Erro do Moodle"), data.get("errorcode"))
        return data

    def _result(self, query, *args, **kwargs) -> dict:
        """Executa query(*args, **kwargs) e embrulha o retorno ou o erro."""
        data = None
        error = None
        errorcode = None
        try:
            data = query(*args, **kwargs)
        except MoodleError as exc:
            error = str(exc)
            errorcode = exc.errorcode
            _logger.error(f"Moodle request error: {error} (errorcode={errorcode})")
        return {"ok": error is None, "data": data, "error": error, "errorcode": errorcode}

    def get_site_info(self) -> dict:
        return self._result(self.call, "core_webservice_get_site_info")

    def get_courses(self) -> dict:
        return self._result(self.call, "core_course_get_courses")

    def get_course_content(self, course_id: int) -> dict:
        return self._result(self.call, "core_course_get_contents", courseid=course_id)

    def get_course_completion(self, course_id: int, user_id: int) -> dict:
        return self._result(
            self.call, "core_completion_get_course_completion_status", courseid=course_id, userid=user_id
        )

    def search_users(self, field: str, value: str) -> dict:
        """Busca usuários por um campo, ex.: "username" ou "email"."""
        return self._result(self.call, "core_user_get_users_by_field", field=field, **{"values[0]": value})

    def get_enrolled_users(self, course_id: int) -> dict:
        """Todos os matriculados no curso (alunos e professores)."""
        return self._result(self.call, "core_enrol_get_enrolled_users", courseid=course_id)

    def get_activities_completion(self, course_id: int, user_id: int) -> dict:
        return self._result(
            self.call, "core_completion_get_activities_completion_status", courseid=course_id, userid=user_id
        )

    def get_user_grades(self, course_id: int, user_id: int) -> dict:
        return self._result(self.call, "gradereport_user_get_grade_items", courseid=course_id, userid=user_id)

    def get_quiz_attempts(self, quiz_id: int, user_id: int, status: str = "finished") -> dict:
        """status: "finished", "unfinished" ou "all"."""
        return self._result(
            self.call, "mod_quiz_get_user_attempts", quizid=quiz_id, userid=user_id, status=status
        )

    def get_course_tracking(self, course_id: int, now: datetime | None = None) -> dict:
        """Status de cada tarefa e prova por aluno; "data" é um CourseTracking (moodle/schemas.py)."""
        now = now or datetime.now(timezone.utc)
        return self._result(build_course_tracking, self.call, course_id, now)
