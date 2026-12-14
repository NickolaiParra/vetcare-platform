"""Pruebas de la gestión de citas en recepción (T26, US_RECEPTIONIST_02, FR_32–36, BR_17, BR_20)."""
from datetime import datetime, time, timedelta

import pytest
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


def offered_at(client, day, start):
    """Lo que el listado le ofrece a la recepción a esa hora (FR_35):
    ``{id del veterinario: {ids de los consultorios libres}}``."""
    return {
        slot["veterinarian"]: {r["id"] for r in slot["rooms"]}
        for slot in get_slots(client, day).json()["slots"]
        if parse_datetime(slot["start"]) == start
    }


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
    assert client.post(f"{APPOINTMENTS}{cita.pk}/assign/", {}, format="json").status_code == 403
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


def test_listar_rechaza_un_estado_que_no_existe(recep_client, pet):
    # Un estado mal escrito es un 400, no un listado vacío que parezca «no hay citas».
    make_appointment(pet, next_weekday(0), (10, 0))
    response = recep_client.get(APPOINTMENTS, {"status": "PENDIENTE"})
    assert response.status_code == 400
    assert "status" in response.json()


def test_listar_muestra_nombres_de_propietario_veterinario_y_consultorio(
    recep_client, pet, vet, room
):
    # La agenda de recepción (T27) lee estos nombres directamente del listado.
    day = next_weekday(0)
    pendiente = make_appointment(pet, day, (10, 0))
    confirmada = make_appointment(pet, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                                     veterinarian=vet, room=room)

    body = {c["id"]: c for c in recep_client.get(APPOINTMENTS).json()["results"]}
    assert body[str(pendiente.pk)]["owner_name"] == pet.owner.get_full_name()
    assert body[str(pendiente.pk)]["veterinarian_name"] is None
    assert body[str(pendiente.pk)]["room_name"] is None
    assert body[str(confirmada.pk)]["veterinarian_name"] == vet.get_full_name()
    assert body[str(confirmada.pk)]["room_name"] == room.room_number_name


def test_listar_por_dia_usa_la_hora_local_de_la_clinica(recep_client, pet, vet, room):
    # La agenda diaria (T27) pide solo las citas que empiezan ese día en hora local: no las del
    # día anterior a las 23:30 ni las del siguiente a las 00:00, sea cual sea su estado.
    day = next_weekday(0)
    otra_mascota = Pet.objects.create(owner=pet.owner, species=pet.species, name="Rocky")
    make_appointment(pet, day - timedelta(days=1), (23, 30))
    temprano = make_appointment(pet, day, (0, 0), status=AppointmentStatus.CANCELLED)
    pendiente = make_appointment(otra_mascota, day, (10, 0))
    confirmada = make_appointment(pet, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                                  veterinarian=vet, room=room)
    make_appointment(pet, day + timedelta(days=1), (0, 0))

    del_dia = recep_client.get(APPOINTMENTS, {"date": day.isoformat()})
    assert del_dia.status_code == 200
    assert [c["id"] for c in del_dia.json()["results"]] == [
        str(temprano.pk), str(pendiente.pk), str(confirmada.pk)
    ]

    # Se combina con el estado.
    pendientes = recep_client.get(APPOINTMENTS, {"date": day.isoformat(), "status": "PENDING"})
    assert [c["id"] for c in pendientes.json()["results"]] == [str(pendiente.pk)]

    # Una fecha mal escrita es un 400, no un listado vacío.
    response = recep_client.get(APPOINTMENTS, {"date": "14/12/2026"})
    assert response.status_code == 400
    assert "date" in response.json()


# --- Mis citas del propietario en el portal (T27) -----------------------------------------------


