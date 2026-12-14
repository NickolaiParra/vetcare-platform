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

## API documentation (OpenAPI)

The API documents itself with `drf-spectacular`:

- Swagger UI: http://localhost:8000/api/docs/ (try endpoints from the browser)
- ReDoc: http://localhost:8000/api/redoc/
- OpenAPI schema (YAML): http://localhost:8000/api/schema/

To call protected endpoints in Swagger UI, run `POST /api/accounts/login/`, copy `access` and paste it in **Authorize**.

ViewSets with a `serializer_class` are documented automatically. Function views (`@api_view`) need `@extend_schema(request=..., responses=...)`. The test `apps/common/test_openapi.py` fails if any endpoint produces a warning, so CI catches undocumented endpoints.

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

## Staff accounts and roles

Only users with the Administrator role can use these endpoints (`/api/accounts/staff/`). Accounts are never deleted; they are deactivated so their history is kept.

| Endpoint | Body | Notes |
|---|---|---|
| `GET /api/accounts/staff/` | | Paginated list. Filters: `?search=` (name or email), `?role=`, `?is_active=true\|false` |
| `POST /api/accounts/staff/` | `{"first_name", "last_name", "email", "phone", "roles", "password"}` | `roles` is a list and needs at least one clinic role |
| `PATCH /api/accounts/staff/<id>/` | Any of the fields above | An empty or missing `password` keeps the current one |
| `POST /api/accounts/staff/<id>/deactivate/` | | The user can no longer log in and their open sessions end |
| `POST /api/accounts/staff/<id>/activate/` | | |

Rules:

- Role changes apply from the user's next login: each session keeps the roles it started with (stored in `user_session.roles`).
- An administrator cannot deactivate their own account or remove their own Administrator role, and the clinic always keeps at least one active administrator.

## Owner portal accounts

Pet owners get their portal account in one of two ways. Both create the user with the Owner role, link it to the `owner` record and return the same body as the login (the session starts right away).

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `POST /api/accounts/register/` | Anyone | `{"first_name", "last_name", "national_id", "email", "phone", "preferred_contact_channel", "password", "accept_terms"}` | Self-registration. If the clinic already registered that `national_id` with the same email and no account, that record is linked instead of creating a new one |
| `POST /api/accounts/owners/<owner_id>/invite/` | Receptionist, Administrator | | Emails the owner a link `FRONTEND_URL/activar/<token>` |
| `POST /api/accounts/owners/<owner_id>/deactivate/` and `.../activate/` | Receptionist, Administrator | | Blocks or restores the owner's portal login (open sessions end); the owner record and pets are kept. Accounts that also have a staff role are managed in Staff accounts |
| `GET /api/accounts/invitations/<token>/` | Anyone | | Name and email of a valid invitation |
| `POST /api/accounts/invitations/<token>/activate/` | Anyone | `{"password", "accept_terms"}` | Creates the account with the email the clinic registered |

Rules:

- The invitation token is signed (no table), expires after `OWNER_INVITATION_HOURS` (72) and works once: after activation the owner already has an account.
- In development emails are printed to the console: `docker compose logs api`. To send an invitation without the receptionist screen: `docker compose exec api python manage.py invite_owner <national_id>`.
- `FRONTEND_URL` (in `.env`) is the base of the links sent by email.
- Both require `accept_terms: true` (personal data policy, Colombian Law 1581 of 2012); the acceptance date is stored in `user.terms_accepted_at`. The policy text lives in `frontend/src/components/PrivacyPolicy.tsx`.

## Owners and pets

