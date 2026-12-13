"""Pruebas de la gestión de citas en recepción (T26, US_RECEPTIONIST_02, FR_32–36, BR_17, BR_20)."""
from datetime import datetime, time, timedelta

import pytest
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Pet, Species
from apps.scheduling.models import (
    Appointment,
    AppointmentStatus,
    Room,
    RoomStatus,
    ServiceType,
    VeterinarianSchedule,
)

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
APPOINTMENTS = "/api/scheduling/appointments/"
SLOTS = "/api/scheduling/available-slots/"


def login_client(user, password=PASSWORD):
    client = APIClient()
    tokens = accounts.login(email=user.email, password=password)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def owner_login():
    return accounts.register_owner(
        email="laura.gomez@vetcare.co",
        password=PASSWORD,
        first_name="Laura",
        last_name="Gómez",
        national_id="1020304050",
        accept_terms=True,
    )


@pytest.fixture
def pet(owner_login):
    perro = Species.objects.get(species_name="Perro")
    return Pet.objects.create(owner=owner_login.user.owner_profile, species=perro, name="Firulais")


@pytest.fixture
def vet():
    return accounts.create_user(
        email="ana.ruiz@vetcare.co",
        password=PASSWORD,
        first_name="Ana",
        last_name="Ruiz",
        roles=[RoleName.VETERINARIAN],
    )


@pytest.fixture
def room():
    return Room.objects.create(room_number_name="Consultorio 1", location="Planta baja")


@pytest.fixture
def recep():
    return accounts.create_user(
        email="recep@vetcare.co",
        password=PASSWORD,
        first_name="Recep",
        last_name="Cionista",
        roles=[RoleName.RECEPTIONIST],
    )


@pytest.fixture
def recep_client(recep):
    return login_client(recep)


def next_weekday(weekday):
    """La próxima fecha futura con ese día de la semana (0 = lunes)."""
    today = timezone.localdate()
    days_ahead = (weekday - today.weekday()) % 7 or 7
    return today + timedelta(days=days_ahead)


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def add_schedule(vet, day, start, end):
    VeterinarianSchedule.objects.create(
        veterinarian=vet, day_of_week=day.weekday(), start_time=time(*start), end_time=time(*end)
    )


def make_appointment(pet, day, start, *, duration=30, status=AppointmentStatus.PENDING,
                     veterinarian=None, room=None):
    """Crea una cita directamente (las pendientes de T25 tienen veterinario y consultorio NULL)."""
    start_dt = at(day, *start)
    return Appointment.objects.create(
        pet=pet,
        owner=pet.owner,
        veterinarian=veterinarian,
        room=room,
        service_type=ServiceType.GENERAL_CONSULTATION,
        scheduled_start=start_dt,
        scheduled_end=start_dt + timedelta(minutes=duration),
        status=status,
    )


def get_slots(client, day, **params):
    return client.get(
        SLOTS, {"date": day.isoformat(), "service_type": ServiceType.GENERAL_CONSULTATION, **params}
    )


def slot_starts(client, day):
    return [parse_datetime(s["start"]) for s in get_slots(client, day).json()["slots"]]


# --- Permisos (solo la recepción gestiona; el propietario solo crea, T25) ----------------------


@pytest.mark.parametrize(
    "role", [RoleName.OWNER, RoleName.VETERINARIAN, RoleName.ADMINISTRATOR, RoleName.ASSISTANT]
)
def test_los_demas_roles_no_gestionan_citas(role, pet, recep_client):
    user = accounts.create_user(
        email=f"{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
        roles=[role],
    )
    client = login_client(user)
    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0))
    assert client.get(APPOINTMENTS).status_code == 403
    assert client.post(f"{APPOINTMENTS}{cita.pk}/confirm/", {}, format="json").status_code == 403
    assert client.post(f"{APPOINTMENTS}{cita.pk}/reschedule/", {}, format="json").status_code == 403
    assert client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json").status_code == 403


def test_sin_sesion_no_se_gestionan_citas(pet):
    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0))
    client = APIClient()
    assert client.get(APPOINTMENTS).status_code == 401
    assert client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json").status_code == 401


# --- Listado (FR_32–FR_34) ---------------------------------------------------------------------


