from concurrent.futures import ThreadPoolExecutor

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import InvalidPage, Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse, reverse_lazy
from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_aware
from django.views import View
from django.views.decorators.cache import never_cache
from django.utils.decorators import method_decorator

from .models import Discipline, Event
from .moodle import MoodleClient, MoodleError


class CalendarView(View):
    template_name = 'event/calendar.html'

    def get(self, request):
        return render(request, self.template_name)


@method_decorator(never_cache, name='dispatch')
class EventListView(View):

    def get(self, request):
        user = request.user
        groups = set(user.groups.values_list('name', flat=True)) if user.is_authenticated else set()
        events = Event.objects.select_related('discipline').only(
            'title', 'event_date', 'description', 'event_local',
            'discipline__name', 'discipline__teacher',
        )
        is_teacher = 'Professor' in groups and 'Aluno' not in groups
        if 'Aluno' in groups:
            events = events.filter(discipline__students=user)
        elif is_teacher:
            events = events.filter(discipline__teacher=user)

        start = request.GET.get('start')
        end = request.GET.get('end')
        if start is not None or end is not None:
            try:
                start_date = parse_datetime(start or '')
                end_date = parse_datetime(end or '')
            except (ValueError, OverflowError):
                start_date = end_date = None
            if not start_date or not end_date or not is_aware(start_date) or not is_aware(end_date) or start_date >= end_date:
                return JsonResponse({'error': 'O intervalo de eventos é inválido.'}, status=400)
            events = events.filter(event_date__gte=start_date, event_date__lt=end_date)

        return JsonResponse([
            {
                'title': event.title,
                'start': event.event_date.isoformat(),
                'description': event.description,
                'extendedProps': {
                    'event_local': event.event_local,
                    'discipline': event.discipline.name,
                    'students_url': (
                        reverse('event-students', args=[event.pk])
                        if is_teacher and event.discipline.teacher_id == user.pk
                        else None
                    ),
                },
            }
            for event in events
        ], safe=False)


@method_decorator(never_cache, name='dispatch')
class MoodleActivitiesView(LoginRequiredMixin, View):
    login_url = reverse_lazy('admin:login')

    def get(self, request, pk):
        user = request.user
        if not user.has_perm('event.add_event') and not user.has_perm('event.change_event'):
            return JsonResponse({'error': 'Você não tem permissão para consultar atividades.'}, status=403)
        disciplines = Discipline.objects.all() if user.is_superuser else Discipline.objects.filter(teacher=user)
        discipline = get_object_or_404(disciplines, pk=pk)
        if not discipline.moodle_course_id:
            return JsonResponse({'activities': [], 'linked': False})
        try:
            activities = MoodleClient().activities(discipline.moodle_course_id)
        except MoodleError:
            return JsonResponse({'error': 'Não foi possível carregar as atividades do Moodle.'}, status=502)
        return JsonResponse({'activities': activities, 'linked': True})


@method_decorator(never_cache, name='dispatch')
class EventStudentsView(LoginRequiredMixin, View):
    login_url = reverse_lazy('admin:login')

    def get(self, request, pk):
        user = request.user
        groups = set(user.groups.values_list('name', flat=True))
        if 'Professor' not in groups or 'Aluno' in groups:
            return JsonResponse({'error': 'Acesso restrito ao professor da disciplina.'}, status=403)

        event = get_object_or_404(Event.objects.select_related('discipline'), pk=pk, discipline__teacher=user)
        course_id = event.discipline.moodle_course_id
        if not course_id or not event.moodle_activity_id:
            students = event.discipline.students.order_by('first_name', 'last_name', 'username')
            return JsonResponse({'students': [
                {'name': student.get_full_name() or student.username, 'completion': None}
                for student in students
            ]})

        moodle = MoodleClient()
        try:
            participants = moodle.enrolled_users(course_id)
            students = {}
            for participant in participants:
                roles = participant.get('roles')
                if not isinstance(roles, list):
                    raise MoodleError('O Moodle não informou os papéis dos participantes.')
                if any(isinstance(role, dict) and role.get('shortname') == 'student' for role in roles):
                    user_id = participant['id']
                    students[user_id] = str(participant.get('fullname') or participant.get('username') or f'Aluno {user_id}')
        except MoodleError:
            return JsonResponse({'error': 'Não foi possível consultar a lista de alunos no Moodle.'}, status=502)

        paginator = Paginator(sorted(students.items(), key=lambda item: (item[1].casefold(), item[0])), 5)
        try:
            page = paginator.page(request.GET.get('page', '1'))
        except InvalidPage:
            return JsonResponse({'error': 'Página de alunos inválida.'}, status=400)

        def row(student):
            user_id, name = student
            try:
                completion = moodle.activity_completion(course_id, user_id, event.moodle_activity_id)
            except MoodleError:
                completion = 'unavailable'
            return {'name': name, 'completion': completion}

        with ThreadPoolExecutor(max_workers=5) as workers:
            results = list(workers.map(row, page.object_list))

        return JsonResponse({
            'students': results, 'total': paginator.count, 'page': page.number, 'pages': paginator.num_pages,
            'source': 'moodle',
        })