def test_el_propietario_lista_solo_sus_citas(owner_login, pet, vet, room, recep_client):
    day = next_weekday(0)
    mia = make_appointment(pet, day, (10, 0))
    confirmada = make_appointment(pet, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                                     veterinarian=vet, room=room)
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    make_appointment(otra_mascota, day, (12, 0))  # cita ajena: no debe aparecer

    client = login_client(owner_login.user)
    response = client.get(f"{APPOINTMENTS}mine/")
    assert response.status_code == 200
    ids = {cita["id"] for cita in response.json()["results"]}
    assert ids == {str(mia.pk), str(confirmada.pk)}

    pendientes = client.get(f"{APPOINTMENTS}mine/", {"status": "PENDING"}).json()
    assert [cita["id"] for cita in pendientes["results"]] == [str(mia.pk)]

    # El filtro por día también vale en Mis citas, sin dejar de filtrar por propietario: la cita
    # ajena de ese día y la propia de otro día no salen.
    make_appointment(pet, day + timedelta(days=1), (10, 0))
    del_dia = client.get(f"{APPOINTMENTS}mine/", {"date": day.isoformat()}).json()
    assert {cita["id"] for cita in del_dia["results"]} == {str(mia.pk), str(confirmada.pk)}

    # La recepción no puede usar "mine" y sin sesión es 401.
    assert recep_client.get(f"{APPOINTMENTS}mine/").status_code == 403
    assert APIClient().get(f"{APPOINTMENTS}mine/").status_code == 401


def test_mine_sin_ficha_de_propietario():
    user = accounts.create_user(
        email="suelto@vetcare.co", password=PASSWORD, first_name="Suelto", last_name="Sin",
        roles=[RoleName.OWNER],
    )
    response = login_client(user).get(f"{APPOINTMENTS}mine/")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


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


def test_confirmar_actualiza_el_listado_de_franjas(recep_client, pet, vet, room, room2):
    # FR_35, BR_20: al confirmar, el listado de la recepción refleja la asignación. Antes, la
    # solicitud sin asignar solo reserva capacidad (un veterinario y un consultorio cualquiera)
    # y la franja se ofrece con los dos; después, Ana y el consultorio 1 quedan ocupados.
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0))
    assert offered_at(recep_client, day, at(day, 10, 0)) == {
        str(vet.id): {room.id, room2.id},
        str(otto.id): {room.id, room2.id},
    }

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 200

    assert offered_at(recep_client, day, at(day, 10, 0)) == {str(otto.id): {room2.id}}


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


def test_el_servicio_solo_asigna_veterinarios_activos(pet, vet, room, recep):
    # Quien llame al servicio sin pasar por el serializer recibe un mensaje propio de la
    # asignación (no el de los horarios de FR_37).
    from apps.accounts.services import BusinessRuleError
    from apps.scheduling import services

    cita = make_appointment(pet, next_weekday(0), (10, 0))
    vet.is_active = False
    vet.save(update_fields=["is_active"])
    for no_asignable in (recep, vet):
        with pytest.raises(BusinessRuleError, match="veterinario activo"):
            services.confirm_appointment(
                appointment_id=cita.pk, veterinarian=no_asignable, room=room
            )


@pytest.mark.parametrize("accion", ["confirm", "reschedule"])
def test_mascota_inactiva_solo_se_puede_cancelar(recep_client, pet, vet, room, accion):
    # Como al solicitarla (T25), la cita de una mascota que ya no está activa no se confirma
    # ni se reprograma; sí se puede cancelar.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    if accion == "confirm":
        cita = make_appointment(pet, day, (10, 0))
        body = {"veterinarian": str(vet.id), "room": room.id}
    else:
        cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                                veterinarian=vet, room=room)
        body = {"scheduled_start": at(day, 11, 0).isoformat()}
    pet.status = PetStatus.DECEASED
    pet.save(update_fields=["status"])
    estado_antes = cita.status

    response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/{accion}/", body, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert "activa" in response.json()["detail"]
    cita.refresh_from_db()
    assert cita.status == estado_antes
    assert cita.scheduled_start == at(day, 10, 0)

    response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == AppointmentStatus.CANCELLED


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


# --- Asignar / reasignar veterinario y consultorio (FR_36, BR_17) --------------------------------


@pytest.fixture
def room2():
    return Room.objects.create(room_number_name="Consultorio 2", location="Segundo piso")