def test_listar_citas_con_filtro_por_estado(recep_client, pet, vet, room):
    day = next_weekday(0)
    pendiente = make_appointment(pet, day, (10, 0))
    confirmada = make_appointment(pet, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                                     veterinarian=vet, room=room)

    todas = recep_client.get(APPOINTMENTS).json()
    assert {c["id"] for c in todas["results"]} == {str(pendiente.pk), str(confirmada.pk)}

    pendientes = recep_client.get(APPOINTMENTS, {"status": "PENDING"}).json()
    assert [c["id"] for c in pendientes["results"]] == [str(pendiente.pk)]
    assert pendientes["results"][0]["status"] == "PENDING"
    assert pendientes["results"][0]["veterinarian"] is None  # aún sin asignar (FR_32)

    detalle = recep_client.get(f"{APPOINTMENTS}{confirmada.pk}/")
    assert detalle.status_code == 200
    assert detalle.json()["status"] == "CONFIRMED"

    inexistente = f"{APPOINTMENTS}00000000-0000-0000-0000-000000000000/"
    assert recep_client.get(inexistente).status_code == 404


# --- Confirmar (FR_32, FR_36, BR_17) ------------------------------------------------------------


def test_confirmar_asigna_veterinario_y_consultorio(recep_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0))

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == AppointmentStatus.CONFIRMED  # US_RECEPTIONIST_02
    assert body["veterinarian"] == str(vet.id)
    assert body["room"] == room.id
    cita.refresh_from_db()
    assert cita.status == AppointmentStatus.CONFIRMED
    assert cita.veterinarian == vet and cita.room == room


def test_confirmar_no_se_bloquea_la_propia_solicitud(recep_client, pet, vet, room):
    # Con 1 veterinario y 1 consultorio la solicitud pendiente ya reserva esa capacidad en
    # el listado; al confirmarla se excluye a sí misma (exclude_appointment) y debe poder usar
    # la misma franja con ese veterinario y ese consultorio.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0))
    assert at(day, 10, 0) not in slot_starts(recep_client, day)  # la pendiente la oculta

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["status"] == AppointmentStatus.CONFIRMED


