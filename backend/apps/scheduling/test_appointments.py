"""Pruebas de la solicitud de cita en línea (T25, US_OWNER_01, FR_30, FR_31, BR_16, BR_21)."""

from datetime import datetime, time, timedelta

import pytest
from django.core.mail.backends.base import BaseEmailBackend
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Pet, PetStatus, Species
from apps.scheduling.models import (
    Appointment,
    AppointmentStatus,
    Room,
    RoomStatus,
    ServiceType,
    VeterinarianSchedule,
)
from apps.scheduling.serializers import PET_ERROR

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


def payload(pet, day, start, **overrides):
    # FR_30, US_OWNER_01: mascota, tipo de servicio y franja; el veterinario no se elige
    # (la recepción lo asigna al confirmar, FR_32).
    data = {
        "pet": str(pet.id),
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
    response = client.post(APPOINTMENTS, payload(pet, next_weekday(0), (8, 0)), format="json")
    assert response.status_code == 403


def test_sin_sesion_no_se_solicita_cita(pet, vet):
    response = APIClient().post(
        APPOINTMENTS, payload(pet, next_weekday(0), (8, 0)), format="json"
    )
    assert response.status_code == 401


# --- Solicitud pendiente (FR_30, BR_16) --------------------------------------------------------


def test_solicitar_cita_queda_pendiente(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 201
    body = response.json()
    # BR_16: queda pendiente hasta que la recepción la confirma.
    assert body["status"] == AppointmentStatus.PENDING
    assert body["pet"] == str(pet.id)
    assert body["pet_name"] == "Firulais"
    # FR_30 no pide veterinario: la recepción asigna veterinario y consultorio al confirmar
    # (FR_32, FR_36), así que la solicitud pendiente queda con ambos vacíos.
    assert body["veterinarian"] is None
    assert body["veterinarian_name"] is None
    assert body["room"] is None
    assert body["service_type"] == ServiceType.GENERAL_CONSULTATION
    assert parse_datetime(body["scheduled_start"]) == at(day, 10, 0)
    # la duración de la franja se deriva del tipo de servicio
    assert parse_datetime(body["scheduled_end"]) == at(day, 10, 30)
    assert body["initial_reason"] == "Cojea de la pata trasera"

    cita = Appointment.objects.get(pk=body["id"])
    assert cita.status == AppointmentStatus.PENDING
    assert cita.owner == pet.owner
    assert cita.veterinarian is None
    assert cita.room is None


def test_la_duracion_de_la_cita_sale_del_tipo_de_servicio(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    response = owner_client.post(
        APPOINTMENTS,
        payload(pet, day, (8, 0), service_type=ServiceType.VACCINATION),
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert parse_datetime(body["scheduled_end"]) == at(day, 8, 15)  # vacunación: 15 min


def test_la_solicitud_avisa_a_la_recepcion_por_correo(
    settings, mailoutbox, django_capture_on_commit_callbacks, owner_client, pet, vet, room
):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    recepcionista = accounts.create_user(
        email="recep@vetcare.co",
        password=PASSWORD,
        first_name="Recep",
        last_name="Cionista",
        roles=[RoleName.RECEPTIONIST],
    )
    segunda_recepcionista = accounts.create_user(
        email="recep2@vetcare.co",
        password=PASSWORD,
        first_name="Otra",
        last_name="Recepcionista",
        roles=[RoleName.RECEPTIONIST],
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    with django_capture_on_commit_callbacks(execute=True):
        response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 201

    # FR_31, BR_21: la recepción recibe la notificación de la nueva solicitud (tras el commit).
    # Privacidad: un solo mensaje con las recepcionistas en bcc (nadie ve las demás
    # direcciones) y sin la cédula del propietario en el cuerpo.
    assert len(mailoutbox) == 1
    correo = mailoutbox[0]
    assert sorted(correo.bcc) == sorted([recepcionista.email, segunda_recepcionista.email])
    assert recepcionista.email not in correo.to
    assert segunda_recepcionista.email not in correo.to
    assert correo.cc == []
    assert "cita pendiente" in correo.subject.lower()
    assert "Firulais" in correo.body
    assert "Laura Gómez" in correo.body
    assert "1020304050" not in correo.body  # la cédula no sale en el correo
    assert "cédula" not in correo.body.lower()
    assert "por asignar" in correo.body  # el veterinario lo asigna la recepción (FR_32)


class _BackendQueFalla(BaseEmailBackend):
    def send_messages(self, messages):
        raise OSError("SMTP no disponible")


def test_un_fallo_del_correo_no_deshace_la_solicitud(
    settings, django_capture_on_commit_callbacks, owner_client, pet, vet, room
):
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

    with django_capture_on_commit_callbacks(execute=True):
        response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 201
    assert Appointment.objects.filter(status=AppointmentStatus.PENDING).count() == 1


def test_sin_recepcionistas_la_solicitud_igual_se_registra(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 201
    assert Appointment.objects.filter(status=AppointmentStatus.PENDING).count() == 1


# --- Validación de la solicitud -----------------------------------------------------------------


def test_la_mascota_debe_ser_del_propietario(owner_client, pet, vet, room):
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

    # Las opciones de mascota se limitan a las del propietario: una mascota ajena da exactamente
    # el mismo error que un id que no existe, sin revelar qué mascotas hay (los id son UUID).
    ajena = owner_client.post(
        APPOINTMENTS, payload(mascota_ajena, day, (10, 0)), format="json"
    )
    inexistente = owner_client.post(
        APPOINTMENTS,
        {**payload(pet, day, (10, 0)), "pet": "00000000-0000-0000-0000-000000000000"},
        format="json",
    )
    assert ajena.status_code == 400
    assert inexistente.status_code == 400
    assert ajena.json() == inexistente.json()
    assert ajena.json()["pet"] == [PET_ERROR["does_not_exist"]]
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
    response = client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


@pytest.mark.parametrize(
    "escenario",
    ["sin_horario", "ocupada", "fuera_de_rejilla", "pasada", "sin_consultorio"],
)
def test_la_franja_debe_ser_una_ofrecida(owner_client, pet, vet, room, escenario):
    day = next_weekday(0)
    if escenario == "sin_horario":
        start = at(day, 10, 0)
    elif escenario == "ocupada":
        add_schedule(vet, day, (8, 0), (12, 0))
        # Otra mascota del mismo dueño ocupa la franja con Ana y el consultorio.
        otra = Pet.objects.create(owner=pet.owner, species=pet.species, name="Luna")
        Appointment.objects.create(
            pet=otra,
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
        # Ayer siempre está en el pasado: next_weekday(0) - 7 cae en hoy cuando hoy es lunes.
        pasada = timezone.localdate() - timedelta(days=1)
        add_schedule(vet, pasada, (8, 0), (12, 0))
        start = at(pasada, 10, 0)
    else:  # sin_consultorio: hay veterinario con horario pero el único consultorio no sirve
        add_schedule(vet, day, (8, 0), (12, 0))
        room.status = RoomStatus.MAINTENANCE
        room.save(update_fields=["status"])
        start = at(day, 10, 0)

    antes = Appointment.objects.count()
    response = owner_client.post(
        APPOINTMENTS,
        payload(pet, start.date(), (start.hour, start.minute)),
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert Appointment.objects.count() == antes


def test_la_franja_se_acepta_si_la_ofrece_cualquier_veterinario(owner_client, pet, room):
    # FR_30 no elige veterinario: basta con que algún veterinario ofrezca la franja.
    otto = accounts.create_user(
        email="otto.paz@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    day = next_weekday(0)
    add_schedule(otto, day, (8, 0), (12, 0))  # solo Otto tiene horario ese día

    response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 201
    assert response.json()["veterinarian"] is None  # la recepción lo asigna al confirmar


def test_no_se_permite_doble_solicitud_de_la_misma_franja(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    primera = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert primera.status_code == 201
    segunda = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert segunda.status_code == 400
    assert segunda.json()["code"] == "business_rule"
    assert Appointment.objects.count() == 1


def test_la_misma_mascota_no_se_cita_dos_veces_en_horarios_solapados(
    owner_client, pet, vet, room
):
    # La misma mascota no puede tener dos citas que se solapen, sin importar la duración de
    # cada servicio: 10:00 (consulta general, 30 min) choca con 10:15 (vacunación, 15 min).
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    primera = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert primera.status_code == 201  # 10:00–10:30

    # 10:15 con vacunación (15 min) solapa la cita pendiente 10:00–10:30.
    solapada = owner_client.post(
        APPOINTMENTS,
        payload(pet, day, (10, 15), service_type=ServiceType.VACCINATION),
        format="json",
    )
    assert solapada.status_code == 400
    assert solapada.json()["code"] == "business_rule"
    assert "ya tiene una cita" in solapada.json()["detail"]

    # 10:30 no solapa (intervalos semiabiertos): sí se permite.
    tercera = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 30)), format="json")
    assert tercera.status_code == 201
    assert Appointment.objects.count() == 2


def test_la_cita_cancelada_no_bloquea_a_la_mascota(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    Appointment.objects.create(
        pet=pet,
        owner=pet.owner,
        veterinarian=vet,
        room=room,
        service_type=ServiceType.GENERAL_CONSULTATION,
        scheduled_start=at(day, 10, 0),
        scheduled_end=at(day, 10, 30),
        status=AppointmentStatus.CANCELLED,
    )

    response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 201


@pytest.mark.parametrize("estado", [PetStatus.INACTIVE, PetStatus.DECEASED])
def test_no_se_solicita_cita_para_mascota_no_activa(owner_client, pet, vet, room, estado):
    pet.status = estado
    pet.save(update_fields=["status"])
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert not Appointment.objects.exists()


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("service_type", "SPA"),
        ("pet", "no-es-uuid"),
    ],
)
def test_campos_invalidos(owner_client, pet, vet, campo, valor):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    data = payload(pet, day, (10, 0))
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

    response = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert response.status_code == 201

    despues = get_slots(owner_client, day).json()
    assert at(day, 10, 0) not in [parse_datetime(s["start"]) for s in despues["slots"]]


def test_segunda_solicitud_en_la_misma_franja_no_cabe_sin_consultorio(
    owner_client, owner_login, pet, vet, room
):
    # Regla de capacidad de T24: con 1 consultorio y 2 veterinarios libres a las 10:00, la
    # primera solicitud pendiente ya reservó el único consultorio (needs_room) y un
    # veterinario (needs_vet); un segundo propietario que pida la misma franja no cabe y se
    # rechaza en vez de sobre-reservar.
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

    primera = owner_client.post(APPOINTMENTS, payload(pet, day, (10, 0)), format="json")
    assert primera.status_code == 201

    otro_client = login_client(otro_login.user)
    segunda = otro_client.post(
        APPOINTMENTS, payload(mascota_otro, day, (10, 0)), format="json"
    )
    assert segunda.status_code == 400
    assert segunda.json()["code"] == "business_rule"
    assert Appointment.objects.count() == 1


# --- Bloqueo de la agenda (capacidad compartida entre veterinarios) ---------------------------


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


def test_lock_agenda_fuera_de_transaccion_falla_ruidoso(monkeypatch):
    # Fuera de transaction.atomic el bloqueo se liberaría al terminar la sentencia y nadie
    # se enteraría; el error debe ser ruidoso porque T26 llamará lock_agenda desde otros sitios.
    # Se simula la conexión sin transacción en vez de usar django_db(transaction=True), que
    # vaciaría todas las tablas (incluida la semilla de las migraciones) al terminar la prueba.
    from apps.scheduling import services

    class _ConexionSinTransaccion:
        in_atomic_block = False

    monkeypatch.setattr(services, "connection", _ConexionSinTransaccion())
    with pytest.raises(RuntimeError, match="transaction.atomic"):
        services.lock_agenda(next_weekday(0))
