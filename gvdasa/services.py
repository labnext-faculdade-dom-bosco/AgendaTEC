import logging

import requests
from decouple import config
from pydantic import ValidationError

from gvdasa.schemas import GvdasaModel, GvdasaResult, Student, StudentResult, Teacher, TeacherResult

_logger = logging.getLogger(__name__)


class GvdasaService:
    def __init__(self, base_url: str = None):
        self.base_url = (base_url or config("GVDASA_BASE_URL")).rstrip("/")
        self.token = config("GVDASA_API_KEY")
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
        }

    def _get(self, path: str, model: type[GvdasaModel], result: type[GvdasaResult]) -> GvdasaResult:
        """Faz o GET e devolve um `result` com a resposta validada como `model`, ou com o erro."""
        gvdasa_url = f"{self.base_url}{path}"
        try:
            response = requests.get(gvdasa_url, headers=self.headers, timeout=15)
            response.raise_for_status()
            data = response.json()
            # A GVDASA responde HTTP 200 mesmo quando não acha o registro:
            # {"status": "error", "message": "Aluno não encontrado"}.
            if isinstance(data, dict) and data.get("status") == "error":
                message = data.get("message") or "Erro da GVDASA"
                _logger.warning(f"GVDASA error on GET {gvdasa_url}: {message}")
                return result(ok=False, error=message)
            return result(ok=True, data=model.model_validate(data))
        except ValidationError as error:
            # A GVDASA respondeu, mas não no formato que o modelo espera.
            _logger.error(
                f"Unexpected response on GET {gvdasa_url}: {error.error_count()} error(s) in {error.title}"
            )
            return result(ok=False, error="Resposta da GVDASA em formato inesperado")
        except Exception as error:
            _logger.error(f"Request error on GET {gvdasa_url}: {error}")
            return result(ok=False, error=str(error))

    def get_student_info(self, registration: str) -> StudentResult:
        return self._get(f"/consultaAluno/{registration}", Student, StudentResult)

    def get_teacher_info(self, email: str) -> TeacherResult:
        return self._get(f"/consultaProfessor/{email}", Teacher, TeacherResult)
