"""Usuarios, roles y la tabla intermedia user_role (modelo relacional del Workshop 2).

Un usuario puede tener varios roles (BR_01). Los permisos se resuelven por rol (RBAC).
"""

import uuid

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.utils import timezone

from .managers import UserManager


class RoleName(models.TextChoices):
    ADMINISTRATOR = "ADMINISTRATOR", "Administrador"
    VETERINARIAN = "VETERINARIAN", "Veterinario"
    RECEPTIONIST = "RECEPTIONIST", "Recepcionista"
    ASSISTANT = "ASSISTANT", "Asistente veterinario"
    OWNER = "OWNER", "Propietario"


class Role(models.Model):
    id = models.AutoField(primary_key=True, db_column="role_id")
    role_name = models.CharField(max_length=20, choices=RoleName.choices, unique=True)
    description = models.CharField(max_length=255, blank=True)
    permissions = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "role"
        ordering = ["id"]
        verbose_name = "rol"
        verbose_name_plural = "roles"

    def __str__(self) -> str:
        return self.get_role_name_display()


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, db_column="user_id")
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    email = models.EmailField(max_length=255, unique=True)
    password = models.CharField(max_length=255, db_column="password_hash")
    phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text="Acceso al panel /admin de Django.")
    failed_login_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    # Fecha en que aceptó la política de tratamiento de datos (Ley 1581 de 2012).
    terms_accepted_at = models.DateTimeField(null=True, blank=True)

    roles = models.ManyToManyField(Role, through="UserRole", related_name="users", blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        db_table = "user"
        ordering = ["last_name", "first_name"]
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    def __str__(self) -> str:
        return f"{self.get_full_name()} <{self.email}>"

    def get_full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self) -> str:
        return self.first_name

    @property
    def role_names(self) -> set[str]:
        return set(self.roles.values_list("role_name", flat=True))

    def has_role(self, *names: str) -> bool:
        """True si el usuario tiene al menos uno de los roles indicados."""
        return self.roles.filter(role_name__in=names).exists()

    def is_locked(self, now=None) -> bool:
        now = now or timezone.now()
        return self.locked_until is not None and self.locked_until > now


class UserRole(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, db_column="user_id")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, db_column="role_id")

    class Meta:
        db_table = "user_role"
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="unique_user_role"),
        ]
        verbose_name = "rol de usuario"
        verbose_name_plural = "roles de usuario"

    def __str__(self) -> str:
        return f"{self.user.email} → {self.role}"


class UserSession(models.Model):
    """Sesión iniciada con login. Permite cerrarla por logout o por inactividad (BR_06).

    Los tokens JWT llevan el ``session_id``; si la sesión terminó, el token deja de servir
    aunque su firma siga vigente.
    """

    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="session_id"
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="sessions", db_column="user_id"
    )
    created_at = models.DateTimeField(default=timezone.now)
    last_activity = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=20, blank=True)
    # Roles vigentes en esta sesión. Un cambio de roles aplica desde el siguiente login (BR_04).
    roles = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "user_session"
        ordering = ["-created_at"]
        verbose_name = "sesión"
        verbose_name_plural = "sesiones"

    def __str__(self) -> str:
        return f"{self.user.email} · {self.created_at:%Y-%m-%d %H:%M}"

    @property
    def is_active(self) -> bool:
        return self.ended_at is None
