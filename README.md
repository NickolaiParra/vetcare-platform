# VetCare Platform

<p align="center">
  <img src="assets/logo.png" alt="VetCare logo" width="200">
</p>

[![CI](https://github.com/NickolaiParra/vetcare-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/NickolaiParra/vetcare-platform/actions/workflows/ci.yml)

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
│       ├── inventory/     Items, suppliers, batches and stock alerts
│       └── hospitalization/ Cages, admissions, rounds and status changes
├── frontend/              React + TypeScript (Vite)
│   └── src/
│       ├── app/           Router, screens per role and route guards
│       ├── auth/          Session store, login/logout and roles
│       ├── api/           HTTP client (JWT and token refresh) and calls per module
│       ├── components/    Shared UI components (buttons, forms, tables, alerts)
│       ├── layouts/       Staff layout (side menu) and owner portal (top menu)
│       ├── features/      Screens of each module
│       └── pages/         Home, error and placeholder pages
├── docs/                  Developer guide (conventions, permissions, authentication, frontend)
├── docker-compose.yml     PostgreSQL + API + web for local development
└── .env.example           Environment variables template
```

Each backend app follows the same layers: `views.py` (endpoints) → `serializers.py` (input/output DTOs) → `services.py` (business logic) → `models.py`.

## Getting started

### With Docker (recommended)

```bash
cp .env.example .env
docker compose up --build
docker compose exec api python manage.py createsuperuser
docker compose exec api python manage.py seed_demo   # optional: demo data
```

- Frontend: http://localhost:5173
- API health check: http://localhost:8000/api/health/
- API documentation (Swagger UI): http://localhost:8000/api/docs/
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
| Developer guide: code conventions and role-based permissions | [docs/development-guide.md](docs/development-guide.md) |
| Contribution rules: branches, commits, pull requests and review | [CONTRIBUTING.md](CONTRIBUTING.md) |
