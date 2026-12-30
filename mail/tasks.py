import logging
import re
from email.mime.image import MIMEImage
from html import unescape
from pathlib import Path

from celery import shared_task
from decouple import config
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.core.management import call_command


_logger = logging.getLogger(__name__)

# Vai anexado à mensagem (cid:): aparece mesmo com imagens externas bloqueadas.
LOGO_PATH = Path(__file__).parent / "assets" / "logo_usdb.png"
LOGO_CID = "logo-usdb"


def _plain_text(html: str) -> str:
    """Versão em texto, para quem não exibe HTML, tirada do próprio template."""
    # Fora o <head> e o trecho oculto de prévia; o link mantém o endereço.
    html = re.sub(r'(?s)<head>.*?</head>|<div style="display:none.*?</div>', "", html)
    html = re.sub(r'<a href="([^"]+)"[^>]*>(.*?)</a>', r"\2: \1", html).replace("<br>", "\n")
    lines = (line.strip() for line in unescape(strip_tags(html)).splitlines())
    return "\n\n".join(line for line in lines if line)


@shared_task
def send_inactivity_email(email: str, name: str, last_access: str = "", ago: str = ""):
    """`last_access` vazio é quem nunca acessou. Sem nova tentativa automática: o
    servidor pode ter aceitado a mensagem antes de a conexão cair, e o aluno
    receberia o aviso duas vezes."""
    context = {
        "name": name, "last_access": last_access, "ago": ago, "logo_cid": LOGO_CID,
        "moodle_url": config("MOODLE_BASE_URL", default="").rstrip("/"),
    }
    subject = "AgendaTEC: retome seus estudos" if last_access else "AgendaTEC: comece seus estudos"
    html = render_to_string("mail/inactivity_email.html", context)
    message = EmailMultiAlternatives(subject, _plain_text(html), settings.DEFAULT_FROM_EMAIL, [email])
    message.attach_alternative(html, "text/html")

    logo = MIMEImage(LOGO_PATH.read_bytes())
    logo.add_header("Content-ID", f"<{LOGO_CID}>")
    logo.add_header("Content-Disposition", "inline", filename=LOGO_PATH.name)
    message.attach(logo)
    message.mixed_subtype = "related"
    message.send()


@shared_task
def send_daily_inactivity_emails():
    """Disparo diário (Celery beat). Ver o comando para a regra."""
    if not settings.INACTIVITY_EMAILS_ENABLED:
        _logger.info("Envio diário de inatividade desligado (INACTIVITY_EMAILS_ENABLED).")
        return
    call_command("enviar_alertas_inatividade")
