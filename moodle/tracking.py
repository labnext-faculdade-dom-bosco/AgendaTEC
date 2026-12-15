"""Monta o tracking das atividades (tarefas e provas) de uma disciplina.

Os objetos devolvidos e o significado de cada status estão em moodle/schemas.py.

`call(wsfunction, **params)` é a função que consulta o Moodle (MoodleService.call).
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from moodle.schemas import (
    Activity,
    ActivityStatus,
    ActivityType,
    CourseTracking,
    StudentTracking,
    from_moodle_ts,
)


# ---------- Busca de dados no Moodle ----------

def _get_students(call, course_id: int) -> list[dict]:
    users = call("core_enrol_get_enrolled_users", courseid=course_id)
    # Ignora professores/admin: só quem tem o papel "student".
    return [u for u in users if any(r.get("shortname") == "student" for r in u.get("roles", []))]


def _get_assignments(call, course_id: int) -> list[dict]:
    data = call("mod_assign_get_assignments", **{"courseids[0]": course_id})
    return [a for course in data.get("courses", []) for a in course.get("assignments", [])]


def _get_quizzes(call, course_id: int) -> list[dict]:
    data = call("mod_quiz_get_quizzes_by_courses", **{"courseids[0]": course_id})
    return data.get("quizzes", [])


def _get_submissions(call, assignments: list[dict]) -> dict[tuple[int, int], dict]:
    """Devolve {(assignment_id, user_id): entrega}."""
    if not assignments:
        return {}
    params = {f"assignmentids[{i}]": a["id"] for i, a in enumerate(assignments)}
    data = call("mod_assign_get_submissions", **params)
    return {
        (item["assignmentid"], sub["userid"]): sub
        for item in data.get("assignments", [])
        for sub in item.get("submissions", [])
    }


def _get_attempts(call, quizzes: list[dict], students: list[dict]) -> dict[tuple[int, int], list]:
    """Devolve {(quiz_id, user_id): tentativas}."""
    def fetch(pair):
        quiz_id, user_id = pair
        data = call("mod_quiz_get_user_attempts", quizid=quiz_id, userid=user_id, status="all")
        return data.get("attempts", [])

    # O Moodle só responde um aluno e uma prova por chamada, então faz várias em paralelo.
    pairs = [(q["id"], s["id"]) for q in quizzes for s in students]
    with ThreadPoolExecutor(max_workers=8) as workers:
        return dict(zip(pairs, workers.map(fetch, pairs)))


# ---------- Regras de status ----------

def _activity(
    cmid: int, kind: ActivityType, name: str, due_ts: int | None, submitted_ts: int | None,
    now: datetime, started: bool = False,
) -> Activity:
    due = from_moodle_ts(due_ts)
    submitted_at = from_moodle_ts(submitted_ts)

    if submitted_at:
        status = ActivityStatus.LATE if due and submitted_at > due else ActivityStatus.SUBMITTED
    elif started:
        status = ActivityStatus.IN_PROGRESS
    elif due and now > due:
        status = ActivityStatus.MISSING
    else:
        status = ActivityStatus.PENDING

    return Activity(
        cmid=cmid, type=kind, name=name, status=status, due_date=due, submitted_at=submitted_at
    )


def _assign_activity(assignment: dict, submission: dict | None, now: datetime) -> Activity:
    submitted = submission and submission.get("status") == "submitted"
    return _activity(
        assignment["cmid"], ActivityType.ASSIGN, assignment["name"],
        due_ts=assignment.get("duedate"),
        submitted_ts=submission.get("timemodified") if submitted else None,
        now=now,
    )


def _quiz_activity(quiz: dict, attempts: list[dict], now: datetime) -> Activity:
    finished = [a.get("timefinish", 0) for a in attempts if a.get("state") == "finished"]
    return _activity(
        quiz["coursemodule"], ActivityType.QUIZ, quiz["name"],
        due_ts=quiz.get("timeclose"),
        submitted_ts=max(finished, default=None),
        now=now,
        started=any(a.get("state") in ("inprogress", "overdue") for a in attempts),
    )


# ---------- Função principal ----------

def build_course_tracking(call, course_id: int, now: datetime) -> CourseTracking:
    students = _get_students(call, course_id)
    assignments = _get_assignments(call, course_id)
    quizzes = _get_quizzes(call, course_id)
    submissions = _get_submissions(call, assignments)
    attempts = _get_attempts(call, quizzes, students)

    result = []
    for student in students:
        activities = [
            _assign_activity(a, submissions.get((a["id"], student["id"])), now)
            for a in assignments
        ] + [
            _quiz_activity(q, attempts[(q["id"], student["id"])], now)
            for q in quizzes
        ]
        result.append(
            StudentTracking(
                user_id=student["id"],
                fullname=student["fullname"],
                last_access=from_moodle_ts(student.get("lastaccess")),
                activities=activities,
            )
        )

    return CourseTracking(course_id=course_id, students=result)
