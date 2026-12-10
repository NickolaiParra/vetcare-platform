"""Pruebas del cálculo de franjas disponibles (T24, FR_38, BR_18)."""

from datetime import datetime, time, timedelta

import pytest
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Owner, Pet, Species
from apps.scheduling.models import (
    Appointment,
    AppointmentStatus,
    Room,
    RoomStatus,
    ServiceType,
    VeterinarianSchedule,
    VeterinarianTimeOff,
)

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
SLOTS = "/api/scheduling/available-slots/"


def client_for(*roles):
    user = accounts.create_user(
        email=f"{'-'.join(roles).lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
        roles=roles,
    )
    client = APIClient()
    tokens = accounts.login(email=user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def owner_client():
    return client_for(RoleName.OWNER)


@pytest.fixture
def receptionist_client():
    return client_for(RoleName.RECEPTIONIST)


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
def pet():
    owner = Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")
    perro = Species.objects.get(species_name="Perro")
    return Pet.objects.create(owner=owner, species=perro, name="Firulais")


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


def add_time_off(vet, day, start, end):
    VeterinarianTimeOff.objects.create(
        veterinarian=vet, start_at=at(day, *start), end_at=at(day, *end), reason="Ausencia"
    )


def add_appointment(
    pet, day, start, end, *, veterinarian=None, room=None, status=AppointmentStatus.CONFIRMED
):
    return Appointment.objects.create(
        pet=pet,
        owner=pet.owner,
        veterinarian=veterinarian,
        room=room,
        service_type=ServiceType.GENERAL_CONSULTATION,
        scheduled_start=at(day, *start),
        scheduled_end=at(day, *end),
        status=status,
    )


def slot_starts(body):
    return [parse_datetime(slot["start"]) for slot in body["slots"]]


def expected_starts(day, blocks, duration_minutes=30, now=None):
    """Franjas esperadas a partir de bloques de horario [(hora_inicio, hora_fin), ...]."""
    now = now or timezone.now()
    starts = []
    for start_hour, end_hour in blocks:
        cursor = at(day, *start_hour)
        end = at(day, *end_hour)
        while cursor + timedelta(minutes=duration_minutes) <= end:
            if cursor >= now:
                starts.append(cursor)
            cursor += timedelta(minutes=duration_minutes)
    return sorted(starts)


# --- Permisos (FR_38: propietario o recepción) --------------------------------------------


@pytest.mark.parametrize("role", [RoleName.OWNER, RoleName.RECEPTIONIST])
def test_el_propietario_y_la_recepcionista_ven_las_franjas(role):
    day = next_weekday(0)
    client = client_for(role)
    response = client.get(SLOTS, {"date": day.isoformat()})
    assert response.status_code == 200


@pytest.mark.parametrize(
    "role", [RoleName.ADMINISTRATOR, RoleName.VETERINARIAN, RoleName.ASSISTANT]
)
def test_los_demas_roles_no_ven_las_franjas(role):
    client = client_for(role)
    response = client.get(SLOTS, {"date": next_weekday(0).isoformat()})
    assert response.status_code == 403


def test_sin_sesion_no_hay_acceso():
    assert APIClient().get(SLOTS, {"date": next_weekday(0).isoformat()}).status_code == 401


# --- Cálculo de franjas (FR_38, BR_18) ------------------------------------------------------


def test_franjas_dentro_del_horario_semanal(owner_client, receptionist_client, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    response = owner_client.get(SLOTS, {"date": day.isoformat()})
    assert response.status_code == 200
    body = response.json()
    assert body["date"] == day.isoformat()
    assert body["service_type"] is None
    assert body["slot_duration_minutes"] == 30
    assert slot_starts(body) == expected_starts(day, [((8, 0), (12, 0))])

    first = body["slots"][0]
    assert first["veterinarian"] == str(vet.id)
    assert first["veterinarian_name"] == "Ana Ruiz"
    assert parse_datetime(first["start"]) == at(day, 8, 0)
    assert parse_datetime(first["end"]) == at(day, 8, 30)
    # El propietario no ve los consultorios (FR_36): solo la recepción los asigna.
    assert "rooms" not in first

    # La recepción sí ve los consultorios libres de cada franja.
    body_recep = receptionist_client.get(SLOTS, {"date": day.isoformat()}).json()
    first_recep = body_recep["slots"][0]
    assert [r["id"] for r in first_recep["rooms"]] == [room.id]
    assert first_recep["rooms"][0]["room_number_name"] == "Consultorio 1"


def test_la_ausencia_quita_las_franjas(owner_client, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_time_off(vet, day, (9, 0), (10, 0))

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == [
        at(day, 8, 0),
        at(day, 8, 30),
        at(day, 10, 0),
        at(day, 10, 30),
        at(day, 11, 0),
        at(day, 11, 30),
    ]


def test_la_cita_quita_la_franja_y_la_cancelada_no(owner_client, vet, room, pet):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_appointment(pet, day, (8, 30), (9, 0), veterinarian=vet, room=room)
    add_appointment(
        pet, day, (10, 0), (10, 30), veterinarian=vet, room=room, status=AppointmentStatus.CANCELLED
    )

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    starts = slot_starts(body)
    assert at(day, 8, 30) not in starts  # ocupada por la cita confirmada
    assert at(day, 10, 0) in starts  # la cancelada libera la franja
    assert len(starts) == 7


def test_sin_consultorio_libre_no_hay_franja(owner_client, vet, room, pet):
    otro_vet = accounts.create_user(
        email="otto.paz@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    # Otro veterinario ocupa el único consultorio de 10:00 a 10:30.
    add_appointment(pet, day, (10, 0), (10, 30), veterinarian=otro_vet, room=room)

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    starts = slot_starts(body)
    assert at(day, 10, 0) not in starts
    assert len(starts) == 7


def test_con_dos_consultorios_la_franja_sigue_con_el_libre(receptionist_client, vet, room, pet):
    room2 = Room.objects.create(room_number_name="Consultorio 2", location="Planta alta")
    otro_vet = accounts.create_user(
        email="otto.paz2@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_appointment(pet, day, (10, 0), (10, 30), veterinarian=otro_vet, room=room)

    body = receptionist_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == expected_starts(day, [((8, 0), (12, 0))])
    slot_10 = next(s for s in body["slots"] if parse_datetime(s["start"]) == at(day, 10, 0))
    assert [r["id"] for r in slot_10["rooms"]] == [room2.id]


def test_consultorio_en_mantenimiento_no_se_ofrece(owner_client, vet, room):
    room.status = RoomStatus.MAINTENANCE
    room.save(update_fields=["status"])
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert body["slots"] == []


def test_consultorio_ocupado_ahora_sigue_ofreciendose(owner_client, vet, room):
    # OCCUPIED solo indica uso actual; no saca el consultorio de las franjas futuras.
    room.status = RoomStatus.OCCUPIED
    room.save(update_fields=["status"])
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (9, 0))

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == expected_starts(day, [((8, 0), (9, 0))])


def test_varios_bloques_de_horario_el_mismo_dia(owner_client, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (10, 0))
    add_schedule(vet, day, (14, 0), (16, 0))

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == expected_starts(day, [((8, 0), (10, 0)), ((14, 0), (16, 0))])


def test_bloques_solapados_no_duplican_franjas(owner_client, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (10, 0))
    add_schedule(vet, day, (9, 0), (11, 0))

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    starts = slot_starts(body)
    assert starts == expected_starts(day, [((8, 0), (11, 0))])
    assert len(starts) == len(set(starts))


def test_sin_horario_ese_dia_no_hay_franjas(owner_client, vet, room):
    add_schedule(vet, next_weekday(0), (8, 0), (12, 0))
    day = next_weekday(1)
    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert body["slots"] == []


def test_la_franja_debe_caber_completa_en_el_intervalo_libre(owner_client, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (8, 45))  # solo cabe una franja de 30 min

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == [at(day, 8, 0)]


def test_no_se_ofrecen_franjas_pasadas(owner_client, vet, room):
    today = timezone.localdate()
    add_schedule(vet, today, (0, 0), (23, 59))

    body = owner_client.get(SLOTS, {"date": today.isoformat()}).json()
    starts = slot_starts(body)
    now = timezone.now()
    assert starts
    assert all(start >= now for start in starts)
    gaps = [starts[i + 1] - starts[i] for i in range(len(starts) - 1)]
    assert all(gap == timedelta(minutes=30) for gap in gaps)


def test_los_inicios_no_se_desplazan_con_una_cita_corta(owner_client, vet, room, pet):
    # Bloque 08:00–10:00 y cita de 15 min a las 08:00: con inicios fijos desde el inicio del
    # bloque, las franjas de 30 min son 08:30, 09:00 y 09:30 (no 08:15, 08:45, 09:15).
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (10, 0))
    add_appointment(pet, day, (8, 0), (8, 15), veterinarian=vet, room=room)

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == [at(day, 8, 30), at(day, 9, 0), at(day, 9, 30)]


def test_los_inicios_no_se_desplazan_con_una_ausencia_rara(owner_client, vet, room):
    # Ausencia que termina a las 09:10: la franja de 09:00 queda descartada y la siguiente es 09:30.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (10, 0))
    add_time_off(vet, day, (8, 0), (9, 10))

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == [at(day, 9, 30)]


def test_la_rejilla_sigue_el_inicio_del_bloque(owner_client, vet, room):
    # Bloque que empieza a las 08:10: los inicios son 08:10, 08:40, 09:10...
    day = next_weekday(0)
    add_schedule(vet, day, (8, 10), (9, 40))

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == [at(day, 8, 10), at(day, 8, 40), at(day, 9, 10)]


# --- Parámetros de consulta -----------------------------------------------------------------


def test_el_tipo_de_servicio_define_la_duracion(owner_client, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))

    body = owner_client.get(
        SLOTS, {"date": day.isoformat(), "service_type": ServiceType.VACCINATION}
    ).json()
    assert body["service_type"] == ServiceType.VACCINATION
    assert body["slot_duration_minutes"] == 15  # la duración la define la clínica, no el cliente
    assert slot_starts(body) == expected_starts(day, [((8, 0), (12, 0))], duration_minutes=15)


@pytest.mark.parametrize("service_type", ["SPA", "30", "GENERAL_CONSULTATION_X"])
def test_tipo_de_servicio_invalido(owner_client, service_type):
    response = owner_client.get(
        SLOTS, {"date": next_weekday(0).isoformat(), "service_type": service_type}
    )
    assert response.status_code == 400


def test_no_se_acepta_duracion_en_minutos(owner_client):
    # El cliente no inventa duraciones: duration_minutes ya no es un parámetro válido.
    response = owner_client.get(
        SLOTS, {"date": next_weekday(0).isoformat(), "duration_minutes": 1}
    )
    assert response.status_code == 200
    assert response.json()["slot_duration_minutes"] == 30  # se ignora y usa la estándar


def test_la_fecha_es_obligatoria(owner_client):
    assert owner_client.get(SLOTS).status_code == 400


def test_fecha_invalida(owner_client):
    response = owner_client.get(SLOTS, {"date": "2026-13-40"})
    assert response.status_code == 400


def test_filtrar_por_veterinario(owner_client, vet, room):
    otro_vet = accounts.create_user(
        email="otto.paz3@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (10, 0))
    add_schedule(otro_vet, day, (14, 0), (16, 0))

    todas = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert {s["veterinarian"] for s in todas["slots"]} == {str(vet.id), str(otro_vet.id)}

    de_ana = owner_client.get(SLOTS, {"date": day.isoformat(), "veterinarian": str(vet.id)}).json()
    assert slot_starts(de_ana) == expected_starts(day, [((8, 0), (10, 0))])
    assert {s["veterinarian"] for s in de_ana["slots"]} == {str(vet.id)}


def test_el_filtro_de_veterinario_solo_acepta_veterinarios(owner_client, vet):
    recepcionista = accounts.create_user(
        email="recep3@vetcare.co",
        password=PASSWORD,
        first_name="Recep",
        last_name="Cionista",
        roles=[RoleName.RECEPTIONIST],
    )
    response = owner_client.get(
        SLOTS, {"date": next_weekday(0).isoformat(), "veterinarian": str(recepcionista.id)}
    )
    assert response.status_code == 400


def test_la_recepcionista_tambien_consulta_las_franjas(receptionist_client, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (9, 0))
    body = receptionist_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == expected_starts(day, [((8, 0), (9, 0))])


# --- Servicio directo ------------------------------------------------------------------------


def test_el_servicio_devuelve_franjas_ordenadas(vet, room):
    from apps.scheduling import services

    otro_vet = accounts.create_user(
        email="otto.paz4@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (10, 0))
    add_schedule(otro_vet, day, (8, 0), (9, 0))

    slots = services.available_slots(day=day)
    assert len(slots) == 6  # 4 de Ana (08:00–10:00) y 2 de Otto (08:00–09:00)
    assert [s.start for s in slots] == sorted(s.start for s in slots)
    assert sum(s.veterinarian == vet for s in slots) == 4
    assert sum(s.veterinarian == otro_vet for s in slots) == 2
    assert all(s.rooms == (room,) for s in slots)
    assert all(s.end - s.start == services.DEFAULT_SLOT_DURATION for s in slots)

    de_ana = services.available_slots(day=day, veterinarian=vet)
    assert {s.veterinarian for s in de_ana} == {vet}


# --- Solicitudes pendientes sin asignar (FR_30, BR_16) --------------------------------------


def _otro_vet(email):
    return accounts.create_user(
        email=email,
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )


def test_solicitud_pendiente_sin_asignar_agota_la_capacidad(owner_client, vet, room, pet):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    # Solicitud en línea de un propietario: sin veterinario ni consultorio (FR_30, BR_16).
    add_appointment(pet, day, (10, 0), (10, 30), status=AppointmentStatus.PENDING)

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    starts = slot_starts(body)
    assert at(day, 10, 0) not in starts  # 1 veterinario libre y 1 consultorio libre no bastan
    assert len(starts) == 7


def test_solicitud_pendiente_cancelada_no_reserva_capacidad(owner_client, vet, room, pet):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_appointment(
        pet, day, (10, 0), (10, 30), status=AppointmentStatus.CANCELLED
    )

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    assert slot_starts(body) == expected_starts(day, [((8, 0), (12, 0))])


def test_con_dos_veterinarios_y_dos_consultorios_la_franja_sigue(owner_client, vet, room, pet):
    otro_vet = _otro_vet("otto.paz5@vetcare.co")
    Room.objects.create(room_number_name="Consultorio 2", location="Planta alta")
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otro_vet, day, (8, 0), (12, 0))
    add_appointment(pet, day, (10, 0), (10, 30), status=AppointmentStatus.PENDING)

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    # 2 veterinarios libres > 1 solicitud y 2 consultorios libres > 1 solicitud: se ofrece.
    assert len(body["slots"]) == 16
    assert at(day, 10, 0) in slot_starts(body)
    assert {s["veterinarian"] for s in body["slots"]} == {str(vet.id), str(otro_vet.id)}


def test_un_solo_consultorio_libre_no_alcanza_para_la_solicitud(owner_client, vet, room, pet):
    otro_vet = _otro_vet("otto.paz6@vetcare.co")
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_schedule(otro_vet, day, (8, 0), (12, 0))
    add_appointment(pet, day, (10, 0), (10, 30), status=AppointmentStatus.PENDING)

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    starts = slot_starts(body)
    # Hay 2 veterinarios libres, pero solo 1 consultorio libre: la franja ya no se ofrece.
    assert at(day, 10, 0) not in starts
    assert len(starts) == 14


def test_un_solo_veterinario_libre_no_alcanza_para_la_solicitud(owner_client, vet, room, pet):
    Room.objects.create(room_number_name="Consultorio 2", location="Planta alta")
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_appointment(pet, day, (10, 0), (10, 30), status=AppointmentStatus.PENDING)

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    starts = slot_starts(body)
    # Hay 2 consultorios libres, pero solo 1 veterinario libre: la franja ya no se ofrece.
    assert at(day, 10, 0) not in starts
    assert len(starts) == 7


def test_cita_pendiente_con_veterinario_y_consultorio_bloquea_su_franja(
    owner_client, vet, room, pet
):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_appointment(
        pet, day, (10, 0), (10, 30), veterinarian=vet, room=room, status=AppointmentStatus.PENDING
    )

    body = owner_client.get(SLOTS, {"date": day.isoformat()}).json()
    starts = slot_starts(body)
    assert at(day, 10, 0) not in starts
    assert len(starts) == 7


# --- Primitivas reutilizables (FR_30, FR_32, FR_36, FR_40, BR_18, BR_19) ----------------------


def test_free_intervals_del_veterinario_en_el_dia(vet, pet):
    from apps.scheduling import services

    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_time_off(vet, day, (9, 0), (10, 0))
    add_appointment(pet, day, (11, 0), (11, 30), veterinarian=vet, room=Room.objects.create(
        room_number_name="Consultorio X"
    ))

    assert services.free_intervals(vet, day) == [
        (at(day, 8, 0), at(day, 9, 0)),
        (at(day, 10, 0), at(day, 11, 0)),
        (at(day, 11, 30), at(day, 12, 0)),
    ]


def test_free_intervals_con_ausencia_que_cruza_medianoche(vet):
    from apps.scheduling import services

    day = next_weekday(0)
    add_schedule(vet, day, (0, 0), (12, 0))
    ayer = day - timedelta(days=1)
    VeterinarianTimeOff.objects.create(
        veterinarian=vet, start_at=at(ayer, 22, 0), end_at=at(day, 9, 0), reason="Turno"
    )

    assert services.free_intervals(vet, day) == [(at(day, 9, 0), at(day, 12, 0))]


def test_free_rooms_en_un_intervalo(vet, room, pet):
    from apps.scheduling import services

    room2 = Room.objects.create(room_number_name="Consultorio 2")
    day = next_weekday(0)
    add_appointment(pet, day, (10, 0), (10, 30), veterinarian=vet, room=room)

    assert [r.pk for r in services.free_rooms(at(day, 10, 0), at(day, 10, 30))] == [room2.pk]
    assert {r.pk for r in services.free_rooms(at(day, 10, 30), at(day, 11, 0))} == {
        room.pk,
        room2.pk,
    }


def test_free_rooms_solo_excluye_mantenimiento(vet, pet):
    from apps.scheduling import services

    ocupado = Room.objects.create(room_number_name="Consultorio 1", status=RoomStatus.OCCUPIED)
    mantenimiento = Room.objects.create(
        room_number_name="Consultorio 2", status=RoomStatus.MAINTENANCE
    )
    day = next_weekday(0)

    rooms = services.free_rooms(at(day, 10, 0), at(day, 10, 30))
    assert [r.pk for r in rooms] == [ocupado.pk]  # OCCUPIED no saca el consultorio; MAINTENANCE sí
    assert mantenimiento.pk not in {r.pk for r in rooms}


def test_is_slot_available(vet, room, pet):
    from apps.scheduling import services

    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_time_off(vet, day, (9, 0), (10, 0))
    add_appointment(pet, day, (10, 30), (11, 0), veterinarian=vet, room=room)

    assert services.is_slot_available(vet, at(day, 8, 0), at(day, 8, 30)) is True
    assert services.is_slot_available(vet, at(day, 8, 30), at(day, 9, 0)) is True
    # libre pero fuera de la rejilla fija:
    assert services.is_slot_available(vet, at(day, 8, 15), at(day, 8, 45)) is False
    assert services.is_slot_available(vet, at(day, 9, 0), at(day, 9, 30)) is False  # ausencia
    assert services.is_slot_available(vet, at(day, 10, 0), at(day, 10, 30)) is True
    assert services.is_slot_available(vet, at(day, 10, 15), at(day, 10, 45)) is False  # solapa cita
    assert services.is_slot_available(vet, at(day, 10, 30), at(day, 11, 0)) is False  # la cita
    assert services.is_slot_available(vet, at(day, 11, 0), at(day, 11, 30)) is True
    assert services.is_slot_available(vet, at(day, 12, 0), at(day, 12, 30)) is False  # sin horario
    assert services.is_slot_available(vet, at(day, 8, 0), at(day, 8, 0)) is False  # intervalo vacío


def test_is_slot_available_otro_dia(vet):
    from apps.scheduling import services

    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    otro_dia = next_weekday(1)

    assert services.is_slot_available(vet, at(day, 8, 0), at(day, 8, 30)) is True
    assert services.is_slot_available(vet, at(otro_dia, 8, 0), at(otro_dia, 8, 30)) is False


# --- Número fijo de consultas (NFR_10) -------------------------------------------------------


def test_el_listado_carga_los_datos_en_cinco_consultas(django_assert_num_queries, vet, room, pet):
    from apps.scheduling import services

    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    add_time_off(vet, day, (9, 0), (10, 0))
    add_appointment(pet, day, (10, 0), (10, 30), veterinarian=vet, room=room)
    add_appointment(pet, day, (11, 0), (11, 30), status=AppointmentStatus.PENDING)

    # Veterinarios, horarios del día, ausencias del día, citas del día y consultorios:
    # 5 consultas fijas sin importar cuántas franjas resulten.
    with django_assert_num_queries(5):
        slots = services.available_slots(day=day)

    # 08:00, 08:30 y 10:30 libres; 11:00 queda fuera por la solicitud pendiente sin asignar.
    assert [s.start for s in slots] == [
        at(day, 8, 0),
        at(day, 8, 30),
        at(day, 10, 30),
        at(day, 11, 30),
    ]
