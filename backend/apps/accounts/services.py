"""Lógica de negocio de cuentas: usuarios, roles, login, sesiones y logout."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Role, User, UserSession

SESSION_CLAIM = "session_id"


# --- Errores de negocio (las vistas los traducen a respuestas HTTP) ----------------------


class InvalidCredentials(Exception):
    """Correo o contraseña incorrectos, o cuenta inactiva (FR_05)."""


class AccountLocked(Exception):
    """Cuenta bloqueada temporalmente por intentos fallidos (BR_05)."""

    def __init__(self, locked_until: datetime):
        super().__init__(locked_until)
        self.locked_until = locked_until


class SessionEnded(Exception):
    """La sesión terminó por logout, por inactividad (BR_06) o el token no es válido."""


# --- Usuarios y roles ------------------------------------------------------------------


@transaction.atomic
def create_user(
    *,
    email: str,
    password: str | None,
    first_name: str,
    last_name: str,
    roles: Iterable[str] = (),
    **extra,
) -> User:
    """Crea un usuario y le asigna uno o varios roles (BR_01)."""
    user = User.objects.create_user(
        email=email, password=password, first_name=first_name, last_name=last_name, **extra
    )
    set_roles(user, roles)
    return user


@transaction.atomic
def set_roles(user: User, role_names: Iterable[str]) -> User:
    """Reemplaza los roles del usuario por los indicados."""
    names = set(role_names)
    roles = list(Role.objects.filter(role_name__in=names))
    missing = names - {r.role_name for r in roles}
    if missing:
        raise ValueError(f"Roles inexistentes: {', '.join(sorted(missing))}")
    user.roles.set(roles)
    return user


# --- Login y bloqueo (FR_03, FR_04, FR_05, BR_05) --------------------------------------


@dataclass
class LoginResult:
    user: User
    access: str
    refresh: str


def login(*, email: str, password: str) -> LoginResult:
    """Valida las credenciales, aplica el bloqueo por intentos y abre una sesión."""
    now = timezone.now()
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email__iexact=email.strip()).first()
        if user is None:
            # Mismo costo que un intento real, para no revelar qué correos existen.
            User().set_password(password)
            error = InvalidCredentials()
        elif user.is_locked(now):
            error = AccountLocked(user.locked_until)
        elif not user.check_password(password):
            _register_failed_attempt(user, now)
            error = (
                AccountLocked(user.locked_until) if user.is_locked(now) else InvalidCredentials()
            )
        elif not user.is_active:
            error = InvalidCredentials()
        else:
            error = None
            user.failed_login_attempts = 0
            user.locked_until = None
            user.last_login = now
            user.save(update_fields=["failed_login_attempts", "locked_until", "last_login"])
            session = UserSession.objects.create(user=user, created_at=now, last_activity=now)
    # Se lanza fuera de la transacción para que el intento fallido quede guardado.
    if error is not None:
        raise error

    refresh = RefreshToken.for_user(user)
    refresh[SESSION_CLAIM] = str(session.id)
    return LoginResult(user=user, access=str(refresh.access_token), refresh=str(refresh))


def _register_failed_attempt(user: User, now: datetime) -> None:
    user.failed_login_attempts += 1
    if user.failed_login_attempts >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
        user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
        user.failed_login_attempts = 0
    user.save(update_fields=["failed_login_attempts", "locked_until"])


# --- Sesión e inactividad (FR_11, BR_06) -----------------------------------------------


def touch_session(session_id, user: User) -> UserSession:
    """Comprueba que la sesión siga activa y registra actividad.

    Si pasaron más de ``SESSION_INACTIVITY_MINUTES`` sin actividad, la cierra.
    """
    now = timezone.now()
    session = UserSession.objects.filter(pk=session_id, user=user).first()
    if session is None or not session.is_active:
        raise SessionEnded
    limit = timedelta(minutes=settings.SESSION_INACTIVITY_MINUTES)
    if now - session.last_activity > limit:
        _end(session, "inactivity", now)
        raise SessionEnded
    UserSession.objects.filter(pk=session.pk).update(last_activity=now)
    session.last_activity = now
    return session


def refresh_session(refresh_token: str) -> tuple[str, str]:
    """Entrega un access token nuevo (y rota el refresh) si la sesión sigue activa."""
    try:
        refresh = RefreshToken(refresh_token)
    except TokenError as exc:
        raise SessionEnded from exc
    user = User.objects.filter(pk=refresh.get("user_id"), is_active=True).first()
    if user is None:
        raise SessionEnded
    touch_session(refresh.get(SESSION_CLAIM), user)

    refresh.blacklist()
    refresh.set_jti()
    refresh.set_exp()
    refresh.set_iat()
    refresh.outstand()
    return str(refresh.access_token), str(refresh)


# --- Logout (FR_10) --------------------------------------------------------------------


def logout(*, user: User, session_id, refresh_token: str | None = None) -> None:
    """Cierra la sesión actual. Desde ese momento ningún token de esa sesión sirve."""
    UserSession.objects.filter(pk=session_id, user=user, ended_at__isnull=True).update(
        ended_at=timezone.now(), end_reason="logout"
    )
    if refresh_token:
        try:
            refresh = RefreshToken(refresh_token)
        except TokenError:
            return  # Ya vencido o ya en la lista negra: la sesión igual quedó cerrada.
        if str(refresh.get("user_id")) == str(user.pk):
            refresh.blacklist()


def _end(session: UserSession, reason: str, now: datetime) -> None:
    session.ended_at = now
    session.end_reason = reason
    session.save(update_fields=["ended_at", "end_reason"])
