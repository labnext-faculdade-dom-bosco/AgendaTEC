"""Monta o tracking das atividades (tarefas e provas) de uma disciplina.

Os objetos devolvidos e o significado de cada status estão em moodle/schemas.py.

`call(wsfunction, model, **params)` é a função que consulta o Moodle
(MoodleService.call) e já devolve a resposta validada como `model`.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable

from moodle.schemas import (
    Activity,
    ActivityStatus,
    ActivityType,
    Assignment,
    AssignmentsResponse,
    CourseActivity,
    CourseTracking,
    EnrolledUser,
    Quiz,
    QuizAttempt,
    QuizAttemptsResponse,
    QuizzesResponse,
    StudentTracking,
    Submission,
    SubmissionsResponse,
)

# call(wsfunction, model, **params) -> resposta validada como `model`
MoodleCall = Callable[..., Any]


# ---------- Busca de dados no Moodle ----------

def _get_students(call: MoodleCall, course_id: int) -> list[EnrolledUser]:
    users: list[EnrolledUser] = call("core_enrol_get_enrolled_users", list[EnrolledUser], courseid=course_id)
    # Ignora professores/admin: só quem tem o papel "student".
    return [u for u in users if u.is_student]


def _get_assignments(call: MoodleCall, course_id: int) -> list[Assignment]:
    data: AssignmentsResponse = call(
        "mod_assign_get_assignments", AssignmentsResponse, **{"courseids[0]": course_id}
    )
    return [assignment for course in data.courses for assignment in course.assignments]


def _get_quizzes(call: MoodleCall, course_id: int) -> list[Quiz]:
    data: QuizzesResponse = call(
        "mod_quiz_get_quizzes_by_courses", QuizzesResponse, **{"courseids[0]": course_id}
    )
    return data.quizzes


def _get_submissions(call: MoodleCall, assignments: list[Assignment]) -> dict[tuple[int, int], Submission]:
    """Devolve {(assignment_id, user_id): entrega}."""
    if not assignments:
        return {}
    params = {f"assignmentids[{i}]": a.id for i, a in enumerate(assignments)}
    data: SubmissionsResponse = call("mod_assign_get_submissions", SubmissionsResponse, **params)
    return {
        (item.assignment_id, submission.user_id): submission
        for item in data.assignments
        for submission in item.submissions
    }


def _get_attempts(
    call: MoodleCall, quizzes: list[Quiz], students: list[EnrolledUser]
) -> dict[tuple[int, int], list[QuizAttempt]]:
    """Devolve {(quiz_id, user_id): tentativas}."""
    def fetch(pair: tuple[int, int]) -> list[QuizAttempt]:
        quiz_id, user_id = pair
        data: QuizAttemptsResponse = call(
            "mod_quiz_get_user_attempts", QuizAttemptsResponse, quizid=quiz_id, userid=user_id, status="all"
        )
        return data.attempts

    # O Moodle só responde um aluno e uma prova por chamada, então faz várias em paralelo.
    pairs = [(q.id, s.id) for q in quizzes for s in students]
    with ThreadPoolExecutor(max_workers=8) as workers:
        return dict(zip(pairs, workers.map(fetch, pairs)))


# ---------- Regras de status ----------

def _activity(
    cmid: int, kind: ActivityType, name: str, due: datetime | None, submitted_at: datetime | None,
    now: datetime, started: bool = False,
) -> Activity:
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


def _assign_activity(assignment: Assignment, submission: Submission | None, now: datetime) -> Activity:
    submitted = submission is not None and submission.submitted
    return _activity(
        assignment.cmid, ActivityType.ASSIGN, assignment.name,
        due=assignment.due_date,
        submitted_at=submission.time_modified if submitted else None,
        now=now,
    )


def _quiz_activity(quiz: Quiz, attempts: list[QuizAttempt], now: datetime) -> Activity:
    finished = [a.time_finish for a in attempts if a.finished and a.time_finish]
    return _activity(
        quiz.cmid, ActivityType.QUIZ, quiz.name,
        due=quiz.time_close,
        submitted_at=max(finished, default=None),
        now=now,
        started=any(a.open for a in attempts),
    )


# ---------- Função principal ----------

def build_course_tracking(
    call: MoodleCall, course_id: int, now: datetime, user_id: int | None = None
) -> CourseTracking:
    """Com `user_id`, traz só esse aluno: as tentativas de prova custam uma chamada
    por aluno e por prova, então isso evita consultar a turma inteira sem precisar."""
    students = _get_students(call, course_id)
    if user_id is not None:
        students = [s for s in students if s.id == user_id]
    assignments = _get_assignments(call, course_id)
    quizzes = _get_quizzes(call, course_id)
    submissions = _get_submissions(call, assignments)
    attempts = _get_attempts(call, quizzes, students)

    result = []
    for student in students:
        activities = [
            _assign_activity(a, submissions.get((a.id, student.id)), now)
            for a in assignments
        ] + [
            _quiz_activity(q, attempts[(q.id, student.id)], now)
            for q in quizzes
        ]
        result.append(
            StudentTracking(
                user_id=student.id,
                fullname=student.fullname,
                email=student.email,
                last_access=student.last_access,
                phone=student.phone,
                activities=activities,
            )
        )

    course_activities = [
        CourseActivity(cmid=a.cmid, type=ActivityType.ASSIGN, name=a.name, due_date=a.due_date)
        for a in assignments
    ] + [
        CourseActivity(cmid=q.cmid, type=ActivityType.QUIZ, name=q.name, due_date=q.time_close)
        for q in quizzes
    ]

    return CourseTracking(course_id=course_id, students=result, activities=course_activities)