def test_confirmar_rechaza_si_el_veterinario_esta_ocupado(recep_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    # Otra cita confirmada con Ana a las 10:00: el veterinario ya está ocupado (BR_17).
    make_appointment(otra_mascota, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=vet, room=room)
    cita = make_appointment(pet, day, (10, 0))

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    cita.refresh_from_db()
    assert cita.status == AppointmentStatus.PENDING


def test_confirmar_rechaza_si_el_consultorio_esta_ocupado(recep_client, pet, vet, room):
    day = next_weekday(0)
    otto = accounts.create_user(
        email="otto.paz@vetcare.co", password=PASSWORD, first_name="Otto", last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    # El consultorio está ocupado a las 10:00 por otra cita (con otro veterinario).
    make_appointment(otra_mascota, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room)
    cita = make_appointment(pet, day, (10, 0))

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


def test_confirmar_rechaza_consultorio_en_mantenimiento(recep_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    room.status = RoomStatus.MAINTENANCE
    room.save(update_fields=["status"])
    cita = make_appointment(pet, day, (10, 0))

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


@pytest.mark.parametrize("estado", [AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED])
def test_confirmar_solo_solicitudes_pendientes(recep_client, pet, vet, room, estado):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=estado, veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


def test_confirmar_rechaza_veterinario_inactivo(recep_client, pet, room):
    vet_inactivo = accounts.create_user(
        email="inactiva@vetcare.co", password=PASSWORD, first_name="Ina", last_name="Ctiva",
        roles=[RoleName.VETERINARIAN], is_active=False,
    )
    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0))

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet_inactivo.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400  # validación del serializer, no business_rule
    assert "veterinarian" in response.json()


def test_confirmar_rechaza_mascota_con_otra_cita_solapada(recep_client, pet, vet, room):
    day = next_weekday(0)
    otto = accounts.create_user(
        email="otto.paz@vetcare.co", password=PASSWORD, first_name="Otto", last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    # Firulais ya tiene una cita confirmada con Otto a las 10:00–10:30.
    make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room)
    # Solicitud pendiente de la misma mascota a las 10:00–10:15: se solapa con la confirmada.
    cita = make_appointment(pet, day, (10, 0), duration=15)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert "ya tiene otra cita" in response.json()["detail"]


# --- Reprogramar (FR_33, BR_17, BR_20) -----------------------------------------------------------


def test_reprogramar_a_otra_franja_ofrecida(recep_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                          veterinarian=vet, room=room)
    assert at(day, 10, 0) not in slot_starts(recep_client, day)
    assert at(day, 11, 0) in slot_starts(recep_client, day)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 11, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert parse_datetime(body["scheduled_start"]) == at(day, 11, 0)
    assert parse_datetime(body["scheduled_end"]) == at(day, 11, 30)  # duración del servicio
    assert body["status"] == AppointmentStatus.CONFIRMED  # el estado se conserva

    # BR_20: el listado se actualiza — la franja vieja se libera y la nueva se ocupa.
    assert at(day, 10, 0) in slot_starts(recep_client, day)
    assert at(day, 11, 0) not in slot_starts(recep_client, day)


def test_reprogramar_rechaza_franja_ocupada(recep_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    make_appointment(otra_mascota, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=vet, room=room)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 11, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    cita.refresh_from_db()
    assert cita.scheduled_start == at(day, 10, 0)  # no cambió


def test_reprogramar_solicitud_pendiente_sin_veterinario(recep_client, pet, vet, room):
    # Una pendiente (sin veterinario aún) se puede mover a cualquier franja ofrecida.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0))

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 10, 30).isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert parse_datetime(response.json()["scheduled_start"]) == at(day, 10, 30)
    assert response.json()["status"] == AppointmentStatus.PENDING


@pytest.mark.parametrize("estado", [AppointmentStatus.CANCELLED, AppointmentStatus.COMPLETED])
def test_reprogramar_rechaza_citas_canceladas_o_realizadas(recep_client, pet, vet, room, estado):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=estado, veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 11, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


# --- Cancelar (FR_34, BR_20) ---------------------------------------------------------------------


def test_cancelar_libera_la_franja(recep_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                          veterinarian=vet, room=room)
    assert at(day, 10, 0) not in slot_starts(recep_client, day)

    response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == AppointmentStatus.CANCELLED

    # BR_20: la cita cancelada libera la franja en el listado.
    assert at(day, 10, 0) in slot_starts(recep_client, day)

    # No se puede cancelar dos veces.
    segunda = recep_client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json")
    assert segunda.status_code == 400
    assert segunda.json()["code"] == "business_rule"


def test_cancelar_solicitud_pendiente(recep_client, pet):
    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0))
    response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == AppointmentStatus.CANCELLED
    cita.refresh_from_db()
    assert cita.veterinarian is None and cita.room is None


def test_cancelar_rechaza_cita_realizada(recep_client, pet, vet, room):
    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.COMPLETED,
                            veterinarian=vet, room=room)
    response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


# --- Bloqueo de la cita (select_for_update + lock_agenda del día) -------------------------------


def test_la_cita_cambio_de_dia_entre_la_lectura_y_el_bloqueo_se_rechaza(pet, monkeypatch):
    # Simula la carrera: otro recepcionista reprogramó la cita a otro día y confirmó entre la
    # lectura del día (sin bloqueo) y el bloqueo de fila. No se puede recalcular con el bloqueo
    # tomado: se rechaza pidiendo reintentar (evita tomarlo en otro orden y deadlock).
    from apps.accounts.services import BusinessRuleError
    from apps.scheduling import services

    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0))
    real_lock_agenda = services.lock_agenda

    def lock_agenda_y_mueve(d):
        real_lock_agenda(d)
        otro_dia = d + timedelta(days=7)
        Appointment.objects.filter(pk=cita.pk).update(
            scheduled_start=at(otro_dia, 10, 0), scheduled_end=at(otro_dia, 10, 30)
        )

    monkeypatch.setattr(services, "lock_agenda", lock_agenda_y_mueve)
    with pytest.raises(BusinessRuleError, match="inténtalo de nuevo"):
        services.cancel_appointment(appointment_id=cita.pk)
