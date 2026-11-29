from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.accounts.models import User
from apps.clients.models import Owner, Pet, Species, SpeciesGroup
from apps.clinical.models import AuditAction, AuditLog, ConsultationRecord

pytestmark = pytest.mark.django_db


@pytest.fixture
def vet():
    return User.objects.create_user(
        email="vet@example.com", password="x", first_name="Ana", last_name="Ruiz"
    )


@pytest.fixture
def pet():
    owner = Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")
    loro = Species.objects.create(species_name="Loro", consultation_group=SpeciesGroup.EXOTIC)
    return Pet.objects.create(owner=owner, species=loro, name="Paco")


@pytest.fixture
def record(pet, vet):
    return ConsultationRecord.objects.create(
        pet=pet,
        veterinarian=vet,
        reason_for_visit="Pérdida de plumas",
        weight=Decimal("0.45"),
        temperature=Decimal("41.50"),
        species_details={"plumaje": "irregular", "pico": "normal"},
    )


def test_consulta_nueva_es_la_version_1(record):
    record.refresh_from_db()
    assert record.version == 1
    assert record.previous_version is None
    assert record.species_details == {"plumaje": "irregular", "pico": "normal"}


def test_correccion_crea_una_version_nueva(record, pet, vet):
    corrected = ConsultationRecord.objects.create(
        pet=pet,
        veterinarian=vet,
        version=2,
        previous_version=record,
        reason_for_visit=record.reason_for_visit,
        diagnosis="Estrés por cambio de jaula",
    )
    record.refresh_from_db()
    assert record.next_version == corrected
    assert ConsultationRecord.objects.filter(pet=pet).count() == 2


def test_version_mayor_a_1_necesita_la_anterior(pet, vet):
    with pytest.raises(IntegrityError):
        ConsultationRecord.objects.create(
            pet=pet, veterinarian=vet, version=2, reason_for_visit="Control"
        )


def test_version_1_no_tiene_anterior(record, pet, vet):
    with pytest.raises(IntegrityError):
        ConsultationRecord.objects.create(
            pet=pet, veterinarian=vet, version=1, previous_version=record, reason_for_visit="X"
        )


def test_una_version_solo_se_corrige_una_vez(record, pet, vet):
    ConsultationRecord.objects.create(
        pet=pet, veterinarian=vet, version=2, previous_version=record, reason_for_visit="A"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        ConsultationRecord.objects.create(
            pet=pet, veterinarian=vet, version=2, previous_version=record, reason_for_visit="B"
        )


def test_no_se_borra_una_version_corregida(record, pet, vet):
    ConsultationRecord.objects.create(
        pet=pet, veterinarian=vet, version=2, previous_version=record, reason_for_visit="A"
    )
    with pytest.raises(ProtectedError):
        record.delete()


def test_no_se_borra_una_mascota_con_historia(record, pet):
    with pytest.raises(ProtectedError):
        pet.delete()


def test_bitacora_registra_usuario_accion_y_fecha(record, vet):
    log = AuditLog.objects.create(user=vet, consultation_record=record, action=AuditAction.VIEW)
    assert log.performed_at is not None
    assert list(record.audit_logs.all()) == [log]
    assert list(vet.audit_logs.all()) == [log]


def test_no_se_borra_una_historia_con_bitacora(record, vet):
    AuditLog.objects.create(user=vet, consultation_record=record, action=AuditAction.CREATE)
    with pytest.raises(ProtectedError):
        record.delete()
