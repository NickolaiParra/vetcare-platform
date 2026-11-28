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

## Authentication and sessions

The API uses JWT (`djangorestframework-simplejwt`). Every token belongs to a server-side session (`user_session` table), so a session can be closed before its tokens expire.

| Endpoint | Body | Response |
|---|---|---|
| `POST /api/accounts/login/` | `{"email", "password"}` | `200 {"access", "refresh", "user"}` · `401` wrong credentials · `423` account locked |
| `POST /api/accounts/token/refresh/` | `{"refresh"}` | `200 {"access", "refresh"}` (the old refresh token stops working) · `401` session ended |
| `POST /api/accounts/logout/` | `{"refresh"}` (optional) | `204`; every token of that session stops working |
| `GET /api/accounts/me/` | | Current user and roles |

Send the access token on every request as `Authorization: Bearer <access>`. When a request returns `401`, call the refresh endpoint once; if that also returns `401`, send the user back to the login page.

Rules (values in `config/settings/base.py`):

- Access token: 5 minutes. Refresh token: 8 hours, rotated on every refresh.
- 5 consecutive failed logins lock the account for 15 minutes (`LOGIN_MAX_FAILED_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES`).
- A session with no requests for 10 minutes ends and needs a new login (`SESSION_INACTIVITY_MINUTES`).
- Passwords are stored with Argon2.

Login, refresh and logout logic lives in `apps/accounts/services.py`; the session check runs in `apps/accounts/authentication.py` on every authenticated request.
