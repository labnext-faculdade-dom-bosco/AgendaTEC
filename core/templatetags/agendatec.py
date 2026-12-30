"""Template tags do tema visual do painel AgendaTEC."""
from django import template
from django.contrib import admin
from django.urls import NoReverseMatch, reverse
from django.utils.safestring import mark_safe

register = template.Library()

_SVG = (
    '<svg class="at-icon" xmlns="http://www.w3.org/2000/svg" width="16" height="16" '
    'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>'
)
_SVG_FILLED = (
    '<svg class="at-icon" xmlns="http://www.w3.org/2000/svg" width="16" height="16" '
    'viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">{}</svg>'
)

_CALENDAR = (
    '<path d="M8 2v4"/><path d="M16 2v4"/>'
    '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M3 10h18"/>'
)

ICONS = {
    "dashboard": _SVG_FILLED.format(
        '<rect x="3" y="3" width="8" height="8" rx="1.5"/><rect x="13" y="3" width="8" height="8" rx="1.5"/>'
        '<rect x="3" y="13" width="8" height="8" rx="1.5"/><rect x="13" y="13" width="8" height="8" rx="1.5"/>'
    ),
    "book": _SVG.format(
        '<path d="M12 7v14"/>'
        '<path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13'
        'a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>'
    ),
    "help": _SVG.format(
        '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>'
    ),
    "briefcase": _SVG.format(
        '<rect x="2" y="7" width="20" height="14" rx="2"/>'
        '<path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M2 13h20"/>'
    ),
    "calendar": _SVG.format(
        _CALENDAR + '<path d="M8 14h.01"/><path d="M12 14h.01"/><path d="M16 14h.01"/>'
    ),
    "calendar-check": _SVG.format(_CALENDAR + '<path d="m9 16 2 2 4-4"/>'),
    "users": _SVG.format(
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
        '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'
    ),
    "user": _SVG.format('<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>'),
    "layers": _SVG.format(
        '<path d="M12 2 2 7l10 5 10-5-10-5z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>'
    ),
    "graduation": _SVG.format(
        '<path d="M22 10 12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/><path d="M22 10v6"/>'
    ),
    "trash": _SVG.format(
        '<path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>'
    ),
    "circle": _SVG.format('<circle cx="12" cy="12" r="9"/>'),
}

# Ícone de cada item do menu lateral: "app_label.ModelName".
MODEL_ICONS = {
    "academic.AcademicContent": "book",
    "academic.AcademicFaq": "help",
    "academic.JobOpportunity": "briefcase",
    "event.CalendarModelView": "calendar",
    "event.Event": "calendar-check",
    "event.Discipline": "layers",
    "event.Registration": "graduation",
    "auth.Group": "users",
    "auth_user_custom.User": "user",
}


@register.simple_tag
def at_icon(name):
    """SVG inline de um ícone do tema."""
    return mark_safe(ICONS.get(name, ICONS["circle"]))


@register.simple_tag(takes_context=True)
def at_menu(context):
    """Itens do menu lateral, com o ícone e o estado "ativo" de cada um.

    Usa a lista de apps do admin; quando a página não é do admin (403/404),
    monta a lista a partir da requisição.
    """
    request = context.get("request")
    app_list = context.get("available_apps")
    if app_list is None:
        user = getattr(request, "user", None)
        if request is None or user is None or not (user.is_active and user.is_staff):
            return []
        app_list = admin.site.get_app_list(request)

    path = getattr(request, "path", "") or ""
    menu = []
    for app in app_list:
        items = []
        for model in app["models"]:
            url = model.get("admin_url")
            if not url:
                continue
            key = "{}.{}".format(model["model"]._meta.app_label, model["object_name"])
            items.append({
                "name": model["name"],
                "url": url,
                "icon": mark_safe(ICONS.get(MODEL_ICONS.get(key), ICONS["circle"])),
                "active": path.startswith(url),
            })
        if items:
            menu.append({"name": app["name"], "items": items})
    return menu


@register.simple_tag(takes_context=True)
def at_index_url(context):
    try:
        return reverse("admin:index")
    except NoReverseMatch:
        return "/"


def is_student(user):
    """Perfil Aluno: está no grupo "Aluno" e não é superusuário.

    Alunos não veem o Dashboard de acompanhamento nem a lista de alunos de
    uma atividade (dados de outras pessoas).
    """
    if user is None or not getattr(user, "is_authenticated", False) or user.is_superuser:
        return False
    return user.groups.filter(name="Aluno").exists()


def can_see_students(user):
    """Tela "Alunos": administradores e o perfil Professor."""
    if user is None or not getattr(user, "is_authenticated", False) or is_student(user):
        return False
    return user.is_superuser or user.groups.filter(name="Professor").exists()


@register.simple_tag(takes_context=True)
def at_can_see_students(context):
    request = context.get("request")
    return can_see_students(getattr(request, "user", None))


@register.simple_tag(takes_context=True)
def at_is_student(context):
    request = context.get("request")
    return is_student(getattr(request, "user", None))


@register.simple_tag(takes_context=True)
def at_dashboard(context):
    """Dados do Dashboard, lidos do Moodle (ver event/moodle_data.py)."""
    from event import moodle_data

    return moodle_data.get_dashboard(context["request"].user)


@register.filter
def basename(value):
    """Nome do arquivo sem o caminho da pasta."""
    return str(value).replace("\\", "/").rsplit("/", 1)[-1]
