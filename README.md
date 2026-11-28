# VetCare Platform

<p align="center">
  <img src="assets/logo.png" alt="VetCare logo" width="200">
</p>
Centralized web platform for veterinary clinics: client and patient records, appointments, hospitalization and pharmacy inventory with role-based access.

## Modules

1. **Authentication & Access Control (RBAC):** registration, login, password recovery and permissions per role (Veterinarian, Receptionist, Administrator, Veterinary Assistant, Owner).
2. **Patient & Client Management:** owner and pet records, species-specific clinical records, vaccinations and prescriptions.
3. **Space & Appointment Management:** online booking, room and doctor scheduling, hospitalization map and reminders.
4. **Pharmacy & Inventory Management:** stock by batch, automatic deduction, low-stock and expiration alerts, and suppliers.

## Team

| Name | Email |
|---|---|
| Carlos Daniel Albarracin Cruz | caalbarracin@unal.edu.co |
| Gabriel Cuéllar Garzón | gacuellar@unal.edu.co |
| David Nickolai Parra Ariza | dparraar@unal.edu.co |
| Nicolás Aguirre Velásquez | niaguirrev@unal.edu.co |

## Repository structure
```
vetcare-platform/
├── Workshops/
│   ├── Workshop-1/        Requirements, user stories and story map
│   └── Workshop-2/        Architecture and system design
├── backend/               Django 5 + Django REST Framework API
│   ├── config/            Settings per environment (base, dev, test, prod) and root URLs
│   └── apps/
│       ├── common/        Shared utilities and /api/health/
│       ├── accounts/      Users, roles (RBAC) and user_role
│       ├── clients/       Owners and pets
│       ├── clinical/      Consultation records and audit log
│       ├── scheduling/    Rooms, schedules and appointments
│       └── inventory/     Items, suppliers, batches and stock alerts
├── frontend/              React + TypeScript (Vite)
├── docker-compose.yml     PostgreSQL + API + web for local development
└── .env.example           Environment variables template
```

Each backend app follows the same layers: `views.py` (endpoints) → `serializers.py` (input/output DTOs) → `services.py` (business logic) → `models.py`. Views must not contain business logic; put it in `services.py`.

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

## Getting started

### With Docker (recommended)

```bash
cp .env.example .env
docker compose up --build
docker compose exec api python manage.py createsuperuser
```

- Frontend: http://localhost:5173
- API health check: http://localhost:8000/api/health/
- Django admin: http://localhost:8000/admin/

### Without Docker

Requires Python 3.12+, Node 22+ and a local PostgreSQL 16 with the credentials from `.env.example`.

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver

# Frontend (another terminal)
cd frontend
npm install
npm run dev
```

### Tests and lint

```bash
cd backend && pytest && ruff check .
cd frontend && npm run lint && npm run build
```

## Documentation

| Deliverable | Location |
|---|---|
| Workshop 1: Requirements Analysis and User Stories | [Workshops/Workshop-1/](Workshops/Workshop-1/README.md) |
| Workshop 2: Architecture and System Design | [Workshops/Workshop-2/](Workshops/Workshop-2/README.md) |
