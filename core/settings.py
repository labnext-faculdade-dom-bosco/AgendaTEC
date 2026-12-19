from pathlib import Path
from decouple import config
from celery.schedules import crontab
import os

# Diretório base do projeto
BASE_DIR = Path(__file__).resolve().parent.parent

# Chave secreta do Django
SECRET_KEY = config('DJANGO_SECRET_KEY')

# Modo de debug (False em produção!)
DEBUG = config('DJANGO_DEBUG', default=False, cast=bool)

# Hosts permitidos
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")
CSRF_TRUSTED_ORIGINS = os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",")

# Segurança / Proxy
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Configuração do Azure
AZURE_TENANT_ID = config("AZURE_TENANT_ID")
AZURE_CLIENT_ID = config("AZURE_CLIENT_ID")
AZURE_CLIENT_SECRET = config("AZURE_CLIENT_SECRET")

SITE_ID = 1                        # ID do site ativo no banco
SOCIALACCOUNT_LOGIN_ON_GET = True  # Redireciona direto para o provedor
ACCOUNT_EMAIL_VERIFICATION = "none"  # Desabilita a confirmação de email

# Configurações dos provedores OAuth (credenciais, escopos, tenant)
SOCIALACCOUNT_PROVIDERS = {
    "microsoft": {
        "APP": {
            "client_id": AZURE_CLIENT_ID,
            "secret": AZURE_CLIENT_SECRET,
        },
        "TENANT": AZURE_TENANT_ID,
        "SCOPE": ["User.Read"],
    }
}

LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

# Aplicações instaladas
INSTALLED_APPS = [
    "jazzmin",                      # Estilos personalizados para o Django Admin
    "django.contrib.admin",         # Interface de administração
    "django.contrib.auth",          # Sistema de autenticação e permissões
    "django.contrib.contenttypes",  # Relações genéricas entre modelos
    "django.contrib.sessions",      # Suporte a sessões de usuário
    "django.contrib.messages",      # Sistema de mensagens temporárias (flash messages)
    "django.contrib.staticfiles",   # Gerenciamento de arquivos estáticos (CSS, JS, imagens)
    "django.contrib.sites",         # Dependência exigida pelo allauth
    "django_celery_beat",           # Agendamento de tarefas
    "auth_user_custom",             # Aplicativo Customizado, Autenticação de Usuário customizada
    "event",                        # Cadastro de eventos
    "message",                      # Envio de mensagem via WhatsApp
    "academic",                     # Conteúdo acadêmico
    "gvdasa",                       # Integração com o portal da faculdade
    "allauth",                      # Core do django-allauth
    "allauth.account",              # Gerenciamento de contas locais (login, logout, cadastro)
    "allauth.socialaccount",        # Suporte a autenticação via provedores externos (OAuth)
    "allauth.socialaccount.providers.microsoft",  # Provedor Microsoft (Azure AD)
]

AUTH_USER_MODEL = 'auth_user_custom.User'

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",  # Camada de autenticação padrão do Django
    "allauth.account.auth_backends.AuthenticationBackend",  # Camada de autenticação com uma conta Microsoft
]

# Middlewares
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",            # Segurança básica
    "django.contrib.sessions.middleware.SessionMiddleware",     # Habilita sessões
    "django.middleware.common.CommonMiddleware",                # Funcionalidades gerais (redirecionamento www, etc.)
    "django.middleware.csrf.CsrfViewMiddleware",                # Proteção contra CSRF
    "django.contrib.auth.middleware.AuthenticationMiddleware",  # Associa o usuário autenticado à requisição
    "django.contrib.messages.middleware.MessageMiddleware",     # Sistema de mensagens (flash messages)
    "django.middleware.clickjacking.XFrameOptionsMiddleware",   # Proteção contra clickjacking
    "allauth.account.middleware.AccountMiddleware",             # Gerencia estado da sessão de autenticação
]

# Configuração de URLs e WSGI
ROOT_URLCONF = "core.urls"
WSGI_APPLICATION = "core.wsgi.application"

# Templates
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / 'templates'],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Banco de dados
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("POSTGRES_DB"),
        "USER": config("POSTGRES_USER"),
        "PASSWORD": config("POSTGRES_PASSWORD"),
        "HOST": config("POSTGRES_HOST"),
        "PORT": config("POSTGRES_PORT"),
    }
}
# Tipo padrão de chave primária
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Validações de senha
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internacionalização
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]

# Arquivos estáticos
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "core" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Integração Moodle e transporte de e-mail. Em desenvolvimento, não envia e-mails reais.
MOODLE_API_BASE_URL = config('MOODLE_API_BASE_URL', default='')
MOODLE_TIMEOUT = config('MOODLE_TIMEOUT', default=20, cast=int)
EMAIL_BACKEND = config('EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = config('EMAIL_HOST', default='')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_TIMEOUT = 20
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='AgendaTEC <noreply@example.invalid>')

# Arquivos de mídia (uploads)
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

JAZZMIN_SETTINGS = {
    "site_title": "AgendaTEC",
    "site_header": "AgendaTEC",
    "welcome_sign": "Bem-vindo(a)!",
    "site_brand": "AgendaTEC",
    "login_logo": "img/agenda_tec_logo.svg",
    "site_logo": "img/agenda_tec_logo_menu.svg",
    "favicon": None,
    "site_logo_classes": "img-fluid",
    "custom_css": "css/admin_overrides_v2.css",
    "icons": {
        "auth": "fas fa-users-cog",
        "auth.Group": "fas fa-users",
        "auth.user": "fas fa-user",
        "auth_user_custom.User": "fas fa-user",
        "academic.AcademicContent": "fas fa-book-open",
        "academic.AcademicFaq": "fas fa-question-circle",
        "academic.JobOpportunity": "fas fa-briefcase",
        "event.CalendarModelView": "fas fa-calendar-alt",
        "event.InactivityDashboard": "fas fa-bell",
        "event.Discipline": "fas fa-chalkboard-teacher",
        "event.Event": "fas fa-calendar-check",
        "event.Registration": "fas fa-user-graduate",
    },
}

# Envio automático de mensagens
CELERY_BROKER_URL = 'redis://redis:6379/0'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
INACTIVITY_TASK_EAGER = config('INACTIVITY_TASK_EAGER', default=DEBUG, cast=bool)
CELERY_TIMEZONE = 'America/Sao_Paulo'

CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'

CELERY_BEAT_SCHEDULE = {
    'send-whatsapp-daily-message': {
        'task': 'message.tasks.dispatch_notifications',
        'schedule': crontab(hour=7, minute=0),
    },
}
