"""Lógica de negocio de cuentas. Las vistas (T14, T16, T15) deben usar estas funciones."""

from collections.abc import Iterable

from django.db import transaction

from .models import Role, User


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
