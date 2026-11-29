"""Permisos RBAC reutilizables para las vistas de DRF (T06).

Regla: se concede acceso si CUALQUIERA de los roles del usuario está permitido (BR_01).
Un usuario sin sesión, inactivo o sin roles permitidos recibe 401/403 (NFR_04).

Dos formas de uso:

1. Mismos roles para toda la vista::

    permission_classes = [HasRole(RoleName.VETERINARIAN, RoleName.ADMINISTRATOR)]

2. Roles distintos por acción de un ViewSet (o por método HTTP en una APIView)::

    permission_classes = [RoleActionPermission]
    role_permissions = {
        "list": [RoleName.RECEPTIONIST, RoleName.VETERINARIAN],
        "create": [RoleName.RECEPTIONIST],
        "*": [RoleName.ADMINISTRATOR],  # opcional: roles permitidos en cualquier acción
    }

Una acción que no aparece en ``role_permissions`` queda denegada (salvo los roles de "*").
"""

from collections.abc import Iterable

from rest_framework.permissions import BasePermission

ANY_ACTION = "*"


def get_role_names(request) -> frozenset[str]:
    """Roles del usuario de la petición. Se calculan una sola vez por petición.

    Con login JWT se usan los roles guardados en la sesión al iniciarla, así un cambio de
    roles aplica desde el siguiente login (BR_04). Sin sesión, se leen de la base de datos.
    """
    cached = getattr(request, "_rbac_role_names", None)
    if cached is not None:
        return cached
    user = request.user
    session_roles = getattr(request, "session_roles", None)
    if not (user and user.is_authenticated and user.is_active):
        names = frozenset()
    elif session_roles is not None:
        names = frozenset(session_roles)
    else:
        names = frozenset(user.roles.values_list("role_name", flat=True))
    request._rbac_role_names = names
    return names


def has_any_role(request, allowed: Iterable[str]) -> bool:
    """True si al menos uno de los roles del usuario está en ``allowed``."""
    return not get_role_names(request).isdisjoint(allowed)


class _HasRolePermission(BasePermission):
    allowed_roles: frozenset[str] = frozenset()
    message = "No tienes un rol con permiso para esta acción."

    def has_permission(self, request, view) -> bool:
        return has_any_role(request, self.allowed_roles)


def HasRole(*roles: str) -> type[BasePermission]:  # Nombre en mayúscula: se usa como una clase.
    """Crea una clase de permiso que permite el acceso a los roles indicados."""
    if not roles:
        raise ValueError("HasRole necesita al menos un rol.")
    return type(
        f"HasRole_{'_'.join(sorted(roles))}",
        (_HasRolePermission,),
        {"allowed_roles": frozenset(roles)},
    )


class RoleActionPermission(BasePermission):
    """Lee ``role_permissions`` de la vista y decide según la acción actual."""

    message = "No tienes un rol con permiso para esta acción."

    def has_permission(self, request, view) -> bool:
        mapping = getattr(view, "role_permissions", None)
        if mapping is None:
            raise AttributeError(
                f"{type(view).__name__} usa RoleActionPermission pero no define role_permissions."
            )
        action = getattr(view, "action", None) or request.method.lower()
        allowed = set(mapping.get(action, ())) | set(mapping.get(ANY_ACTION, ()))
        return has_any_role(request, allowed)
