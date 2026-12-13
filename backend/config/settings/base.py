"""Configuración común a todos los entornos.

Los valores sensibles vienen de variables de entorno.
"""

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-key-change-me-in-production-0000")
DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Terceros
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "corsheaders",
    # Módulos de VetCare
    "apps.common",
    "apps.accounts",
    "apps.clients",
    "apps.clinical",
    "apps.scheduling",
    "apps.inventory",
    "apps.hospitalization",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "vetcare"),
        "USER": os.environ.get("POSTGRES_USER", "vetcare"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "vetcare"),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

AUTH_USER_MODEL = "accounts.User"

# Contraseñas con hash Argon2 y sal (NFR_01). PBKDF2 queda para verificar hashes antiguos.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.SessionJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

# Documentación OpenAPI (NFR_30): /api/schema/, /api/docs/ (Swagger UI) y /api/redoc/.
SPECTACULAR_SETTINGS = {
    "TITLE": "VetCare API",
    "DESCRIPTION": (
        "API del sistema de gestión para clínicas veterinarias VetCare. "
        "Para probar endpoints protegidos: llama a `POST /api/accounts/login/`, copia el "
        "`access` de la respuesta y pégalo en **Authorize**. El token dura 5 minutos."
    ),
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/",
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_SETTINGS": {"persistAuthorization": True, "displayRequestDuration": True},
    # Evita la colisión de nombres entre los enum "status" de distintos modelos (p. ej. mascota y
    # cita) en el esquema OpenAPI.
    "ENUM_NAME_OVERRIDES": {
        "AppointmentStatusEnum": "apps.scheduling.models.AppointmentStatus",
        "PetStatusEnum": "apps.clients.models.PetStatus",
        "HealthStatusEnum": "apps.hospitalization.models.HealthStatus",
    },
    "TAGS": [
        {"name": "accounts", "description": "Login, sesión, personal y cuentas de propietarios."},
        {"name": "clients", "description": "Propietarios, mascotas y especies."},
        {"name": "inventory", "description": "Proveedores, ítems y recepciones de compra."},
        {"name": "health", "description": "Estado de la API."},
    ],
}

# Tokens JWT (NFR_03). La firma y la expiración se validan en cada petición.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=5),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=8),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# Reglas de acceso (BR_05, BR_06).
LOGIN_MAX_FAILED_ATTEMPTS = 5
LOGIN_LOCKOUT_MINUTES = 15
SESSION_INACTIVITY_MINUTES = 10

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "VetCare <no-responder@vetcare.local>")

# Dirección del frontend, para armar los enlaces que se envían por correo.
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")
# Vigencia del enlace de invitación al portal del propietario (FR_17).
OWNER_INVITATION_HOURS = 72