def make_otto():
    otto = accounts.create_user(
        email="otto.paz@vetcare.co", password=PASSWORD, first_name="Otto", last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    return otto


def make_other_pet(pet):
    """Mascota de otro propietario, para ocupar veterinarios y consultorios con otras citas."""
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    return Pet.objects.create(owner=otro.user.owner_profile, species=pet.species, name="Rocky")


def test_asignar_reasigna_consultorio_sin_cambiar_la_franja(recep_client, pet, vet, room, room2):
    # Caso: el consultorio asignado entra en mantenimiento; se reasigna otro sin mover la cita.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    room.status = RoomStatus.MAINTENANCE
    room.save(update_fields=["status"])

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"room": room2.id}, format="json"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["room"] == room2.id
    assert body["veterinarian"] == str(vet.id)  # el veterinario se conserva
    assert parse_datetime(body["scheduled_start"]) == at(day, 10, 0)  # la franja no cambia
    assert body["status"] == AppointmentStatus.CONFIRMED


def test_asignar_actualiza_los_consultorios_del_listado(recep_client, pet, vet, room, room2):
    # FR_35, BR_20: al cambiar de consultorio, el listado de la recepción muestra libre el que
    # se soltó y ocupado el que se tomó (los consultorios de cada franja son lo que la
    # recepción usa para asignar, FR_36).
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    assert offered_at(recep_client, day, at(day, 10, 0)) == {str(otto.id): {room2.id}}

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"room": room2.id}, format="json"
    )
    assert response.status_code == 200

    assert offered_at(recep_client, day, at(day, 10, 0)) == {str(otto.id): {room.id}}


def test_asignar_reasigna_veterinario(recep_client, pet, vet, room):
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"veterinarian": str(otto.id)}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["veterinarian"] == str(otto.id)
    assert response.json()["room"] == room.id


def test_asignar_rechaza_veterinario_ocupado(recep_client, pet, vet, room):
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    make_appointment(otra_mascota, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=Room.objects.create(
                                room_number_name="Consultorio 2"))

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"veterinarian": str(otto.id)}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


def test_asignar_rechaza_si_no_se_envia_nada(recep_client, pet, vet, room):
    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/assign/", {}, format="json")
    assert response.status_code == 400  # validación del serializer


def test_asignar_rechaza_cita_cancelada(recep_client, pet, vet, room, room2):
    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CANCELLED,
                            veterinarian=vet, room=room)
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"room": room2.id}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


def test_asignar_solo_consultorio_no_revalida_la_franja_del_veterinario(
    recep_client, pet, vet, room, room2
):
    # El horario del veterinario se editó después de confirmar (el bloque empieza a las 8:15:
    # las 10:00 ya no están en su rejilla), pero cambiar solo el consultorio no revalida al
    # veterinario: la franja sigue siendo suya y el consultorio que ya tenía, suyo.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    schedule = VeterinarianSchedule.objects.get(veterinarian=vet, day_of_week=day.weekday())
    schedule.start_time = time(8, 15)
    schedule.save(update_fields=["start_time"])

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"room": room2.id}, format="json"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["room"] == room2.id
    assert body["veterinarian"] == str(vet.id)
    assert parse_datetime(body["scheduled_start"]) == at(day, 10, 0)


def test_asignar_veterinario_cuya_rejilla_no_alinea_la_franja_se_rechaza(
    recep_client, pet, vet, room
):
    # Limitación deliberada: al cambiar de veterinario la franja debe caer en su rejilla fija;
    # un bloque que empieza a las 8:15 no ofrece las 10:00 con franjas de 30 min.
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 15), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"veterinarian": str(otto.id)}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    cita.refresh_from_db()
    assert cita.veterinarian_id == vet.id


