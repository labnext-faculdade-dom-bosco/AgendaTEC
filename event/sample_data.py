"""Dados de exemplo das telas de acompanhamento (Dashboard, Calendário e Alunos).

Essas telas ainda não leem o Moodle: exibem os dados fictícios abaixo, e por
isso mostram o selo "Dados de exemplo". Quando a coleta real existir, basta
trocar as funções deste módulo por consultas de verdade, mantendo o formato.
"""
from datetime import datetime, timedelta

# "Hoje" dos dados de exemplo: todas as contagens de dias partem desta data.
REFERENCE_DATE = datetime(2026, 10, 22, 12, 0)

TOTAL_STUDENTS = 30

ACTIVITY_TYPES = {
    "tarefa": {"label": "Tarefa", "color": "blue"},
    "prova": {"label": "Prova", "color": "orange"},
    "atividade": {"label": "Atividade", "color": "teal"},
}

COURSES = [
    "Análise e Desenvolvimento de Sistemas (ADS)",
    "Sistemas de Informação",
    "Ciência da Computação",
]

DISCIPLINES = ["Banco de Dados", "Engenharia de Software", "Programação Web"]

PERIODS = ["Outubro de 2026", "Setembro de 2026", "Agosto de 2026", "Julho de 2026"]

SUMMARY = {"collected": 24, "completed": 15, "in_progress": 6, "overdue": 3}

LAST_COLLECTION = "[dd/mm/aaaa hh:mm]"

_ACTIVITIES = [
    (1, "Primeiro Trabalho", "tarefa", "Engenharia de Software", datetime(2026, 10, 6, 16, 10), 21),
    (2, "Prova 1", "prova", "Banco de Dados", datetime(2026, 10, 14, 19, 0), 27),
    (3, "Atividade 1", "atividade", "Programação Web", datetime(2026, 10, 20, 23, 59), 24),
    (4, "Trabalho 2", "tarefa", "Banco de Dados", datetime(2026, 10, 28, 23, 59), 9),
    (5, "Prova 2", "prova", "Engenharia de Software", datetime(2026, 11, 11, 19, 0), 0),
]


def _activity(pk, name, kind, discipline, due, done):
    overdue_days = (REFERENCE_DATE.date() - due.date()).days
    closed = due < REFERENCE_DATE
    return {
        "id": pk,
        "name": name,
        "type": kind,
        "type_label": ACTIVITY_TYPES[kind]["label"],
        "type_color": ACTIVITY_TYPES[kind]["color"],
        "discipline": discipline,
        "course": "ADS",
        "due": due.strftime("%Y-%m-%dT%H:%M:%S"),
        "due_short": due.strftime("%d/%m %H:%M"),
        "due_long": due.strftime("%d/%m/%Y, %H:%M"),
        "done": done,
        "total": TOTAL_STUDENTS,
        "pending": TOTAL_STUDENTS - done,
        "percent": round(done * 100 / TOTAL_STUDENTS),
        "closed": closed,
        "status_label": "Prazo encerrado" if closed else "No prazo",
        "status_color": "red" if closed else "ok",
        "overdue_days": overdue_days if closed else 0,
    }


def get_activities():
    return [_activity(*row) for row in _ACTIVITIES]


def get_activity(pk):
    return next((a for a in get_activities() if a["id"] == pk), None)


def get_overdue_activities():
    """Atividades com prazo vencido e alunos pendentes."""
    return [a for a in get_activities() if a["closed"] and a["pending"]]


# (matrícula, último acesso, concluiu) dos primeiros alunos; os demais são gerados.
_FIRST_STUDENTS = [
    (26221001, datetime(2026, 10, 22, 8, 15), True),
    (26221002, datetime(2026, 10, 21, 21, 40), True),
    (26221005, datetime(2026, 10, 11, 14, 5), False),
    (26221007, datetime(2026, 10, 19, 19, 22), True),
    (26221011, datetime(2026, 9, 18, 10, 30), False),
    (26221014, datetime(2026, 10, 17, 16, 48), True),
    (26221018, datetime(2026, 10, 15, 11, 12), True),
    (26221021, datetime(2026, 10, 8, 9, 3), False),
]


def _student_rows(done_total):
    rows = []
    done_left = done_total
    for registration, last_access, done in _FIRST_STUDENTS:
        done = done and done_left > 0
        if done:
            done_left -= 1
        rows.append((registration, last_access, done))
    registration = rows[-1][0]
    for index in range(len(rows), TOTAL_STUDENTS):
        registration += 2 + index % 3
        slots_left = TOTAL_STUDENTS - index
        done = done_left >= slots_left or (done_left > 0 and index % 4 != 2)
        if done:
            done_left -= 1
        days = (index * 7) % 10 if done else 6 + (index * 5) % 31
        last_access = REFERENCE_DATE.replace(hour=8 + index % 13, minute=(index * 17) % 60) - timedelta(days=days)
        rows.append((registration, last_access, done))
    return rows


def get_students(activity):
    """Alunos da atividade, com último acesso e situação de conclusão."""
    students = []
    for index, (registration, last_access, done) in enumerate(_student_rows(activity["done"]), start=1):
        days = (REFERENCE_DATE.date() - last_access.date()).days
        if days == 0:
            ago = "hoje"
        elif days == 1:
            ago = "há 1 dia"
        else:
            ago = "há {} dias".format(days)
        students.append({
            "name": "Aluno {:02d}".format(index),
            "email": "{}@faculdadedombosco.edu.br".format(registration),
            "last_access": last_access.strftime("%d/%m/%Y %H:%M"),
            "days": days,
            "ago": ago,
            "done": done,
        })
    return students
