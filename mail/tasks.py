import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.core.management import call_command


_logger = logging.getLogger(__name__)


@shared_task
def send_inactivity_email(email: str, name: str, last_access: str = "", ago: str = ""):
    """`last_access` vazio é quem nunca acessou. Sem nova tentativa automática: o
    servidor pode ter aceitado a mensagem antes de a conexão cair, e o aluno
    receberia o aviso duas vezes."""
    html = render_to_string("mail/inactivity_email.html", {
        "name": name, "last_access": last_access, "ago": ago,
    })
    subject = "AgendaTEC: retome seus estudos" if last_access else "AgendaTEC: comece seus estudos"
    # Versão em texto, para quem não exibe HTML.
    lines = (line.strip() for line in strip_tags(html).splitlines())
    text = "\n\n".join(line for line in lines if line)
    send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, [email], html_message=html)


@shared_task
def send_daily_inactivity_emails():
    """Disparo diário (Celery beat). Ver o comando para a regra."""
    if not settings.INACTIVITY_EMAILS_ENABLED:
        _logger.info("Envio diário de inatividade desligado (INACTIVITY_EMAILS_ENABLED).")
        return
    call_command("enviar_alertas_inatividade")
