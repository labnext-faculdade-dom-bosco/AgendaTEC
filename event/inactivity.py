from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .models import InactivityBatch, InactivityRecipient
from .moodle import MoodleClient, MoodleError


def can_send_inactivity(user):
    return user.is_active and user.is_staff and user.has_perm('event.send_inactivity_alerts')


def create_preview(discipline, coordinator):
    if not discipline.moodle_course_id:
        raise MoodleError('Cadastre o ID da disciplina no Moodle antes de consultar.')
    users = MoodleClient().enrolled_users(discipline.moodle_course_id)
    checked_at = timezone.now()
    cutoff = checked_at - timedelta(days=5)
    recipients = []
    excluded = []
    for user in users:
        roles = user.get('roles')
        if not isinstance(roles, list):
            raise MoodleError('O Moodle não informou os papéis dos participantes. Confira as permissões do token.')
        if not any(role.get('shortname') == 'student' for role in roles if isinstance(role, dict)):
            continue
        name = str(user.get('fullname') or user.get('username') or f"Aluno {user['id']}")[:255]
        value = user.get('lastaccess')
        if value == 0:
            excluded.append({'name': name, 'reason': 'Nunca acessou: início da contagem ainda não definido.'})
            continue
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            excluded.append({'name': name, 'reason': 'Último acesso não disponível.'})
            continue
        try:
            last_access = datetime.fromtimestamp(value, tz=dt_timezone.utc)
        except (ValueError, OverflowError, OSError):
            excluded.append({'name': name, 'reason': 'Último acesso inválido.'})
            continue
        if last_access >= cutoff:
            continue
        email = str(user.get('email') or '').strip()
        try:
            validate_email(email)
        except ValidationError:
            excluded.append({'name': name, 'reason': 'E-mail ausente ou inválido.'})
            continue
        recipients.append(InactivityRecipient(moodle_user_id=user['id'], name=name, email=email, last_access=last_access))
    with transaction.atomic():
        batch = InactivityBatch.objects.create(discipline=discipline, requested_by=coordinator, checked_at=checked_at, excluded=excluded)
        for recipient in recipients:
            recipient.batch = batch
        InactivityRecipient.objects.bulk_create(recipients)
    return batch, excluded


def deliver_batch(batch_id):
    # Claim único: duplo clique ou entrega repetida da tarefa não reenvia o lote.
    if not InactivityBatch.objects.filter(pk=batch_id, status='queued').update(status='sending'):
        return
    batch = InactivityBatch.objects.select_related('discipline', 'requested_by').get(pk=batch_id)
    if not can_send_inactivity(batch.requested_by):
        InactivityBatch.objects.filter(pk=batch_id).update(status='failed', error='O solicitante não tem mais permissão para enviar alertas.')
        return
    try:
        current_users = {user['id']: user for user in MoodleClient().enrolled_users(batch.discipline.moodle_course_id)}
    except MoodleError as error:
        InactivityBatch.objects.filter(pk=batch_id).update(status='failed', error=str(error))
        return
    # Os backends locais não são entrega real; o resultado identifica a simulação.
    simulated = settings.EMAIL_BACKEND != 'django.core.mail.backends.smtp.EmailBackend'
    InactivityBatch.objects.filter(pk=batch_id).update(simulated=simulated)
    for recipient in batch.recipients.filter(status='ready'):
        current = current_users.get(recipient.moodle_user_id, {})
        access = current.get('lastaccess')
        roles = current.get('roles')
        student_role = isinstance(roles, list) and any(role.get('shortname') == 'student' for role in roles if isinstance(role, dict))
        email = current.get('email')
        if (not student_role or not isinstance(access, int) or isinstance(access, bool) or access <= 0
                or access >= (timezone.now() - timedelta(days=5)).timestamp()
                or not isinstance(email, str) or email.strip() != recipient.email):
            InactivityRecipient.objects.filter(pk=recipient.pk).update(status='skipped')
            continue
        if not InactivityRecipient.objects.filter(pk=recipient.pk, status='ready').update(status='sending'):
            continue
        body = render_to_string('event/inactivity_email.txt', {'recipient': recipient, 'discipline': batch.discipline})
        try:
            sent = send_mail(
                f'AgendaTEC: retome seus estudos em {batch.discipline.name}', body,
                settings.DEFAULT_FROM_EMAIL, [recipient.email], fail_silently=False,
            )
            status = ('simulated' if simulated else 'sent') if sent == 1 else 'failed'
        except Exception:
            # Sem retry automático: o servidor pode ter aceitado antes de uma queda da conexão.
            status = 'failed'
        InactivityRecipient.objects.filter(pk=recipient.pk).update(status=status)
    InactivityBatch.objects.filter(pk=batch_id).update(status='complete')