def test_asignar_solo_veterinario_en_pendiente_la_deja_pendiente_y_reserva_el_consultorio(
    recep_client, pet, vet, room, room2
):
    # Asignar solo el veterinario a una solicitud pendiente es un estado intermedio previsto:
    # queda PENDING con veterinario y sin consultorio, available_slots le reserva solo el
    # consultorio que le falta y confirm después asigna ambos y pasa a CONFIRMED.
    from apps.scheduling import services

    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0))  # PENDING, sin veterinario ni consultorio

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"veterinarian": str(vet.id)}, format="json"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == AppointmentStatus.PENDING
    assert body["veterinarian"] == str(vet.id)
    assert body["room"] is None

    # El veterinario asignado ya cuenta como ocupado en esa franja...
    assert not services.is_slot_available(vet, at(day, 10, 0), at(day, 10, 30))
    # ...pero la solicitud sigue reservando solo un consultorio: con dos consultorios la franja
    # sigue ofreciéndose para el otro veterinario.
    assert services.is_slot_available(otto, at(day, 10, 0), at(day, 10, 30))

    # Confirm después le asigna el consultorio y confirma la cita.
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["status"] == AppointmentStatus.CONFIRMED
    assert response.json()["room"] == room.id


# --- Reprogramar y reasignar (FR_33 + FR_36): en dos llamadas o en una sola ----------------------


def test_reprogramar_y_luego_reasignar_el_consultorio(recep_client, pet, vet, room, room2):
    # A las 11:00 el consultorio 1 está ocupado por otra cita: reprogramar solo falla. Como el
    # consultorio 2 está libre en la franja actual, también funciona en dos llamadas: reasignar
    # el consultorio (assign) y luego reprogramar (reschedule).
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    # A las 11:00 el consultorio 1 está ocupado por otra cita (con Otto).
    make_appointment(otra_mascota, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    # Sin cambiar de consultorio no cabe a las 11:00.
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 11, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 400

    # Reasignar el consultorio sin tocar la franja (assign) y luego reprogramar sí.
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"room": room2.id}, format="json"
    )
    assert response.status_code == 200
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 11, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert parse_datetime(body["scheduled_start"]) == at(day, 11, 0)
    assert body["room"] == room2.id
    assert body["veterinarian"] == str(vet.id)


def test_reasignar_el_veterinario_y_luego_reprogramar(recep_client, pet, vet, room):
    # Cambiar el veterinario (assign) y mover la franja (reschedule) son dos llamadas: la
    # reasignación valida la franja actual para el veterinario nuevo y la reprogramación, la
    # nueva franja para el veterinario resultante.
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"veterinarian": str(otto.id)}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["veterinarian"] == str(otto.id)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 11, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert parse_datetime(body["scheduled_start"]) == at(day, 11, 0)
    assert body["veterinarian"] == str(otto.id)


def test_reprogramar_exige_la_nueva_franja(recep_client, pet, vet, room, room2):
    # En reschedule la nueva franja es obligatoria (FR_33): sin scheduled_start es un 400 de
    # validación aunque se envíe consultorio. Reasignar sin mover la franja es assign (FR_36).
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    for body in ({}, {"room": room2.id}):
        response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/reschedule/", body, format="json")
        assert response.status_code == 400
    cita.refresh_from_db()
    assert cita.scheduled_start == at(day, 10, 0)
    assert cita.room_id == room.id


def test_reprogramar_cambiando_el_consultorio_en_una_sola_llamada(
    recep_client, pet, vet, room, room2
):
    # Callejón sin salida en dos llamadas: el consultorio 1 está ocupado a las 11:00 y el 2 a
    # las 10:00. Ni reprogramar sola ni asignar sola pasan, pero «11:00 en el consultorio 2» es
    # válido: reschedule con room lo valida y lo guarda en una sola operación.
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    otra_mascota = make_other_pet(pet)
    make_appointment(otra_mascota, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room2)
    make_appointment(otra_mascota, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    reschedule = f"{APPOINTMENTS}{cita.pk}/reschedule/"
    once = at(day, 11, 0).isoformat()

    solo_mover = recep_client.post(reschedule, {"scheduled_start": once}, format="json")
    assert solo_mover.status_code == 400
    assert recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"room": room2.id}, format="json"
    ).status_code == 400

    response = recep_client.post(
        reschedule, {"scheduled_start": once, "room": room2.id}, format="json"
    )
    assert response.status_code == 200
    body = response.json()
    assert parse_datetime(body["scheduled_start"]) == at(day, 11, 0)
    assert body["room"] == room2.id
    assert body["veterinarian"] == str(vet.id)  # lo que no se envía se conserva
    assert body["status"] == AppointmentStatus.CONFIRMED

    # FR_35: a las 10:00 Ana y el consultorio 1 vuelven a ofrecerse.
    assert offered_at(recep_client, day, at(day, 10, 0)) == {str(vet.id): {room.id}}


