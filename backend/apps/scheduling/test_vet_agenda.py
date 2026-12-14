# ruff: noqa: F811
"""Pruebas de la agenda del veterinario: ver sus citas, atender y marcar inasistencia (T33)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.scheduling.models import AppointmentStatus

from .test_reception_appointments import (  # noqa: F401  (fixtures)
    APPOINTMENTS,
    PASSWORD,
    login_client,
    make_appointment,
    owner_login,
    pet,
    recep,
    recep_client,
    room,
    vet,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def vet_client(vet):
    return login_client(vet)


@pytest.fixture
def other_vet():
    return accounts.create_user(
        email="camila@vetcare.co",
        password=PASSWORD,
        first_name="Camila",
        last_name="Ortiz",
        roles=[RoleName.VETERINARIAN],
    )


def appointment_at(pet, start, **kwargs):
    local = timezone.localtime(start)
    return make_appointment(pet, local.date(), (local.hour, local.minute), **kwargs)


def an_hour_ago():
    # Redondeado al cuarto de hora para que la cita quede dentro del mismo día.
    now = timezone.localtime()
    start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    return start if start.date() == now.date() else now.replace(hour=0, minute=0)


def test_la_agenda_muestra_solo_mis_citas_confirmadas_y_cerradas(
    vet_client, vet, other_vet, pet, room
):
    start = an_hour_ago()
    mine = appointment_at(
        pet, start, status=AppointmentStatus.CONFIRMED, veterinarian=vet, room=room
    )
    done = appointment_at(
        pet, start + timedelta(minutes=30), status=AppointmentStatus.COMPLETED, veterinarian=vet
    )
    appointment_at(pet, start, status=AppointmentStatus.CANCELLED, veterinarian=vet)
    appointment_at(pet, start, status=AppointmentStatus.PENDING)
    appointment_at(pet, start, status=AppointmentStatus.CONFIRMED, veterinarian=other_vet)

    response = vet_client.get(f"{APPOINTMENTS}agenda/")

    assert response.status_code == 200
    assert [a["id"] for a in response.json()] == [str(mine.pk), str(done.pk)]
    tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
    assert vet_client.get(f"{APPOINTMENTS}agenda/", {"date": tomorrow}).json() == []


def test_atender_deja_la_cita_completada(vet_client, vet, pet, room):
    appointment = appointment_at(
        pet, an_hour_ago(), status=AppointmentStatus.CONFIRMED, veterinarian=vet, room=room
    )

    response = vet_client.post(f"{APPOINTMENTS}{appointment.pk}/complete/")

    assert response.status_code == 200, response.json()
    assert response.json()["status"] == AppointmentStatus.COMPLETED
    again = vet_client.post(f"{APPOINTMENTS}{appointment.pk}/complete/")
    assert again.status_code == 400


def test_no_se_atiende_una_cita_de_otro_dia(vet_client, vet, pet, room):
    start = timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0)
    appointment = appointment_at(
        pet, start + timedelta(days=2), status=AppointmentStatus.CONFIRMED, veterinarian=vet
    )
    response = vet_client.post(f"{APPOINTMENTS}{appointment.pk}/complete/")
    assert response.status_code == 400
    assert "otro día" in response.json()["detail"]


def test_la_cita_de_otro_veterinario_responde_404(vet_client, other_vet, pet):
    appointment = appointment_at(
        pet, an_hour_ago(), status=AppointmentStatus.CONFIRMED, veterinarian=other_vet
    )
    assert vet_client.post(f"{APPOINTMENTS}{appointment.pk}/complete/").status_code == 404
    assert vet_client.post(f"{APPOINTMENTS}{appointment.pk}/no-show/").status_code == 404


def test_inasistencia_solo_cuando_la_hora_paso(vet_client, vet, recep_client, pet):
    past = appointment_at(
        pet, an_hour_ago(), status=AppointmentStatus.CONFIRMED, veterinarian=vet
    )
    future = appointment_at(
        pet,
        timezone.localtime() + timedelta(days=3),
        status=AppointmentStatus.CONFIRMED,
        veterinarian=vet,
    )

    assert vet_client.post(f"{APPOINTMENTS}{future.pk}/no-show/").status_code == 400
    response = recep_client.post(f"{APPOINTMENTS}{past.pk}/no-show/")
    assert response.status_code == 200
    assert response.json()["status"] == AppointmentStatus.NO_SHOW


def test_una_pendiente_no_se_cierra(vet_client, vet, pet):
    pending = appointment_at(pet, an_hour_ago(), veterinarian=vet)
    assert vet_client.post(f"{APPOINTMENTS}{pending.pk}/no-show/").status_code == 400


@pytest.mark.parametrize("role", [RoleName.RECEPTIONIST, RoleName.ASSISTANT, RoleName.OWNER])
def test_solo_el_veterinario_tiene_agenda(role):
    user = accounts.create_user(
        email=f"x-{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="X",
        last_name="Y",
        roles=[role],
    )
    assert login_client(user).get(f"{APPOINTMENTS}agenda/").status_code == 403
