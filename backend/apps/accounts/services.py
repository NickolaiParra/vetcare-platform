"""Lógica de negocio de cuentas: usuarios, roles, login, sesiones y logout."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Role, RoleName, User, UserSession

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
            session = UserSession.objects.create(
                user=user,
                created_at=now,
                last_activity=now,
                roles=sorted(user.role_names),
            )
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


# --- Gestión del personal (FR_12–FR_15, BR_02–BR_04) ---------------------------------

STAFF_ROLES = frozenset(
    {RoleName.ADMINISTRATOR, RoleName.VETERINARIAN, RoleName.RECEPTIONIST, RoleName.ASSISTANT}
)


class BusinessRuleError(Exception):
    """Una regla de negocio impide la operación. El mensaje se muestra al usuario."""


def staff_queryset():
    """Cuentas del personal: usuarios con al menos un rol distinto de propietario."""
    return (
        User.objects.filter(roles__role_name__in=STAFF_ROLES)
        .distinct()
        .prefetch_related("roles")
        .order_by("last_name", "first_name")
    )


def _check_roles(role_names: Iterable[str]) -> set[str]:
    names = set(role_names)
    if not names & STAFF_ROLES:
        raise BusinessRuleError("Una cuenta del personal necesita al menos un rol de la clínica.")
    return names


def _other_active_admins(user: User) -> bool:
    return (
        User.objects.filter(is_active=True, roles__role_name=RoleName.ADMINISTRATOR)
        .exclude(pk=user.pk)
        .exists()
    )


@transaction.atomic
def create_staff(
    *,
    email: str,
    password: str,
    first_name: str,
    last_name: str,
    roles: Iterable[str],
    phone: str = "",
) -> User:
    """Crea una cuenta del personal con uno o varios roles (FR_12, BR_01)."""
    names = _check_roles(roles)
    if User.objects.filter(email__iexact=email.strip()).exists():
        raise BusinessRuleError("Ya existe una cuenta con ese correo.")
    return create_user(
        email=email.strip(),
        password=password,
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        roles=names,
    )


@transaction.atomic
def update_staff(user: User, *, acting_user: User, **data) -> User:
    """Edita datos y roles de una cuenta del personal (FR_13).

    Los roles nuevos rigen desde el siguiente login del usuario (BR_04, FR_15).
    """
    roles = data.pop("roles", None)
    password = data.pop("password", None)
    email = data.pop("email", None)

    if email is not None:
        email = email.strip()
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise BusinessRuleError("Ya existe una cuenta con ese correo.")
        user.email = User.objects.normalize_email(email).lower()

    if roles is not None:
        names = _check_roles(roles)
        losing_admin = RoleName.ADMINISTRATOR in user.role_names and (
            RoleName.ADMINISTRATOR not in names
        )
        if losing_admin and user.pk == acting_user.pk:
            raise BusinessRuleError("No puedes quitarte a ti mismo el rol de administrador.")
        if losing_admin and user.is_active and not _other_active_admins(user):
            raise BusinessRuleError("La clínica debe tener al menos un administrador activo.")
        set_roles(user, names)

    for field in ("first_name", "last_name", "phone"):
        if field in data:
            setattr(user, field, data[field])
    if password:
        user.set_password(password)
    user.save()
    return user


@transaction.atomic
def set_staff_active(user: User, *, active: bool, acting_user: User) -> User:
    """Activa o desactiva una cuenta. Desactivada, no puede iniciar sesión (FR_14, BR_03)."""
    if not active:
        if user.pk == acting_user.pk:
            raise BusinessRuleError("No puedes desactivar tu propia cuenta.")
        if RoleName.ADMINISTRATOR in user.role_names and not _other_active_admins(user):
            raise BusinessRuleError("La clínica debe tener al menos un administrador activo.")
    return _set_user_active(user, active)


def _set_user_active(user: User, active: bool) -> User:
    """Activa o desactiva una cuenta. Al desactivarla cierra sus sesiones abiertas."""
    if not active:
        # Los tokens que tenga dejan de servir de inmediato.
        UserSession.objects.filter(user=user, ended_at__isnull=True).update(
            ended_at=timezone.now(), end_reason="deactivated"
        )
    user.is_active = active
    if active:
        user.failed_login_attempts = 0
        user.locked_until = None
    user.save(update_fields=["is_active", "failed_login_attempts", "locked_until"])
    return user


# --- Cuentas de propietarios: autorregistro e invitación (FR_01, FR_02, FR_17) ----------

INVITATION_SALT = "accounts.owner-invitation"


def _owner_model():
    # Import diferido: clients depende del modelo de usuario de esta app.
    from apps.clients.models import Owner

    return Owner


@transaction.atomic
def register_owner(
    *,
    email: str,
    password: str,
    first_name: str,
    last_name: str,
    national_id: str,
    phone: str = "",
    preferred_contact_channel: str | None = None,
    accept_terms: bool = False,
) -> LoginResult:
    """Autorregistro de un propietario: crea su cuenta y su ficha, y abre la sesión.

    Si la clínica ya registró a esa persona (misma cédula y mismo correo, sin cuenta), se
    vincula esa ficha en lugar de crear otra.
    """
    _require_terms(accept_terms)
    Owner = _owner_model()
    email = User.objects.normalize_email(email.strip()).lower()
    national_id = national_id.strip()
    if User.objects.filter(email__iexact=email).exists():
        raise BusinessRuleError("Ya existe una cuenta con ese correo. Inicia sesión.")

    owner = Owner.objects.select_for_update().filter(national_id=national_id).first()
    if owner is not None and (owner.user_id or owner.email.lower() != email):
        raise BusinessRuleError(
            "Ya hay un propietario registrado con esa cédula. "
            "Pide a la clínica que te envíe la invitación para activar tu cuenta."
        )
    # El correo no puede quedar en dos fichas: la clínica ya te registró con otra cédula.
    if Owner.objects.filter(email__iexact=email).exclude(national_id=national_id).exists():
        raise BusinessRuleError(
            "Ya hay un propietario registrado con ese correo. "
            "Pide a la clínica que te envíe la invitación para activar tu cuenta."
        )

    user = create_user(
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        roles=[RoleName.OWNER],
        terms_accepted_at=timezone.now(),
    )
    if owner is None:
        owner = Owner(national_id=national_id, email=email)
    owner.user = user
    owner.first_name, owner.last_name = first_name, last_name
    owner.phone = phone or owner.phone
    if preferred_contact_channel:
        owner.preferred_contact_channel = preferred_contact_channel
    owner.save()
    return login(email=email, password=password)


def _require_terms(accept_terms: bool) -> None:
    """La cuenta del portal exige aceptar el tratamiento de datos (Ley 1581 de 2012)."""
    if not accept_terms:
        raise BusinessRuleError(
            "Debes aceptar la política de tratamiento de datos y los términos de uso."
        )


def make_invitation_token(owner) -> str:
    """Token firmado con el id del propietario. Vence según OWNER_INVITATION_HOURS."""
    return signing.dumps(str(owner.pk), salt=INVITATION_SALT)


def invitation_link(owner) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/activar/{make_invitation_token(owner)}"


def send_owner_invitation(owner) -> str:
    """Envía al propietario el enlace para activar su cuenta del portal (FR_17)."""
    if owner.user_id:
        raise BusinessRuleError("Este propietario ya tiene una cuenta activa.")
    if not owner.email:
        raise BusinessRuleError("El propietario no tiene correo registrado.")
    if User.objects.filter(email__iexact=owner.email).exists():
        raise BusinessRuleError("Ya existe una cuenta con el correo de este propietario.")
    link = invitation_link(owner)
    hours = settings.OWNER_INVITATION_HOURS
    send_mail(
        subject="Activa tu cuenta del portal de VetCare",
        message=(
            f"Hola, {owner.first_name}:\n\n"
            "La clínica te invita a usar el portal de VetCare, donde podrás ver la "
            "información de tus mascotas y solicitar citas.\n\n"
            f"Activa tu cuenta y elige tu contraseña en este enlace (vence en {hours} horas):\n"
            f"{link}\n\n"
            "Si no esperabas este correo, puedes ignorarlo."
        ),
        from_email=None,
        recipient_list=[owner.email],
    )
    return link


def get_invited_owner(token: str):
    """Propietario de una invitación vigente y aún sin usar."""
    Owner = _owner_model()
    try:
        owner_id = signing.loads(
            token, salt=INVITATION_SALT, max_age=settings.OWNER_INVITATION_HOURS * 3600
        )
    except signing.SignatureExpired as exc:
        raise BusinessRuleError("La invitación venció. Pide a la clínica una nueva.") from exc
    except signing.BadSignature as exc:
        raise BusinessRuleError("El enlace de invitación no es válido.") from exc
    owner = Owner.objects.filter(pk=owner_id).first()
    if owner is None or not owner.email:
        raise BusinessRuleError("El enlace de invitación no es válido.")
    if owner.user_id:
        raise BusinessRuleError("Esta invitación ya se usó. Inicia sesión con tu correo.")
    return owner


@transaction.atomic
def activate_invitation(*, token: str, password: str, accept_terms: bool = False) -> LoginResult:
    """Crea la cuenta del propietario invitado con la contraseña que elige (FR_02)."""
    _require_terms(accept_terms)
    Owner = _owner_model()
    owner = get_invited_owner(token)
    owner = Owner.objects.select_for_update().get(pk=owner.pk)
    if owner.user_id:
        raise BusinessRuleError("Esta invitación ya se usó. Inicia sesión con tu correo.")
    if User.objects.filter(email__iexact=owner.email).exists():
        raise BusinessRuleError("Ya existe una cuenta con ese correo. Inicia sesión.")
    user = create_user(
        email=owner.email,
        password=password,
        first_name=owner.first_name,
        last_name=owner.last_name,
        phone=owner.phone,
        roles=[RoleName.OWNER],
        terms_accepted_at=timezone.now(),
    )
    owner.user = user
    owner.save(update_fields=["user"])
    return login(email=user.email, password=password)


@transaction.atomic
def set_owner_portal_access(owner, *, active: bool) -> User:
    """Activa o desactiva la cuenta del portal de un propietario.

    Desactivada, no puede iniciar sesión y se cierran sus sesiones. La ficha, sus mascotas y
    su historia clínica se conservan.
    """
    user = owner.user
    if user is None:
        raise BusinessRuleError("Este propietario todavía no tiene cuenta en el portal.")
    if user.role_names & STAFF_ROLES:
        raise BusinessRuleError(
            "Esta cuenta también pertenece al personal de la clínica. "
            "Gestiónala desde Personal y roles."
        )
    return _set_user_active(user, active)
