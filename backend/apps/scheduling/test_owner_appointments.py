"""Pruebas de la autogestión de citas del propietario (T43, US_OWNER_04, FR_40, FR_41, BR_19)."""
# ruff: noqa: F811  (las fixtures importadas se reciben como parámetros)

from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.accounts import services as accounts
from apps.clients.models import Pet, PetStatus
from apps.scheduling.models import Appointment, AppointmentStatus

from .test_reception_appointments import (  # noqa: F401 (fixtures)
    APPOINTMENTS,
    PASSWORD,
    add_schedule,
    at,
    get_slots,
    login_client,
    make_appointment,
    next_weekday,
    owner_login,
    pet,
    recep,
    recep_client,
    room,
    vet,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner_client(owner_login):
    return login_client(owner_login.user)


@pytest.fixture
def other_pet(pet):
    otro = accounts.register_owner(
        email="otro@vetcare.co",
        password=PASSWORD,
        first_name="Otro",
        last_name="Dueño",
        national_id="1099887766",
        accept_terms=True,
    )
    return Pet.objects.create(owner=otro.user.owner_profile, species=pet.species, name="Rocky")


def cancel(client, appointment):
    return client.post(f"{APPOINTMENTS}{appointment.pk}/cancel/", {}, format="json")


def reschedule(client, appointment, start):
    return client.post(
        f"{APPOINTMENTS}{appointment.pk}/reschedule/",
        {"scheduled_start": start.isoformat()},
        format="json",
    )


# --- Cancelar (FR_41) ----------------------------------------------------------------------


def test_el_propietario_cancela_su_cita_y_la_franja_se_libera(
    owner_client, pet, vet, room, recep, recep_client, django_capture_on_commit_callbacks
):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(
        pet, day, (10, 0), status=AppointmentStatus.CONFIRMED, veterinarian=vet, room=room
    )
    assert at(day, 10, 0) not in [
        parse_datetime(s["start"]) for s in get_slots(recep_client, day).json()["slots"]
    ]

    with django_capture_on_commit_callbacks(execute=True):
        response = cancel(owner_client, cita)

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"
    assert at(day, 10, 0) in [
        parse_datetime(s["start"]) for s in get_slots(recep_client, day).json()["slots"]
    ]
    # La recepción recibe el aviso, en bcc.
    assert len(mail.outbox) == 1
    assert "canceló" in mail.outbox[0].subject
    assert recep.email in mail.outbox[0].bcc


def test_el_propietario_no_toca_citas_ajenas(owner_client, other_pet):
    ajena = make_appointment(other_pet, next_weekday(0), (10, 0))
    assert cancel(owner_client, ajena).status_code == 404
    assert reschedule(owner_client, ajena, at(next_weekday(0), 11, 0)).status_code == 404
    ajena.refresh_from_db()
    assert ajena.status == AppointmentStatus.PENDING


def test_el_propietario_no_cambia_citas_pasadas_ni_cerradas(owner_client, pet):
    pasada = make_appointment(pet, timezone.localdate() - timedelta(days=1), (10, 0))
    completada = make_appointment(
        pet, next_weekday(0), (10, 0), status=AppointmentStatus.COMPLETED
    )
    for cita in (pasada, completada):
        response = cancel(owner_client, cita)
        assert response.status_code == 400
        assert response.json()["code"] == "business_rule"


# --- Reprogramar (FR_40, BR_19) ------------------------------------------------------------


def test_el_propietario_reprograma_y_la_cita_vuelve_a_pendiente(
    owner_client, pet, vet, room, recep, django_capture_on_commit_callbacks
):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(
        pet, day, (10, 0), status=AppointmentStatus.CONFIRMED, veterinarian=vet, room=room
    )

    with django_capture_on_commit_callbacks(execute=True):
        response = reschedule(owner_client, cita, at(day, 11, 0))

    assert response.status_code == 200
    body = response.json()
    assert parse_datetime(body["scheduled_start"]) == at(day, 11, 0)
    assert parse_datetime(body["scheduled_end"]) == at(day, 11, 30)
    # La recepción la confirma de nuevo y asigna veterinario y consultorio (BR_16).
    assert body["status"] == "PENDING"
    assert body["veterinarian"] is None
    assert body["room"] is None
    assert "reprogramó" in mail.outbox[0].subject


def test_el_propietario_puede_mover_su_cita_a_una_franja_que_la_toca(owner_client, pet, vet, room):
    # La propia cita no se bloquea a sí misma: 10:00 → 10:15 se cruza con la actual.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0), veterinarian=vet)

    assert reschedule(owner_client, cita, at(day, 10, 30)).status_code == 200


def test_reprogramar_a_una_franja_no_ofrecida_falla(owner_client, pet, other_pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0))
    make_appointment(other_pet, day, (11, 0), veterinarian=vet)  # el único vet está ocupado

    for start in (at(day, 11, 0), at(day, 14, 0), at(day, 10, 0)):
        response = reschedule(owner_client, cita, start)
        assert response.status_code == 400
        assert response.json()["code"] == "business_rule"
    cita.refresh_from_db()
    assert cita.scheduled_start == at(day, 10, 0)


def test_no_se_reprograma_la_cita_de_una_mascota_inactiva(owner_client, pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(pet, day, (10, 0))
    Pet.objects.filter(pk=pet.pk).update(status=PetStatus.INACTIVE)

    assert reschedule(owner_client, cita, at(day, 11, 0)).status_code == 400
    # Cancelarla sí se puede.
    assert cancel(owner_client, cita).status_code == 200


def test_la_recepcion_sigue_usando_sus_reglas(recep_client, pet, vet, room):
    # La recepción reprograma conservando veterinario y estado (T26), no la regla del portal.
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    cita = make_appointment(
        pet, day, (10, 0), status=AppointmentStatus.CONFIRMED, veterinarian=vet, room=room
    )
    body = reschedule(recep_client, cita, at(day, 11, 0)).json()
    assert body["status"] == "CONFIRMED"
    assert body["veterinarian"] == str(vet.pk)


# --- Franjas para reprogramar ---------------------------------------------------------------


def test_el_propietario_aparta_solo_su_propia_cita(owner_client, pet, other_pet, vet, room):
    day = next_weekday(0)
    add_schedule(vet, day, (8, 0), (12, 0))
    mia = make_appointment(pet, day, (10, 0), veterinarian=vet)
    ajena = make_appointment(other_pet, day, (11, 0), veterinarian=vet)

    propia = get_slots(owner_client, day, exclude_appointment=str(mia.pk))
    assert propia.status_code == 200
    assert at(day, 10, 0) in [parse_datetime(s["start"]) for s in propia.json()["slots"]]

    assert get_slots(owner_client, day, exclude_appointment=str(ajena.pk)).status_code == 403
    assert Appointment.objects.count() == 2
