from datetime import time, timedelta

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.accounts.models import User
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


@pytest.fixture
def vet():
    return User.objects.create_user(
        email="vet@example.com", password="x", first_name="Ana", last_name="Ruiz"
    )


@pytest.fixture
def room():
    return Room.objects.create(room_number_name="Consultorio 1", location="Planta baja")


@pytest.fixture
def pet():
    owner = Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")
    perro = Species.objects.get(species_name="Perro")
    return Pet.objects.create(owner=owner, species=perro, name="Firulais")


@pytest.fixture
def cita(pet, vet, room):
    start = timezone.now().replace(microsecond=0)
    return Appointment.objects.create(
        pet=pet,
        owner=pet.owner,
        veterinarian=vet,
        room=room,
        service_type=ServiceType.GENERAL_CONSULTATION,
        scheduled_start=start,
        scheduled_end=start + timedelta(minutes=30),
        initial_reason="Cojea de la pata trasera",
    )


def test_consultorio_disponible_por_defecto(room):
    assert room.status == RoomStatus.AVAILABLE
    assert str(room) == "Consultorio 1"


def test_horario_con_fin_anterior_al_inicio(vet):
    with pytest.raises(IntegrityError), transaction.atomic():
        VeterinarianSchedule.objects.create(
            veterinarian=vet, day_of_week=0, start_time=time(10, 0), end_time=time(9, 0)
        )


def test_ausencia_con_fin_anterior_al_inicio(vet):
    start = timezone.now()
    with pytest.raises(IntegrityError), transaction.atomic():
        VeterinarianTimeOff.objects.create(
            veterinarian=vet,
            start_at=start,
            end_at=start - timedelta(hours=1),
            reason="Cita médica",
        )


def test_cita_pendiente_por_defecto(cita):
    assert cita.status == AppointmentStatus.PENDING
    assert cita.created_at is not None
    assert cita.pet.appointments.get() == cita
    assert cita.owner.appointments.get() == cita
    assert cita.veterinarian.appointments.get() == cita
    assert cita.room.appointments.get() == cita


def test_cita_puede_quedar_sin_veterinario_ni_consultorio(pet):
    start = timezone.now().replace(microsecond=0)
    cita = Appointment.objects.create(
        pet=pet,
        owner=pet.owner,
        service_type=ServiceType.VACCINATION,
        scheduled_start=start,
        scheduled_end=start + timedelta(minutes=15),
    )
    assert cita.veterinarian is None
    assert cita.room is None
    assert cita.status == AppointmentStatus.PENDING


def test_cita_con_fin_anterior_al_inicio(pet, vet, room):
    start = timezone.now().replace(microsecond=0)
    with pytest.raises(IntegrityError), transaction.atomic():
        Appointment.objects.create(
            pet=pet,
            owner=pet.owner,
            veterinarian=vet,
            room=room,
            service_type=ServiceType.FOLLOW_UP,
            scheduled_start=start,
            scheduled_end=start - timedelta(minutes=30),
        )


def test_no_se_borra_un_consultorio_con_citas(room, cita):
    with pytest.raises(ProtectedError):
        room.delete()


def test_no_se_borra_un_veterinario_con_citas(vet, cita):
    with pytest.raises(ProtectedError):
        vet.delete()


def _crear_cita(pet, inicio, fin, **campos):
    campos.setdefault("service_type", ServiceType.GENERAL_CONSULTATION)
    return Appointment.objects.create(
        pet=pet, owner=pet.owner, scheduled_start=inicio, scheduled_end=fin, **campos
    )


def _base_hoy_a_las_10():
    return timezone.now().replace(hour=10, minute=0, second=0, microsecond=0)


def test_horario_acepta_los_dias_limite_0_y_6(vet):
    for dia in (0, 6):
        VeterinarianSchedule.objects.create(
            veterinarian=vet, day_of_week=dia, start_time=time(8, 0), end_time=time(12, 0)
        )
    assert vet.schedules.count() == 2


def test_horario_rechaza_dias_fuera_de_0_a_6(vet):
    for dia in (-1, 7):
        with pytest.raises(IntegrityError), transaction.atomic():
            VeterinarianSchedule.objects.create(
                veterinarian=vet, day_of_week=dia, start_time=time(8, 0), end_time=time(12, 0)
            )


def test_citas_solapadas_mismo_veterinario_falla(pet, vet, room):
    base = _base_hoy_a_las_10()
    _crear_cita(pet, base, base + timedelta(minutes=30), veterinarian=vet, room=room)
    with pytest.raises(IntegrityError), transaction.atomic():
        _crear_cita(
            pet,
            base + timedelta(minutes=15),
            base + timedelta(minutes=45),
            veterinarian=vet,
            room=room,
        )


def test_citas_solapadas_mismo_consultorio_falla(pet, vet, room):
    otro_vet = User.objects.create_user(
        email="otro@example.com", password="x", first_name="Otto", last_name="Paz"
    )
    base = _base_hoy_a_las_10()
    _crear_cita(pet, base, base + timedelta(minutes=30), veterinarian=vet, room=room)
    with pytest.raises(IntegrityError), transaction.atomic():
        _crear_cita(
            pet,
            base + timedelta(minutes=15),
            base + timedelta(minutes=45),
            veterinarian=otro_vet,
            room=room,
        )


def test_cita_cancelada_libera_la_franja(pet, vet, room):
    base = _base_hoy_a_las_10()
    _crear_cita(
        pet,
        base,
        base + timedelta(minutes=30),
        veterinarian=vet,
        room=room,
        status=AppointmentStatus.CANCELLED,
    )
    _crear_cita(
        pet,
        base + timedelta(minutes=15),
        base + timedelta(minutes=45),
        veterinarian=vet,
        room=room,
    )


def test_citas_adyacentes_no_se_solapan(pet, vet, room):
    base = _base_hoy_a_las_10()
    _crear_cita(pet, base, base + timedelta(minutes=30), veterinarian=vet, room=room)
    _crear_cita(
        pet,
        base + timedelta(minutes=30),
        base + timedelta(minutes=60),
        veterinarian=vet,
        room=room,
    )


def test_mismo_horario_con_otro_veterinario_y_otro_consultorio(pet, vet, room):
    otro_vet = User.objects.create_user(
        email="otro@example.com", password="x", first_name="Otto", last_name="Paz"
    )
    otro_room = Room.objects.create(room_number_name="Consultorio 2")
    base = _base_hoy_a_las_10()
    _crear_cita(pet, base, base + timedelta(minutes=30), veterinarian=vet, room=room)
    _crear_cita(pet, base, base + timedelta(minutes=30), veterinarian=otro_vet, room=otro_room)


def test_citas_sin_veterinario_ni_consultorio_no_se_solapan(pet):
    base = _base_hoy_a_las_10()
    _crear_cita(pet, base, base + timedelta(minutes=30))
    _crear_cita(pet, base + timedelta(minutes=15), base + timedelta(minutes=45))
