"""Quem recebe o aviso de inatividade. Nada é gravado: tudo vem do Moodle."""
from event.schemas import StudentRow

INACTIVE_AFTER_DAYS = 5


def daily_recipients(students: list[StudentRow]) -> list[StudentRow]:
    """Alunos com e-mail que completam hoje INACTIVE_AFTER_DAYS dias sem acessar.

    Só o dia exato: é o que impede o envio diário de repetir o aviso, já que
    nada é gravado. Quem nunca acessou recebe apenas pelo envio manual.
    """
    return [s for s in students if s.days == INACTIVE_AFTER_DAYS and s.email]
