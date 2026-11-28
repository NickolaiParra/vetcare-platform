# Developer guide

Conventions every VetCare contributor follows when adding code. For setup and how to run the project, see the [README](../README.md).

## Backend layers

Each app in `backend/apps/` follows the same layers:

| Layer | File | Responsibility |
|---|---|---|
| Endpoints | `views.py` + `urls.py` | Receive the request, validate input with a serializer, call a service, return the response. |
| DTOs | `serializers.py` | Translate between JSON and models (input and output). |
| Business logic | `services.py` | Business rules and transactions. |
| Data | `models.py` | Tables and relations (Django ORM). |

Views must not contain business logic; put it in `services.py`.

## Role-based permissions (RBAC)

Every endpoint must declare which roles can use it, with the classes in `backend/apps/accounts/permissions.py`. Access is granted if **any** of the user's roles is allowed. Anonymous users, inactive users and users without an allowed role get 401/403.

Same roles for the whole view:

```python
from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole

class InventoryItemViewSet(viewsets.ModelViewSet):
    permission_classes = [HasRole(RoleName.ADMINISTRATOR)]
```

Different roles per action (ViewSet) or per HTTP method (`APIView`, keys `get`, `post`, ...):

```python
from apps.accounts.permissions import RoleActionPermission

class PetViewSet(viewsets.ModelViewSet):
    permission_classes = [RoleActionPermission]
    role_permissions = {
        "list": [RoleName.RECEPTIONIST, RoleName.VETERINARIAN],
        "retrieve": [RoleName.RECEPTIONIST, RoleName.VETERINARIAN, RoleName.OWNER],
        "create": [RoleName.RECEPTIONIST],
        "*": [RoleName.ADMINISTRATOR],  # optional: allowed in every action
    }
```

An action missing from `role_permissions` is denied (except for the `"*"` roles), so new endpoints are closed by default. Rules that depend on the object (for example, an owner can only see their own pets) go in `get_queryset()` or in the service, not here. Inside services or views, `has_any_role(request, [...])` gives the same check.
