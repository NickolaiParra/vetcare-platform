"""Pruebas de la solicitud de cita en línea (T25, US_OWNER_01, FR_30, FR_31, BR_16, BR_21)."""

from datetime import datetime, time, timedelta

import pytest
from django.core.mail.backends.base import BaseEmailBackend
from django.test import TestCase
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
def owner_client(owner_login):
    return login_client(owner_login.user)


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


def payload(pet, vet, day, start, **overrides):
    data = {
        "pet": str(pet.id),
        "veterinarian": str(vet.id),
        "service_type": ServiceType.GENERAL_CONSULTATION,
        "scheduled_start": at(day, *start).isoformat(),
        "initial_reason": "Cojea de la pata trasera",
    }
    return {**data, **overrides}


def get_slots(client, day, **params):
    return client.get(
        SLOTS, {"date": day.isoformat(), "service_type": ServiceType.GENERAL_CONSULTATION, **params}
    )


# --- Permisos (FR_30: solo el propietario solicita en línea) ---------------------------------


@pytest.mark.parametrize(
    "role",
    [RoleName.ADMINISTRATOR, RoleName.VETERINARIAN, RoleName.RECEPTIONIST, RoleName.ASSISTANT],
)
def test_solo_el_propietario_solicita_cita_en_linea(role, pet, vet):
    user = accounts.create_user(
        email=f"{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
        roles=[role],
    )
    client = login_client(user)
    response = client.post(APPOINTMENTS, payload(pet, vet, next_weekday(0), (8, 0)), format="json")
    assert response.status_code == 403


def test_sin_sesion_no_se_solicita_cita(pet, vet):
    response = APIClient().post(
        APPOINTMENTS, payload(pet, vet, next_weekday(0), (8, 0)), format="json"
    )
    assert response.status_code == 401


# --- Solicitud pendiente (FR_30, BR_16) --------------------------------------------------------


