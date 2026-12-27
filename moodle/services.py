import logging
from datetime import datetime, timezone
from typing import Any, Callable

import requests
from decouple import config
from pydantic import TypeAdapter, ValidationError

from moodle.exceptions import MoodleError
from moodle.schemas import (
    ActivitiesCompletionResponse,
    ActivitiesCompletionResult,
    ActivityCompletion,
    CategoriesResult,
    Category,
    Course,
    CourseCompletion,
    CourseCompletionResponse,
    CourseCompletionResult,
    CourseContentResult,
    CourseProfile,
    CourseRolesResult,
    CourseSection,
    CourseTrackingResult,
    CoursesResult,
    EnrolledUser,
    EnrolledUsersResult,
    GradeItem,
    GradesResponse,
    GradesResult,
    MoodleResult,
    MoodleUser,
    QuizAttempt,
    QuizAttemptsResponse,
    QuizAttemptsResult,
    SiteInfo,
    SiteInfoResult,
    UsersResult,
)
from moodle.tracking import build_course_tracking

_logger = logging.getLogger(__name__)


class MoodleService:
    """Consultas ao Moodle.

    Todo método público devolve o resultado tipado da sua consulta
    (CoursesResult, CourseTrackingResult..., em moodle/schemas.py) e nunca levanta exceção por falha do Moodle. `call` é a
    chamada de baixo nível do pacote: também devolve modelos, mas levanta exceção.
    """

    def __init__(self, base_url: str = None):
        self.base_url = (base_url or config("MOODLE_BASE_URL")).rstrip("/")
        self.token = config("MOODLE_API_KEY")
        self.ws_endpoint = "/webservice/rest/server.php"

    def call(self, wsfunction: str, model: Any = None, **params) -> Any:
        """Executa uma wsfunction e devolve a resposta validada como `model`.

        `model` pode ser um modelo ou um tipo composto, ex.: list[Course]. Use None
        para funções que não devolvem nada. Levanta MoodleError se o Moodle falhar e
        pydantic.ValidationError se a resposta não tiver o formato de `model`.
        """
        data = self._request(wsfunction, **params)
        if model is None:
            return None
        return TypeAdapter(model).validate_python(data)

    def _request(self, wsfunction: str, **params) -> dict | list | None:
        """Faz o POST e devolve o JSON cru. Só `call` usa: nada sai daqui sem validação."""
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

    def _result(self, result: type[MoodleResult], query: Callable[[], Any]) -> Any:
        """Executa a consulta e devolve um `result` com o modelo que ela trouxe, ou com o erro."""
        try:
            return result(ok=True, data=query())
        except MoodleError as exc:
            _logger.error(f"Moodle request error: {exc} (errorcode={exc.errorcode})")
            return result(ok=False, error=str(exc), errorcode=exc.errorcode)
        except ValidationError as exc:
            # O Moodle respondeu, mas não no formato que os modelos esperam.
            _logger.error(f"Moodle response in unexpected format: {exc.error_count()} error(s) in {exc.title}")
            return result(ok=False, error="Resposta do Moodle em formato inesperado", errorcode="invalidresponse")

    def get_site_info(self) -> SiteInfoResult:
        return self._result(SiteInfoResult, lambda: self.call("core_webservice_get_site_info", SiteInfo))

    def get_courses(self) -> CoursesResult:
        """Todos os cursos, inclusive a página inicial (format "site")."""
        return self._result(CoursesResult, lambda: self.call("core_course_get_courses", list[Course]))

    def get_categories(self) -> CategoriesResult:
        return self._result(CategoriesResult, lambda: self.call("core_course_get_categories", list[Category]))

    def get_user_courses(self, user_id: int) -> CoursesResult:
        """Cursos em que o usuário está matriculado (como aluno ou professor)."""
        return self._result(CoursesResult, lambda: self.call("core_enrol_get_users_courses", list[Course], userid=user_id))

    def get_course_content(self, course_id: int) -> CourseContentResult:
        return self._result(CourseContentResult, lambda: self.call("core_course_get_contents", list[CourseSection], courseid=course_id))

    def get_course_completion(self, course_id: int, user_id: int) -> CourseCompletionResult:
        return self._result(
            CourseCompletionResult,
            lambda: self.call(
                "core_completion_get_course_completion_status",
                CourseCompletionResponse,
                courseid=course_id,
                userid=user_id,
            ).status
        )

    def search_users(self, field: str, value: str) -> UsersResult:
        """Busca usuários por um campo, ex.: "username" ou "email"."""
        return self._result(
            UsersResult,
            lambda: self.call("core_user_get_users_by_field", list[MoodleUser], field=field, **{"values[0]": value})
        )

    def find_user(self, username: str, email: str) -> UsersResult:
        """Localiza a pessoa pelo nome de usuário e, se não achar, pelo e-mail.

        `data` vazio com `ok` quer dizer que ela não existe no Moodle.
        """
        result = UsersResult(ok=True, data=[])
        for field, value in (("username", username), ("email", email)):
            if not value:
                continue
            result = self.search_users(field, value.lower())
            if not result.ok or result.data:
                break
        return result

    def get_course_roles(self, course_id: int, user_id: int) -> CourseRolesResult:
        """Papéis (shortname) da pessoa no curso."""
        def query() -> list[str]:
            profiles = self.call(
                "core_user_get_course_user_profiles",
                list[CourseProfile],
                **{"userlist[0][userid]": user_id, "userlist[0][courseid]": course_id},
            )
            return [role.shortname for profile in profiles for role in profile.roles]

        return self._result(CourseRolesResult, query)

    def get_enrolled_users(self, course_id: int) -> EnrolledUsersResult:
        """Todos os matriculados no curso (alunos e professores)."""
        return self._result(
            EnrolledUsersResult,
            lambda: self.call("core_enrol_get_enrolled_users", list[EnrolledUser], courseid=course_id)
        )

    def get_activities_completion(self, course_id: int, user_id: int) -> ActivitiesCompletionResult:
        return self._result(
            ActivitiesCompletionResult,
            lambda: self.call(
                "core_completion_get_activities_completion_status",
                ActivitiesCompletionResponse,
                courseid=course_id,
                userid=user_id,
            ).statuses
        )

    def get_user_grades(self, course_id: int, user_id: int) -> GradesResult:
        """Notas do aluno no curso; o item de type "course" é o total."""
        def query() -> list[GradeItem]:
            data = self.call("gradereport_user_get_grade_items", GradesResponse, courseid=course_id, userid=user_id)
            return data.users[0].items if data.users else []

        return self._result(GradesResult, query)

    def get_quiz_attempts(self, quiz_id: int, user_id: int, status: str = "finished") -> QuizAttemptsResult:
        """status: "finished", "unfinished" ou "all"."""
        return self._result(
            QuizAttemptsResult,
            lambda: self.call(
                "mod_quiz_get_user_attempts", QuizAttemptsResponse, quizid=quiz_id, userid=user_id, status=status
            ).attempts
        )

    def get_course_tracking(
        self, course_id: int, now: datetime | None = None, user_id: int | None = None
    ) -> CourseTrackingResult:
        """Status de cada tarefa e prova por aluno; com `user_id`, só o desse aluno (bem mais leve)."""
        now = now or datetime.now(timezone.utc)
        return self._result(
            CourseTrackingResult, lambda: build_course_tracking(self.call, course_id, now, user_id)
        )