Reception registers owners and their pets (US_RECEPTIONIST_01), and any staff member can search them (US_RECEPTIONIST_03). Registering an owner does not create a portal account; to give them one, send the invitation described above.

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `GET /api/clients/owners/?search=` | Any staff role | | Paginated owners with their pets, sorted by last name. See [Search](#search) |
| `POST /api/clients/owners/` | Receptionist, Administrator | `{"national_id", "first_name", "last_name", "email", "phone", "address", "preferred_contact_channel", "pets": [...]}` | `pets` is optional; each item has the pet fields below. Everything is saved together: if one pet is invalid, nothing is saved |
| `GET /api/clients/owners/<id>/` | Any staff role | | Owner with their pets |
| `POST /api/clients/owners/<id>/pets/` | Receptionist, Administrator | `{"species", "name", "breed", "date_of_birth", "gender", "current_weight", "allergies"}` | Links a new pet to an existing owner. `species` is the id from the species list |
| `GET /api/clients/species/` | Any staff role | | Species the clinic treats (not paginated) |
| `GET /api/clients/owners/me/` | Pet Owner | | The owner's own record with their pets, for the portal (e.g. choosing the pet when requesting an appointment, FR_30, US_OWNER_01). `404` if the account has no linked owner record; staff get `403` — they use the search above |

Rules:

- `national_id` is unique: a second owner with the same one gets `400` with `code: "business_rule"`.
- `preferred_contact_channel` is `EMAIL` (default), `SMS` or `WHATSAPP`. `EMAIL` needs an email; `SMS` and `WHATSAPP` need a phone.
- A pet's `date_of_birth` cannot be in the future and its `current_weight` must be greater than zero.
- The species (Perro, Gato, Ave, Conejo, Hámster, Reptil) are created by the migration `clients/0002_seed_species.py`. Tests use them with `Species.objects.get(species_name="Perro")` instead of creating them.

### Search

`search` matches the owner's first name, last name, national ID or the name of any of their pets, ignoring case and accents and matching partial text: `gomez` finds Gómez and `7986` finds `79865432`. With several words, every word must match one of those fields: `laura gomez` finds Laura Gómez and `laura max` finds the Laura who owns Max. Without `search` it lists every owner.

How it works:

- The lookup `field__search="text"` (`apps/clients/lookups.py`) compares `unaccent_upper(field)` with `unaccent_upper(text)`. Use it for any new search that must ignore accents; `__icontains` does not, and does not use these indexes.
- `unaccent_upper` is a PostgreSQL function created by migration `clients/0004_search_without_accents.py`, together with the `pg_trgm` and `unaccent` extensions. It removes accents with `unaccent` and converts to uppercase.
- The GIN trigram indexes are on `unaccent_upper(field)`, the same expression the lookup uses, so PostgreSQL uses them. Their SQL is written by hand in the migrations because Django generates the wrong parentheses for an `OpClass` around an expression.
- `search_owners()` joins the owner and pet matches with `UNION` so PostgreSQL can use the indexes of both tables.

With 50,000 owners and 75,000 pets a search takes under 350 ms (NFR_08 asks for less than 2 s). `test_search.py` checks with `EXPLAIN` that the indexes are used.

## Clinical records

The veterinarian records each consultation in a form whose extra fields depend on the patient's species (US_VET_01). Clinical entries are never edited or deleted: a correction creates a new version that points to the previous one (BR_11).

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `GET /api/clinical/consultation-form/?pet=<id>` | Veterinarian, Assistant | | Extra fields of the pet's species and normal ranges of its vital signs. Build the form from this |
| `POST /api/clinical/consultations/` | Veterinarian | `{"pet", "reason_for_visit", "consultation_date", "weight", "temperature", "heart_rate", "respiratory_rate", "diagnosis", "treatment", "evolution_notes", "surgical_history", "species_details"}` | Only `pet` and `reason_for_visit` are required. Creates version 1, signed by the veterinarian who sends it |
| `POST /api/clinical/consultations/<id>/correct/` | Veterinarian | Any of the fields above except `pet` | Creates the next version. Fields not sent are copied from the corrected version |
| `GET /api/clinical/consultations/<id>/` | Veterinarian, Assistant | | One version with all its data and the list of `versions` of that consultation |
| `GET /api/clinical/pets/<id>/history/` | Veterinarian, Assistant | | Patient data, allergies, previous consultations (newest first, each one in its latest version) and `vaccinations` |
| `GET /api/clinical/my-pets/<id>/summary/` | Pet Owner | | Owner portal summary (US_OWNER_02): `patient`, `consultations` (latest versions; only date, veterinarian, reason, weight, diagnosis and treatment: vital signs and internal notes stay with the clinical staff), `vaccinations` (with `next_due_date`) and `hospitalization` (the stay in progress, or `null`). A pet of another owner answers `404`, like a missing one |

Rules:

- `species_details` only accepts the fields of the pet's species group (`DOG`, `CAT`, `EXOTIC`). The fields, their types and limits, and the normal vital sign ranges per species are defined in `apps/clinical/species_fields.py`. Change them there; the form endpoint and the validation read from it.
- Vital signs outside the normal range are saved and reported in `out_of_range`, for example `{"temperature": "HIGH"}`. Only impossible values are rejected (`VITAL_LIMITS`, e.g. a temperature of 80 °C).
- Only the latest version can be corrected. Correcting an older one gets `400` with `code: "business_rule"`. Each version is signed by the veterinarian who wrote it (`veterinarian`).
- There are no endpoints to edit or delete consultations, and the database protects corrected versions from deletion. In the Django admin consultations are read-only.
- Receptionists, administrators and owners cannot see clinical data. The owner's simplified summary (FR_22) is a separate endpoint.

### Prescriptions

The veterinarian prescribes medicines when opening a consultation, and what is handed over leaves the inventory in the same transaction (T40, US_VET_04, FR_28, FR_29, BR_15).

- `POST /api/clinical/consultations/` accepts `prescriptions`: a list of `{"item", "quantity", "dose", "frequency", "duration", "instructions"?}`. `item` must be an active `MEDICINE`; the same medicine cannot appear twice. `GET /api/inventory/stock/?item_type=MEDICINE` (Veterinarian, Assistant) lists the medicines with their usable units to choose from.
- Each line is a `Prescription` row tied to version 1 of the consultation and deducts `quantity` with `InventoryService.deduct` (origin `PRESCRIPTION`, reference `Consulta <id>`): earliest-expiring lot first, expired lots skipped. If any medicine is short, nothing is saved (`400 business_rule` with the units available).
- Prescriptions are never edited or deleted. `correct` does not accept them, and every version of a consultation shows the prescription of its version 1 (`services.attach_prescriptions`, `services.prescriptions_of`). The consultation detail, the patient history and the owner summary include `prescriptions`.

### Vaccinations

The veterinarian or the assistant records each vaccine applied to a pet with its lot and date; the system calculates the next dose and takes one dose from that lot (US_VET_03, FR_26, FR_27, BR_14).

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `GET /api/clinical/vaccines/` | Veterinarian, Assistant | | Active vaccines with the lots that can be applied today (with doses and not expired). Not paginated |
| `POST /api/clinical/pets/<id>/vaccinations/` | Veterinarian, Assistant | `{"batch", "administered_date", "notes"}` | `batch` is the lot id; it says which vaccine was applied. `administered_date` defaults to today |

Rules:

- A vaccine is an inventory item of type `VACCINE`. Everything is done in VetCare, without the Django admin (NFR_16):
  1. The administrator creates the item in *Farmacia e inventario* with type *Vacuna*; the form also asks for *Repetir cada (días)* and *Enfermedad que previene*.
  2. The administrator registers its purchase in *Recepción de compras*, which creates the lot.
  3. The veterinarian or the assistant applies it from the patient's history.
- The item API (`/api/inventory/items/`) accepts and returns `revaccination_interval_days` and `target_disease`. They are stored in the `vaccine` table (migration `inventory/0004_vaccine.py`), which is kept in sync when the item is saved: every vaccine item has its row, other types have none and ignore those fields. A vaccine that was already applied cannot change its type. Migration `inventory/0005_vaccine_rows_for_existing_items.py` adds the row to vaccine items created before.
- `next_due_date` is `administered_date` plus the interval; it is `null` for single-dose vaccines (empty interval).
- The vaccination and the dose taken from the lot are saved together: an expired lot, a lot without doses or a future date gets `400` and nothing is saved. The dose is taken with `InventoryService.deduct_from_batch`, which uses the lot the user chose (unlike `deduct`, which picks lots by expiration) and updates the low-stock alert like `deduct` does.
- Reminders for the next dose (FR_53) are not part of T39.

### Audit log

Every view or change of a clinical record is stored in `audit_log` with the user, the action and the time (NFR_20, BR_12). Each entry points to the exact version that was seen or written.

| Event | Action |
|---|---|
| `POST /api/clinical/consultations/` | `CREATE` on version 1 |
| `POST /api/clinical/consultations/<id>/correct/` | `CORRECT` on the new version |
| `GET /api/clinical/consultations/<id>/` | `VIEW` on that version |
| `GET /api/clinical/pets/<id>/history/` | One `VIEW` for each consultation in the response |
| `GET /api/clinical/my-pets/<id>/summary/` | One `VIEW` for each consultation in the response, by the owner |
| Opening a consultation in the Django admin | `VIEW` |

- `CREATE` and `CORRECT` are saved in the same transaction as the consultation: if the log cannot be written, the consultation is not saved either.
- Denied requests (`401`, `403`, `404`) and the form endpoint are not logged, because no clinical data is shown.
- New endpoints that show or change clinical records must call `services.log_access(user, records, action)`.
- The log is read-only, also in the Django admin (*Historia clínica → Bitácora de auditoría*).

## Pharmacy stock alerts

The Administrator dashboard uses `GET /api/inventory/dashboard/` (FR_57, FR_60, BR_30, BR_31). It returns open alert counts and their inventory item, available quantity, minimum threshold, supplier contact details, and—when applicable—the nearest expiring lot. Only Administrators can access it.

- A successful stock deduction creates one open `LOW_STOCK` alert per item when the remaining quantity is strictly below its minimum threshold. This applies to every item type. Replenishment resolves that alert once stock reaches the threshold again.
- Expiration alerts are created for medicine and vaccine batches with remaining stock whose expiration date is within the next **30 calendar days**. Already-expired batches with remaining stock are included. The dashboard does not schedule this work automatically; run `python manage.py generate_expiration_alerts` manually to create new alerts and resolve stale ones.
- Expired lots are never used or counted: `InventoryService.deduct`, `available_stock`, `InventoryItem.available_quantity`, the low-stock check and the dashboard's `available_quantity` only take lots whose `expiration_date` is today or later. `generate_expiration_alerts` also re-checks the low-stock alert of items that have expired lots. The dashboard splits its expiration count into `expired_count` (items with an expired lot that still has units) and `expiration_count` (items with a lot expiring within 30 days).
- Manual consumption (BR_29): `POST /api/inventory/consumptions/` `{"item", "quantity", "notes"?}` and `GET /api/inventory/consumptions/` (latest 50) for Veterinarians and Assistants record supplies or medicines used in care that are not in a prescription (origin `SUPPLY`, `notes` stored as the reference, up to 100 characters). Vaccines are rejected: they are deducted when the vaccination is registered. The response has one row per lot used. Screen: `/insumos`.
- Open alerts are unique per item and alert type. Resolved alerts remain in the database as history and are not included in dashboard counts.

## Veterinarian schedules and time off

The Administrator defines the weekly working hours and the time off of each veterinarian (FR_37, US_ADMIN_03); the Receptionist can read both (list and detail) to draw the daily agenda by veterinarian. The veterinarian list comes from `GET /api/accounts/staff/?role=VETERINARIAN`.

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `GET /api/scheduling/schedules/` | Administrator, Receptionist | | Paginated list. Filter: `?veterinarian=<id>` |
| `POST /api/scheduling/schedules/` | Administrator | `{"veterinarian", "day_of_week", "start_time", "end_time"}` | `day_of_week` is 0 (Monday) to 6 (Sunday); `end_time` must be after `start_time`; blocks of the same veterinarian on the same day cannot overlap (`400 business_rule`) |
| `GET /api/scheduling/schedules/<id>/` | Administrator, Receptionist | | |
| `PATCH /api/scheduling/schedules/<id>/` | Administrator | Any of the fields above | Same overlap rule as POST |
| `DELETE /api/scheduling/schedules/<id>/` | Administrator | | `204` |
| `GET /api/scheduling/time-off/` | Administrator, Receptionist | | Paginated list. Filter: `?veterinarian=<id>` |
| `POST /api/scheduling/time-off/` | Administrator | `{"veterinarian", "start_at", "end_at", "reason"}` | `end_at` must be after `start_at`; `reason` is optional |
| `GET /api/scheduling/time-off/<id>/` | Administrator, Receptionist | | |
| `PATCH /api/scheduling/time-off/<id>/` | Administrator | Any of the fields above | |
| `DELETE /api/scheduling/time-off/<id>/` | Administrator | | `204` |

Rules:

- `veterinarian` must be an account with the Veterinarian role; otherwise `400` with `code: "business_rule"`.

### Available slots

`GET /api/scheduling/available-slots/` returns the free appointment slots of each veterinarian for one day (FR_38, T24). Pet Owners and Receptionists can use it.

| Endpoint | Who | Notes |
|---|---|---|
| `GET /api/scheduling/available-slots/?date=YYYY-MM-DD&service_type=<GENERAL_CONSULTATION\|VACCINATION\|FOLLOW_UP>` | Pet Owner, Receptionist | `date` and `service_type` are required (FR_30); invalid values get `400`. Optional filters: `?veterinarian=<id>` (only that active veterinarian) and `?exclude_appointment=<uuid>` (Receptionist only, `403` otherwise): the appointment being confirmed or rescheduled is left out of the calculation so it does not block itself (FR_32, FR_36, FR_40). The slot length comes from the service type via `services.SERVICE_TYPE_DURATIONS` — the clinic defines it and clients cannot send arbitrary durations; the values currently in the table (30/15/15 min) are placeholders to confirm with the clinic |

Response: `{"date", "service_type", "slot_duration_minutes", "slots": [{"veterinarian", "veterinarian_name", "start", "end", "rooms"?}]}`. `rooms` (each `{"id", "room_number_name"}`) is only included for Receptionists — they assign rooms (FR_36); owners just see that the slot exists, which already implies a free room.

Rules (BR_18, BR_17):

- A slot is offered only inside a working-hours block of the veterinarian, outside their time off, without an overlapping appointment of that veterinarian (cancelled appointments free the slot), and with at least one assignable room free for the whole slot. If no room is free, the slot is not offered.
- Slot starts are fixed: start of each (merged) schedule block plus multiples of the slot duration; occupied ones are skipped. A 15-minute appointment at 08:00 in an 08:00–10:00 block yields 08:30, 09:00, 09:30 — starts never drift.
- Only rooms in `MAINTENANCE` are excluded by status; `OCCUPIED` just means "in use right now" and does not remove the room from future slots. A room with an overlapping appointment is busy for that slot.
- Pending requests that still lack a veterinarian or a room (FR_30, BR_16) reserve only what they lack: those without a veterinarian count against free veterinarians, those without a room against free rooms, at their peak overlap inside the slot. A slot is offered only if free veterinarians and free rooms strictly exceed those counts — so a request already assigned to Dr. Ana does not also consume a second veterinarian. With one veterinarian and one room, a single unassigned request already removes that time from the offered slots.
- Slots in the past are not offered, and a slot must fit entirely inside its schedule block.
- The calculation lives in `services.available_slots(day, veterinarian=None, slot_duration=..., exclude_appointment=None, now=None)`, built on the reusable primitives `services.free_intervals(vet, day)` and `services.free_rooms(start, end, exclude_appointment=None)` — both share the same interval helpers (`_rooms_free_from` for rooms, `_free_intervals_from` for vets) with the listing. `services.is_slot_available(vet, start, end, exclude_appointment=None, now=None)` answers whether a single slot would be offered — it runs the exact same check as the listing, so the two cannot disagree; flows with a chosen veterinarian (confirmation/assignment and rescheduling, FR_32, FR_36, FR_40, BR_19) must call it instead of re-implementing BR_18, passing `exclude_appointment` for the appointment being confirmed or moved so it does not block itself. The owner's online request (FR_30) does not choose a veterinarian, so it checks the requested start against the listing itself (see [Online appointment requests](#online-appointment-requests)). The listing loads vets, the day's schedules, the day's time off, the day's appointments and the rooms in 5 fixed queries and computes the rest in memory (NFR_10); `test_available_slots.py` pins that with `django_assert_num_queries`.
- Concurrency: `services.lock_agenda(day)` takes a PostgreSQL transaction advisory lock keyed by the local date, which serializes the slot check and the write for that day across **all** veterinarians and rooms (room capacity is shared, and pending requests have `room=NULL`, so row-level locks don't cover them). T25's booking takes it in `request_appointment`; T26's confirm/reschedule/assign flows (FR_32–FR_36, FR_40) must take the same lock, in addition to the `select_for_update` T26 already plans for the rows it touches.

### Online appointment requests

`POST /api/scheduling/appointments/` lets a Pet Owner request an appointment online (FR_30, US_OWNER_01); it stays `PENDING` until the Receptionist confirms it (BR_16). The route is shared with later tasks, so permissions are per action (`RoleActionPermission`, denied by default): the Owner role has `create` and `mine`, the Receptionist the management actions (see below) — T43 (owner self-service, FR_39–FR_41) will add its own actions to the same route.

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `POST /api/scheduling/appointments/` | Pet Owner | `{"pet", "service_type", "scheduled_start", "initial_reason"?}` | `201` with the created appointment. `400` (validation) if the pet is not one of the owner's — same error as a non-existent id. `400` with `code: "business_rule"` if the account has no owner profile, the pet is not `ACTIVE`, the pet already has an overlapping appointment, or the slot is not offered (or was just reserved) |

Rules:

- `pet` must be one of the owner's own pets: the request serializer limits the field's choices to the pets of the owner profile linked to the account (`Pet.objects.filter(owner=...)` via the serializer context), so a foreign or non-existent pet id gets the same `400` (`No hay ninguna mascota con ese id.`) and doesn't reveal which pets exist — safe because ids are UUIDs. The service re-checks ownership. The pet must also be `ACTIVE` — `INACTIVE` and `DECEASED` pets cannot be booked. The pet must not have another appointment (except cancelled ones) overlapping the requested slot: one pet cannot be booked twice at the same time, which also stops an owner from blocking the agenda with their own pet.
- FR_30 does not pick a veterinarian: `scheduled_start` must be the start of a slot offered by `available-slots` for that service type **for any veterinarian** — the check is `services.available_slots(day, slot_duration=start + services.slot_duration_for(service_type) - start)` and the requested start must appear among the offered slots (BR_18, BR_19). Off-grid, past, busy or capacity-exhausted slots are rejected. Reception assigns the veterinarian and the room when confirming (FR_32, FR_36), so both stay `NULL` in the pending request. (For flows that already have a chosen veterinarian — confirmation, rescheduling, FR_32/FR_36/FR_40 — the per-vet check is `services.is_slot_available(vet, start, end)`.)
- To serialize concurrent requests, `services.lock_agenda(day)` is taken before checking the pet and the slot and inserting: a transaction advisory lock keyed by the day's local date that covers the whole calculation (all vets and the shared room capacity) and is released at commit. The exclusion constraint (BR_17) remains the backstop, translated to `400 business_rule`.
- On creation the reception team is notified by e-mail (FR_31, BR_21; console backend in development, see `docker compose logs api`). The body carries only what reception needs for triage — it does **not** include the owner's national ID — and the message is sent once with the receptionists in `bcc`, so their addresses are not exposed to each other (Law 1581 of 2012). The mail is sent with `transaction.on_commit` — only if the transaction commits, and without holding the agenda lock while waiting on SMTP — and a delivery failure is logged (NFR_31) but never fails the request. The pending request already reserves capacity in `available-slots` (the T24 rule), so the slot disappears from the listing for others.

### Reception appointment management

`GET /api/scheduling/appointments/` and the actions `POST /api/scheduling/appointments/<id>/confirm/`, `.../reschedule/`, `.../assign/` and `.../cancel/` let the Receptionist manage the requests (FR_32–FR_36, US_RECEPTIONIST_02). `confirm` and `assign` are Receptionist-only; `reschedule` and `cancel` are also open to the Owner for their own appointments (T43, FR_40, FR_41, see below), and the Owner's `create` from T25 is unchanged (per-action permissions, denied by default). T27 builds the screens on top of this API: `/agenda` (reception's daily agenda with pending requests and assignment), `/horarios` (administrator's weekly schedules and time off) and the owner portal's `/portal/citas` (appointment list) + `/portal/citas/nueva` (online request, which reads the pets from `GET /api/clients/owners/me/`).

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `GET /api/scheduling/appointments/` | Receptionist | | Paginated list, soonest first. Filter `?status=PENDING` for the requests to confirm and `?date=AAAA-MM-DD` for the appointments that start that day in the clinic's local time (the daily agenda); an unknown status or a malformed date is `400` (not an empty list). Each appointment includes `owner_name`, `veterinarian_name` and `room_name` so the reception agenda (T27) can render them without extra queries |
| `GET /api/scheduling/appointments/mine/` | Pet Owner | | The owner's own appointments, soonest first (portal "Mis citas"); same `?status=` and `?date=` filters. `400` if the account has no linked owner record; staff get `403`. The owner portal lists and manages its appointments from here (T43) |
| `GET /api/scheduling/appointments/<id>/` | Receptionist | | `200`, `404` if it does not exist |
| `POST /api/scheduling/appointments/<id>/confirm/` | Receptionist | `{"veterinarian", "room"}` | `200` with the appointment now `CONFIRMED` (FR_32). `400 code: "business_rule"` if it is not `PENDING`, the slot is not offered for that veterinarian, the room is not free for the whole slot, the pet is no longer `ACTIVE`, or the pet has another overlapping appointment |
| `POST /api/scheduling/appointments/<id>/reschedule/` | Receptionist | `{"scheduled_start", "veterinarian"?, "room"?}` — `scheduled_start` required | `200`; moves the appointment (FR_33) and, if sent, changes its veterinarian and/or room in the same operation (FR_36). The end is recomputed from the service type; status and anything not sent are kept. The new slot must be offered for the resulting veterinarian (or any veterinarian if it has none) and the resulting room must be free in it, excluding the appointment itself; the pet must still be `ACTIVE`. Reassignment without moving the slot is `assign` |
| `POST /api/scheduling/appointments/<id>/assign/` | Receptionist | `{"veterinarian"?, "room"?}` — at least one | `200`; assigns or reassigns veterinarian/room **without changing the slot** (FR_36), e.g. when a room enters maintenance. Status unchanged. Only what changes is re-validated: the new veterinarian must have the current slot offered, the new room must be free in it |
| `POST /api/scheduling/appointments/<id>/cancel/` | Receptionist | | `200` with `CANCELLED` (FR_34); `400` if it is already cancelled or was completed/no-show. Allowed whatever the pet's status |

Rules:

- Confirm assigns the veterinarian and the room (FR_32, FR_36, US_RECEPTIONIST_02): both are required, the veterinarian must be active, `(veterinarian, scheduled_start)` must be a slot offered by `available-slots` for the appointment's service type — checked with `services.is_slot_available(vet, start, end, exclude_appointment=appointment)` so the appointment being confirmed does not block itself — and the room must be in `services.free_rooms(start, end, exclude_appointment=appointment)` (not in maintenance, no overlapping appointment besides its own) (BR_17). Reschedule (FR_33) always moves the slot and can also change vet and/or room (FR_36): because the time changes, the slot and the room are re-validated for the new time against the *resulting* vet/room (`_validate_slot_for` / `_validate_room`, self excluded), all in one locked transaction. Doing it in one call avoids a dead end that two calls cannot get out of: if the current room is busy at the new time and the new room is busy at the current time, neither `reschedule` alone nor `assign` alone passes, although "new time + new room" is valid (likewise for vets). Assign (FR_36) changes only vet/room: **only what changes is re-validated** — a new veterinarian must have the current slot offered, a new room must be free in it. What doesn't change is not re-checked: the room the appointment already holds is still exclusively its (the exclusion constraint forbids double-booking), and its vet was validated when assigned, so editing the vet's schedule afterwards does not block e.g. a room-only swap. Deliberate limitation: when changing vets, the current time must fall on the new vet's fixed grid (a block starting at 8:15 does not offer 10:00 with 30-minute slots). Assigning only a veterinarian to a pending request is an intended intermediate state: the appointment stays `PENDING` with vet set and `room=NULL`, `available-slots` reserves only the room it still lacks, and `confirm` later assigns both and moves it to `CONFIRMED`. Confirm and reschedule require the pet to still be `ACTIVE` (as T25 does on request); an inactive or deceased pet's appointment can only be cancelled. The services re-check that an assigned veterinarian is an active account with the Veterinarian role, for callers that bypass the serializers.
- FR_35 (Workshop 1: the Receptionist must see the updated available time slots whenever an appointment is confirmed, rescheduled or cancelled) is the functional counterpart of BR_20 (the slots are updated on those changes) — not a separate feature: `available-slots` is computed live from the current appointments, so whenever an appointment is confirmed, rescheduled, assigned or cancelled, the Receptionist sees the updated slots immediately and cancelled appointments free their slot. `test_reception_appointments.py` pins this by checking the listing before and after each action.
- Screens (T27): the reception agenda loads the pending requests (`?status=PENDING`) and the chosen day (`?date=`) as two lists that refresh every 30 s, instead of the whole history. Its pickers come from `available-slots` with `exclude_appointment`: confirm and assign offer the vets and rooms free at the appointment's current time (assign leaves out the current ones; confirm proposes the vet and room a pending request already got through assign, while they are still free; both are hidden once the appointment has started, since only future slots are offered), and reschedule offers the slots of the new day (starting from today when the appointment's own day has passed) — grouped by veterinarian when the appointment has one (picking another vet's slot changes the vet in the same call), or just the times when it is a request without a veterinarian, which is moved without assigning one. When the appointment's room is busy at the new time, the receptionist must pick another before submitting. The owner's request screen shows only times (one per start, whatever the veterinarian), because the owner does not choose the veterinarian (FR_30): reception assigns it on confirmation. After sending, the owner lands on `/portal/citas` with a notice that the request is pending.
- Visual calendars (shared `components/TimeGrid.tsx`, helpers in `components/timeGridUtils.ts` and `features/scheduling/calendar.ts`): `/horarios` shows the week Monday–Sunday with one colored lane per veterinarian; dragging over a day opens the new-block form with that day and range (several days can be ticked, one block is created per day and the days that overlap an existing block are reported), clicking a block edits or deletes it, and the time off of the week being viewed is drawn hatched. `/agenda` replaces the day table with a diagram: one column per veterinarian working that day (schedule minus time off in white, time off hatched) plus "Sin asignar" for requests without a veterinarian, with the appointments colored by status. «Ubicar» on a request or appointment marks in green the slots `available-slots` offers for it (with `exclude_appointment`); clicking one only asks for the room: a pending request is confirmed there (moved first with `reschedule` if the time changes), a confirmed one is rescheduled, or reassigned with `assign` if only the veterinarian changes.
- Every mutation runs in a transaction that takes `services.lock_agenda(day)` for the affected day(s) — in date order when a reschedule crosses days, to avoid deadlocks — plus `select_for_update` on the appointment row, through the shared helper `services._lock_appointment(appointment_id, extra_days=())`. The helper reads the day without a lock only to know which day locks to take; after locking the row it verifies the appointment still falls on a locked day, and if another receptionist moved it meanwhile it raises `services.AppointmentChangedError` instead of relocking in a different order (which could deadlock). The view answers that with `409` and `code: "appointment_changed"` ("inténtalo de nuevo") — a race, not an invalid choice, so the client should reload the appointment and retry. A change within the same day needs no such check: that day's lock already covers it. The database exclusion constraints (BR_17) remain the backstop — `test_confirm_llega_a_la_restriccion_de_exclusion_del_veterinario` and `..._del_consultorio` force that path — also translated to `400 business_rule`. The same lock contract as T25 applies: `lock_agenda` raises `RuntimeError` outside `transaction.atomic`.
- Veterinarian agenda (T33): `GET appointments/agenda/?date=` (Veterinarian only; today if no date, not paginated) lists the veterinarian's own `CONFIRMED`, `COMPLETED` and `NO_SHOW` appointments that day. `POST appointments/<id>/complete/` (Veterinarian) closes a confirmed appointment as `COMPLETED`, from its day on; `POST appointments/<id>/no-show/` (Veterinarian or Receptionist) marks `NO_SHOW` once its start has passed. A veterinarian only finds their own appointments in these two actions (`404` otherwise); anything that is not `CONFIRMED` gets `400 business_rule`. On screen, `/mi-agenda` has «Atender», which opens a new consultation with `?cita=<id>`: saving the consultation then calls `complete` (if that fails, the consultation is still saved and the notice says so).
- Owner self-service (T43, FR_39–FR_41, BR_19, US_OWNER_04): an account that has the Owner role and not the Receptionist role only finds its own appointments in `reschedule` and `cancel` (others answer `404`). It can act only on `PENDING` or `CONFIRMED` appointments that have not started (`400 business_rule` otherwise). `cancel` frees the slot (`services.owner_cancel_appointment`). `reschedule` takes only `{"scheduled_start"}` (`OwnerRescheduleSerializer`): like the online request, the new start must be offered for any veterinarian for the appointment's service type, with the appointment itself excluded, and the pet must be active and free; the appointment goes back to `PENDING` with no veterinarian or room, so reception confirms it again (`services.owner_reschedule_appointment`, same day locks as reception). Both send reception an e-mail after commit (`notify_reception_owner_change`, receptionists in `bcc`). `available-slots` accepts `?exclude_appointment=` from an Owner only for one of their own appointments (`403` otherwise), so the portal can offer the times around the current one.

## Hospitalization

The veterinarian admits a patient to a free cage with an initial status and discharges it when ready; the occupancy map always shows which cages are free and the status of each patient (US_VET_05, FR_42–FR_47).

| Endpoint | Who | Body | Notes |
|---|---|---|---|
| `GET /api/hospitalization/cages/` | Veterinarian, Assistant | | Every cage with `occupancy_status` and its active `hospitalization` (or `null`). Not paginated, 2 queries |
| `GET /api/hospitalization/hospitalizations/?active=true&pet=<id>` | Veterinarian, Assistant | | Paginated, newest first. `active=false` lists the discharged ones |
| `GET /api/hospitalization/hospitalizations/<id>/` | Veterinarian, Assistant | | One hospitalization |
| `POST /api/hospitalization/hospitalizations/` | Veterinarian | `{"pet", "cage", "initial_status", "admission_reason", "admission_date"}` | `initial_status` is `CRITICAL`, `STABLE` or `UNDER_OBSERVATION`. `admission_date` is optional (now) and cannot be in the future |
| `POST /api/hospitalization/hospitalizations/<id>/discharge/` | Veterinarian | `{"discharge_summary", "discharge_date"}` | Frees the cage. `discharge_date` is optional (now) |
| `POST /api/hospitalization/hospitalizations/<id>/rounds/` | Veterinarian, Assistant | `{"notes"}` | Records a round observation (who and when come from the session). `201` with the timeline event |
| `POST /api/hospitalization/hospitalizations/<id>/status/` | Veterinarian | `{"new_status"}` | Changes `current_status` and logs it with the previous status (BR_24). Returns the hospitalization |
| `GET /api/hospitalization/hospitalizations/<id>/timeline/` | Veterinarian, Assistant | | Rounds and status changes since admission, newest first: `{"kind": "ROUND"\|"STATUS", "at", "by", "notes", "previous_status", "new_status"}` |

Rules:

- Only a `FREE` cage accepts a patient (BR_23); an occupied or out-of-service cage gets `400` with `code: "business_rule"`. The cage row is locked during the admission, so two simultaneous admissions cannot both win.
- A pet that is already hospitalized, or is not `ACTIVE`, cannot be admitted.
- The initial status is stored in `status_change` with an empty `previous_status` (BR_24), so the status log (T33) starts at admission; the timeline shows it as `previous_status: null`.
- Rounds and status changes (T33) only apply to an active hospitalization (`400` after discharge); the timeline can still be read. Changing to the status the patient already has is rejected. The occupancy map takes the color of the new status.
- On screen, clicking an occupied cage shows the patient with «Cambiar estado» (veterinarian only), «Anotar ronda» and the timeline, refreshed every 30 s.
- Discharge needs a summary and a date not earlier than the admission (BR_26). A discharged hospitalization cannot be discharged again.
- The ten initial cages (P-01 to P-06 in the dog ward, G-01 to G-04 in the cat and exotics ward) are created by migration `hospitalization/0002_seed_cages.py`. Adding cages or marking one out of service is done in the Django admin.

## Demo data

`docker compose exec api python manage.py seed_demo` fills the database for the demo and for manual testing (T13). Dates are relative to today, so the data always looks current.

- Staff: `admin@`, `veterinario@`, `veterinaria2@`, `recepcion@` and `asistente@vetcare.local`, plus the portal account `propietario@vetcare.local` linked to the owner Laura Gómez (Max and Luna). Accounts that already exist are reused without touching their password or roles. New ones get `--password`, the `DEMO_PASSWORD` environment variable, or a random password printed at the end.
- 8 owners with 12 pets of every species (one deceased), 3 rooms, Monday–Saturday schedules (8–12 and 14–18) for the two veterinarians that have none, and appointments in every status around today with no double booking.
- 9 consultations (one corrected, so it has version 2), 6 applied vaccinations, supply consumption, and inventory from two suppliers with a lot about to expire, an expired lot and an item below its minimum, so the pharmacy alerts show up.
- 3 hospitalized patients, one in each status, with rounds by the veterinarian and the assistant and two status changes.
- Confirmed appointments today at 9:00, 11:00 and 11:30 (plus 17:00 if there is still time), so «Mi agenda» has something to attend.

Running it again does nothing. `--reset` deletes only what it created (the owners in `OWNERS` with everything that belongs to them and the inventory of `SUPPLIERS`) and creates it again; staff accounts, schedules, rooms and cages are kept. The data lives in `apps/common/demo_seed.py` and is created through each module's services, so it follows the same business rules as the app.

## Frontend

```
frontend/src/
├── app/          router.tsx (all routes), routes.tsx (screens per role), guards.tsx (RequireAuth)
├── auth/         store.ts (session, Zustand), hooks.ts (login, logout, inactivity), roles.ts
├── api/          client.ts (axios with JWT and automatic refresh), one file per module (auth.ts, ...)
├── components/   Shared UI: Button, Form/TextField/Select, DataTable, Alert/Card/Badge, Icon, PageHeader
├── layouts/      StaffLayout (side menu) and OwnerLayout (owner portal, top menu)
├── features/     One folder per module with its screens (auth/, clients/, scheduling/, ...)
└── pages/        Generic pages (home, 403, 404, placeholders)
```

Conventions:

- All user-facing text is in Spanish.
- Call the API only through `api` from `src/api/client.ts`. It adds the token, refreshes it when it expires and closes the session if the refresh fails. Put each module's calls in `src/api/<module>.ts`.
- Read and write server data with TanStack Query (`useQuery`, `useMutation`), not with `useEffect` + `useState`.
- The current user is `useCurrentUser()` from `src/auth/store.ts`; its `roles` field is an array.
- Build screens with the shared components and the CSS variables in `src/index.css` (colors, radius, fonts) instead of new colors.

### Adding a screen

1. Create the component in `src/features/<module>/`.
2. Add an entry to `STAFF_ROUTES` (or `OWNER_ROUTES`) in `src/app/routes.tsx` with its path, label, icon and allowed roles.
3. For a detail screen that must not appear in the menu (one owner, one consultation), add `parent` with the path of its menu entry, for example `{ path: '/clientes/:ownerId', parent: '/clientes', ... }`. While it is open, that menu entry is shown as active.

The side menu and the role check are generated from that list. Hiding a screen in the menu is only a convenience: the API must still protect the endpoint with the RBAC permissions described above.