def test_solicitar_cita_queda_pendiente(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    response = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert response.status_code == 201
    body = response.json()
    # BR_16: queda pendiente hasta que la recepción la confirma.
    assert body["status"] == AppointmentStatus.PENDING
    assert body["pet"] == str(pet.id)
    assert body["pet_name"] == "Firulais"
    assert body["veterinarian"] == str(vet.id)
    assert body["veterinarian_name"] == "Ana Ruiz"
    assert body["room"] is None  # el consultorio se asigna al confirmar (FR_36)
    assert body["service_type"] == ServiceType.GENERAL_CONSULTATION
    assert parse_datetime(body["scheduled_start"]) == at(day, 10, 0)
    # la duración de la franja se deriva del tipo de servicio
    assert parse_datetime(body["scheduled_end"]) == at(day, 10, 30)
    assert body["initial_reason"] == "Cojea de la pata trasera"

    cita = Appointment.objects.get(pk=body["id"])
    assert cita.status == AppointmentStatus.PENDING
    assert cita.owner == pet.owner
    assert cita.veterinarian == vet
    assert cita.room is None


def test_la_duracion_de_la_cita_sale_del_tipo_de_servicio(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    response = owner_client.post(
        APPOINTMENTS,
        payload(pet, vet, day, (8, 0), service_type=ServiceType.VACCINATION),
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert parse_datetime(body["scheduled_end"]) == at(day, 8, 15)  # vacunación: 15 min


def test_la_solicitud_avisa_a_la_recepcion_por_correo(
    settings, mailoutbox, owner_client, pet, vet, room
):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    recepcionista = accounts.create_user(
        email="recep@vetcare.co",
        password=PASSWORD,
        first_name="Recep",
        last_name="Cionista",
        roles=[RoleName.RECEPTIONIST],
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    with TestCase.captureOnCommitCallbacks(execute=True):
        response = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert response.status_code == 201

    # FR_31, BR_21: la recepción recibe la notificación de la nueva solicitud (tras el commit).
    assert len(mailoutbox) == 1
    correo = mailoutbox[0]
    assert correo.to == [recepcionista.email]
    assert "cita pendiente" in correo.subject.lower()
    assert "Firulais" in correo.body
    assert "Ana Ruiz" in correo.body


class _BackendQueFalla(BaseEmailBackend):
    def send_messages(self, messages):
        raise OSError("SMTP no disponible")


def test_un_fallo_del_correo_no_deshace_la_solicitud(settings, owner_client, pet, vet, room):
    # La notificación se envía con on_commit y tolera fallos: una caída del SMTP no debe
    # deshacer una solicitud válida ni dar 500 al propietario.
    settings.EMAIL_BACKEND = "apps.scheduling.test_appointments._BackendQueFalla"
    accounts.create_user(
        email="recep2@vetcare.co",
        password=PASSWORD,
        first_name="Recep",
        last_name="Cionista",
        roles=[RoleName.RECEPTIONIST],
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    with TestCase.captureOnCommitCallbacks(execute=True):
        response = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert response.status_code == 201
    assert Appointment.objects.filter(status=AppointmentStatus.PENDING).count() == 1


def test_sin_recepcionistas_la_solicitud_igual_se_registra(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    response = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert response.status_code == 201
    assert Appointment.objects.filter(status=AppointmentStatus.PENDING).count() == 1


# --- Validación de la solicitud -----------------------------------------------------------------


def test_la_mascota_debe_ser_del_propietario(owner_client, vet, room):
    otro = accounts.register_owner(
        email="otro@vetcare.co",
        password=PASSWORD,
        first_name="Otro",
        last_name="Dueño",
        national_id="999888777",
        accept_terms=True,
    )
    perro = Species.objects.get(species_name="Perro")
    mascota_ajena = Pet.objects.create(owner=otro.user.owner_profile, species=perro, name="Rocky")
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    response = owner_client.post(
        APPOINTMENTS, payload(mascota_ajena, vet, day, (10, 0)), format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert not Appointment.objects.exists()


def test_la_cuenta_sin_ficha_de_propietario_no_solicita(vet, pet):
    user = accounts.create_user(
        email="sinficha@vetcare.co",
        password=PASSWORD,
        first_name="Sin",
        last_name="Ficha",
        roles=[RoleName.OWNER],
    )
    client = login_client(user)
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    response = client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


@pytest.mark.parametrize(
    "escenario",
    ["sin_horario", "ocupada", "fuera_de_rejilla", "pasada", "otro_vet_sin_horario"],
)
def test_la_franja_debe_ser_una_ofrecida(owner_client, pet, vet, room, escenario):
    day = next_weekday(0)
    otro_vet = accounts.create_user(
        email="otto.paz@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    if escenario == "sin_horario":
        start = at(day, 10, 0)
    elif escenario == "ocupada":
        add_schedule(vet, day, (8, 0), (12, 0))
        Appointment.objects.create(
            pet=pet,
            owner=pet.owner,
            veterinarian=vet,
            room=room,
            service_type=ServiceType.GENERAL_CONSULTATION,
            scheduled_start=at(day, 10, 0),
            scheduled_end=at(day, 10, 30),
        )
        start = at(day, 10, 0)
    elif escenario == "fuera_de_rejilla":
        add_schedule(vet, day, (8, 0), (12, 0))
        start = at(day, 10, 15)  # la rejilla de 30 min solo tiene 10:00 y 10:30
    elif escenario == "pasada":
        add_schedule(vet, day - timedelta(days=7), (8, 0), (12, 0))
        start = at(day - timedelta(days=7), 10, 0)
    else:  # otro_vet_sin_horario
        add_schedule(vet, day, (8, 0), (12, 0))
        start = at(day, 10, 0)
        vet = otro_vet  # Otto no tiene horario ese día

    antes = Appointment.objects.count()
    response = owner_client.post(
        APPOINTMENTS,
        payload(pet, vet, start.date(), (start.hour, start.minute)),
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert Appointment.objects.count() == antes


def test_no_se_permite_doble_solicitud_de_la_misma_franja(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    primera = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert primera.status_code == 201
    segunda = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert segunda.status_code == 400
    assert segunda.json()["code"] == "business_rule"
    assert Appointment.objects.count() == 1


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("service_type", "SPA"),
        ("pet", "no-es-uuid"),
        ("veterinarian", "00000000-0000-0000-0000-000000000000"),
    ],
)
def test_campos_invalidos(owner_client, pet, vet, campo, valor):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    data = payload(pet, vet, day, (10, 0))
    data[campo] = valor
    response = owner_client.post(APPOINTMENTS, data, format="json")
    assert response.status_code == 400
    assert not Appointment.objects.exists()


def test_faltan_campos_obligatorios(owner_client, pet, vet):
    response = owner_client.post(APPOINTMENTS, {"pet": str(pet.id)}, format="json")
    assert response.status_code == 400


# --- Integración con el cálculo de franjas (T24) ----------------------------------------------


def test_la_solicitud_pendiente_bloquea_la_franja_en_el_listado(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    antes = get_slots(owner_client, day).json()
    assert at(day, 10, 0) in [parse_datetime(s["start"]) for s in antes["slots"]]

    response = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert response.status_code == 201

    despues = get_slots(owner_client, day).json()
    assert at(day, 10, 0) not in [parse_datetime(s["start"]) for s in despues["slots"]]


# --- Bloqueo de la agenda (capacidad compartida entre veterinarios) ---------------------------


def test_dos_solicitudes_distintos_vets_un_solo_consultorio(
    owner_client, owner_login, pet, vet, room
):
    # Escenario del auditor: 1 consultorio, Ana y Otto libres a las 10:00. Un segundo propietario
    # que pida la misma franja con el otro veterinario no cabe: la solicitud pendiente ya reservó
    # el único consultorio (needs_room), así que se rechaza en vez de sobre-reservar.
    otto = accounts.create_user(
        email="otto.paz@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    otro_login = accounts.register_owner(
        email="otro.dueño@vetcare.co",
        password=PASSWORD,
        first_name="Otro",
        last_name="Dueño",
        national_id="999888777",
        accept_terms=True,
    )
    perro = Species.objects.get(species_name="Perro")
    mascota_otro = Pet.objects.create(
        owner=otro_login.user.owner_profile, species=perro, name="Rocky"
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))

    primera = owner_client.post(APPOINTMENTS, payload(pet, vet, day, (10, 0)), format="json")
    assert primera.status_code == 201

    otro_client = login_client(otro_login.user)
    segunda = otro_client.post(
        APPOINTMENTS, payload(mascota_otro, otto, day, (10, 0)), format="json"
    )
    assert segunda.status_code == 400
    assert segunda.json()["code"] == "business_rule"
    assert Appointment.objects.count() == 1


def test_lock_agenda_sostiene_el_bloqueo_advisory_por_dia():
    from django.db import connections, transaction

    from apps.scheduling import services

    day = next_weekday(0)
    key = services._agenda_lock_key(day)
    with transaction.atomic():
        services.lock_agenda(day)
        # Otra sesión no consigue el mismo bloqueo hasta que termine la transacción.
        otra = connections.create_connection("default")
        try:
            with otra.cursor() as cursor:
                cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [key])
                assert cursor.fetchone()[0] is False
            # Otro día sí tiene su propia llave.
            with otra.cursor() as cursor:
                otro_dia = services._agenda_lock_key(day + timedelta(days=1))
                cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", [otro_dia])
                assert cursor.fetchone()[0] is True
        finally:
            otra.close()


@pytest.mark.django_db(transaction=True)  # sin la transacción envolviendo la prueba
def test_lock_agenda_fuera_de_transaccion_falla_ruidoso():
    # Fuera de transaction.atomic el bloqueo se liberaría al terminar la sentencia y nadie
    # se enteraría; el error debe ser ruidoso porque T26 llamará lock_agenda desde otros sitios.
    from apps.scheduling import services

    with pytest.raises(RuntimeError, match="transaction.atomic"):
        services.lock_agenda(next_weekday(0))