def test_reprogramar_cambiando_el_veterinario_en_una_sola_llamada(recep_client, pet, vet, room,
                                                                 room2):
    # Lo mismo con el veterinario: Ana está ocupada a las 11:00 y Otto a las 10:00.
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    otra_mascota = make_other_pet(pet)
    make_appointment(otra_mascota, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room2)
    make_appointment(otra_mascota, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=vet, room=room2)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    reschedule = f"{APPOINTMENTS}{cita.pk}/reschedule/"
    once = at(day, 11, 0).isoformat()

    solo_mover = recep_client.post(reschedule, {"scheduled_start": once}, format="json")
    assert solo_mover.status_code == 400
    assert recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/assign/", {"veterinarian": str(otto.id)}, format="json"
    ).status_code == 400

    response = recep_client.post(
        reschedule, {"scheduled_start": once, "veterinarian": str(otto.id)}, format="json"
    )
    assert response.status_code == 200
    body = response.json()
    assert parse_datetime(body["scheduled_start"]) == at(day, 11, 0)
    assert body["veterinarian"] == str(otto.id)
    assert body["room"] == room.id


def test_reprogramar_con_consultorio_ocupado_no_cambia_nada(recep_client, pet, vet, room, room2):
    # La franja y el consultorio se validan juntos: si el consultorio pedido está ocupado en la
    # nueva franja, no se guarda ni la franja ni el consultorio.
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    make_appointment(make_other_pet(pet), day, (11, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room2)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/",
        {"scheduled_start": at(day, 11, 0).isoformat(), "room": room2.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert "consultorio" in response.json()["detail"]
    cita.refresh_from_db()
    assert cita.scheduled_start == at(day, 10, 0)
    assert cita.room_id == room.id


def test_reprogramar_rechaza_solo_por_el_consultorio(recep_client, pet, vet, room, room2):
    # A las 11:00 Ana está libre pero el consultorio 1 está ocupado por otra cita: debe fallar
    # la rama del consultorio (_validate_room), no la del veterinario.
    day = next_weekday(0)
    otto = make_otto()
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otto, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    make_appointment(otra_mascota, day, (11, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(day, 11, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert "consultorio" in response.json()["detail"]
    cita.refresh_from_db()
    assert cita.scheduled_start == at(day, 10, 0)  # no cambió


def test_reprogramar_a_otro_dia_toma_los_bloqueos_en_orden_de_fecha(
    recep_client, pet, vet, room, monkeypatch
):
    # Reprogramar a un día anterior: los bloqueos de día deben tomarse en orden de fecha
    # (lunes antes que miércoles), no en el orden en que se leyeron.
    from apps.scheduling import services

    lunes = next_weekday(0)
    miercoles = lunes + timedelta(days=2)
    add_schedule(vet, miercoles, (8, 0), (12, 0))
    add_schedule(vet, lunes, (8, 0), (12, 0))
    cita = make_appointment(pet, miercoles, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)

    bloqueos = []
    real_lock = services.lock_agenda

    def espia(d):
        bloqueos.append(d)
        real_lock(d)

    monkeypatch.setattr(services, "lock_agenda", espia)
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/reschedule/", {"scheduled_start": at(lunes, 10, 0).isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert parse_datetime(response.json()["scheduled_start"]) == at(lunes, 10, 0)
    assert bloqueos == [lunes, miercoles]


# --- Red de seguridad: restricción de exclusión (BR_17) y bloqueo de fila -------------------------


def test_confirm_llega_a_la_restriccion_de_exclusion_del_veterinario(
    recep_client, pet, vet, room, monkeypatch
):
    # Si la comprobación de franja se salta, la restricción de exclusión del veterinario
    # (BR_17) es la que impide la doble reserva: el save lanza IntegrityError y se traduce a
    # 400 business_rule con la fila sin cambios.
    from apps.scheduling import services

    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    room2 = Room.objects.create(room_number_name="Consultorio 2")
    make_appointment(otra_mascota, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=vet, room=room2)
    cita = make_appointment(pet, day, (10, 0))

    monkeypatch.setattr(services, "is_slot_available", lambda *a, **k: True)
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    cita.refresh_from_db()
    assert cita.status == AppointmentStatus.PENDING
    assert cita.veterinarian is None and cita.room is None


def test_confirm_llega_a_la_restriccion_de_exclusion_del_consultorio(
    recep_client, pet, vet, room, monkeypatch
):
    # Igual que la anterior pero el choque es del consultorio: se saltan las dos comprobaciones
    # y la restricción de exclusión del consultorio (BR_17) atrapa la doble reserva.
    from apps.scheduling import services

    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    otto = make_otto()
    add_schedule(otto, day, (8, 0), (12, 0))
    otro = accounts.register_owner(
        email="otro@vetcare.co", password=PASSWORD, first_name="Otro", last_name="Dueño",
        national_id="999888777", accept_terms=True,
    )
    otra_mascota = Pet.objects.create(
        owner=otro.user.owner_profile, species=pet.species, name="Rocky"
    )
    make_appointment(otra_mascota, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                     veterinarian=otto, room=room)
    cita = make_appointment(pet, day, (10, 0))

    monkeypatch.setattr(services, "is_slot_available", lambda *a, **k: True)
    monkeypatch.setattr(services, "free_rooms", lambda *a, **k: [room])
    response = recep_client.post(
        f"{APPOINTMENTS}{cita.pk}/confirm/",
        {"veterinarian": str(vet.id), "room": room.id},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    cita.refresh_from_db()
    assert cita.status == AppointmentStatus.PENDING
    assert cita.room is None


def test_lock_appointment_bloquea_la_fila_en_la_bd(pet, vet, room):
    from django.db import connection, transaction

    from apps.scheduling import services

    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0), status=AppointmentStatus.CONFIRMED,
                            veterinarian=vet, room=room)
    with transaction.atomic():
        locked = services._lock_appointment(cita.pk)
        assert locked.pk == cita.pk
        # El select_for_update deja un RowShareLock sobre la tabla en nuestra sesión.
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT mode FROM pg_locks "
                "WHERE relation = 'appointment'::regclass AND pid = pg_backend_pid()"
            )
            modos = {fila[0] for fila in cursor.fetchall()}
    assert "RowShareLock" in modos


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


def test_la_carrera_responde_409_para_reintentar(recep_client, pet, monkeypatch):
    # La misma carrera vista desde la API: no es una elección inválida (400 business_rule) sino
    # un conflicto con otra recepción, así que es 409 con su propio código y la cita no cambia.
    from apps.scheduling import services

    day = next_weekday(0)
    cita = make_appointment(pet, day, (10, 0))
    otro_dia = day + timedelta(days=7)
    real_lock_agenda = services.lock_agenda

    def lock_agenda_y_mueve(d):
        real_lock_agenda(d)
        Appointment.objects.filter(pk=cita.pk).update(
            scheduled_start=at(otro_dia, 10, 0), scheduled_end=at(otro_dia, 10, 30)
        )

    monkeypatch.setattr(services, "lock_agenda", lock_agenda_y_mueve)
    response = recep_client.post(f"{APPOINTMENTS}{cita.pk}/cancel/", {}, format="json")
    assert response.status_code == 409
    assert response.json()["code"] == "appointment_changed"
    assert "inténtalo de nuevo" in response.json()["detail"]
    cita.refresh_from_db()
    assert cita.status == AppointmentStatus.PENDING
