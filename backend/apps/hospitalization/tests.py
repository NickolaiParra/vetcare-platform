"""Pruebas de los modelos de hospitalización (T12)."""

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.accounts.models import User
from apps.clients.models import Owner, Pet, Species, SpeciesGroup
from apps.hospitalization.models import (
    Cage,
    CageStatus,
    HealthStatus,
    Hospitalization,
    RoundObservation,
    StatusChange,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def vet():
    return User.objects.create_user(
        email="vet@example.com", password="x", first_name="Ana", last_name="Ruiz"
    )


@pytest.fixture
def owner():
    return Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")


@pytest.fixture
def dog(owner):
    perro = Species.objects.create(species_name="Perro", consultation_group=SpeciesGroup.DOG)
    return Pet.objects.create(owner=owner, species=perro, name="Max")


@pytest.fixture
def cat(owner):
    gato = Species.objects.create(species_name="Gato", consultation_group=SpeciesGroup.CAT)
    return Pet.objects.create(owner=owner, species=gato, name="Luna")


@pytest.fixture
def cage():
    return Cage.objects.create(cage_code="J-01", ward_location="Sala A")


@pytest.fixture
def stay(dog, cage, vet):
    return Hospitalization.objects.create(
        pet=dog,
        cage=cage,
        admitted_by=vet,
        admission_reason="Gastroenteritis",
        current_status=HealthStatus.CRITICAL,
    )


def test_jaula_nueva_esta_libre(cage):
    assert cage.occupancy_status == CageStatus.FREE
    assert str(cage) == "J-01"


def test_codigo_de_jaula_unico(cage):
    with pytest.raises(IntegrityError):
        Cage.objects.create(cage_code="J-01")


def test_ingreso_con_estado_inicial(stay):
    assert stay.is_active
    assert stay.get_current_status_display() == "Crítico"


def test_una_jaula_no_admite_dos_pacientes_a_la_vez(stay, cat, cage, vet):
    with pytest.raises(IntegrityError), transaction.atomic():
        Hospitalization.objects.create(
            pet=cat, cage=cage, admitted_by=vet, current_status=HealthStatus.STABLE
        )


def test_un_paciente_no_se_interna_dos_veces_a_la_vez(stay, dog, vet):
    other_cage = Cage.objects.create(cage_code="J-02")
    with pytest.raises(IntegrityError), transaction.atomic():
        Hospitalization.objects.create(
            pet=dog, cage=other_cage, admitted_by=vet, current_status=HealthStatus.STABLE
        )


def test_tras_el_alta_la_jaula_admite_otro_paciente(stay, cat, cage, vet):
    stay.discharge_date = timezone.now()
    stay.discharge_summary = "Evolución favorable"
    stay.save()
    assert not stay.is_active
    Hospitalization.objects.create(
        pet=cat, cage=cage, admitted_by=vet, current_status=HealthStatus.STABLE
    )
    assert cage.hospitalizations.count() == 2


def test_alta_exige_resumen(stay):
    stay.discharge_date = timezone.now()
    with pytest.raises(IntegrityError), transaction.atomic():
        stay.save()


def test_alta_no_puede_ser_antes_del_ingreso(stay):
    stay.discharge_date = stay.admission_date - timedelta(hours=1)
    stay.discharge_summary = "Error de fecha"
    with pytest.raises(IntegrityError), transaction.atomic():
        stay.save()


def test_ronda_guarda_autor_y_hora(stay, vet):
    observation = RoundObservation.objects.create(
        hospitalization=stay, staff_user=vet, notes="Come bien, sin vómito"
    )
    assert observation.staff_user == vet
    assert observation.observed_at is not None
    assert list(stay.round_observations.all()) == [observation]


def test_ronda_sin_notas_falla(stay, vet):
    with pytest.raises(IntegrityError), transaction.atomic():
        RoundObservation.objects.create(hospitalization=stay, staff_user=vet, notes="")


def test_bitacora_de_estados(stay, vet):
    initial = StatusChange.objects.create(
        hospitalization=stay, changed_by=vet, new_status=HealthStatus.CRITICAL
    )
    change = StatusChange.objects.create(
        hospitalization=stay,
        changed_by=vet,
        previous_status=HealthStatus.CRITICAL,
        new_status=HealthStatus.STABLE,
        changed_at=initial.changed_at + timedelta(hours=2),
    )
    assert list(stay.status_changes.all()) == [change, initial]
    assert str(initial).endswith("Ingreso → Crítico")
    assert str(change).endswith("Crítico → Estable")


def test_cambio_de_estado_debe_cambiar_algo(stay, vet):
    with pytest.raises(IntegrityError), transaction.atomic():
        StatusChange.objects.create(
            hospitalization=stay,
            changed_by=vet,
            previous_status=HealthStatus.STABLE,
            new_status=HealthStatus.STABLE,
        )


def test_no_se_borra_el_historial(stay, vet, dog, cage):
    RoundObservation.objects.create(hospitalization=stay, staff_user=vet, notes="Estable")
    with pytest.raises(ProtectedError):
        stay.delete()
    with pytest.raises(ProtectedError):
        dog.delete()
    with pytest.raises(ProtectedError):
        cage.delete()
