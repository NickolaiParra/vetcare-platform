"""Pruebas del resumen médico de la mascota en el portal del propietario (US_OWNER_02)."""

import pytest
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Pet, Species
from apps.clinical.models import AuditAction, AuditLog, ConsultationRecord
from apps.hospitalization.models import Cage, HealthStatus, Hospitalization

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"


def summary_url(pet):
    return f"/api/clinical/my-pets/{pet.pk}/summary/"


def login(user):
    client = APIClient()
    tokens = accounts.login(email=user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


def register_owner(email, national_id):
    return accounts.register_owner(
        email=email,
        password=PASSWORD,
        first_name="Laura",
        last_name="Gómez",
        national_id=national_id,
        accept_terms=True,
    )


@pytest.fixture
def owner():
    return register_owner("laura@vetcare.co", "1020304050")


@pytest.fixture
def pet(owner):
    perro = Species.objects.get(species_name="Perro")
    return Pet.objects.create(owner=owner.user.owner_profile, species=perro, name="Max")


@pytest.fixture
def vet():
    return accounts.create_user(
        email="ana@vetcare.co",
        password=PASSWORD,
        first_name="Ana",
        last_name="Ruiz",
        roles=[RoleName.VETERINARIAN],
    )


def test_el_propietario_ve_el_resumen_de_su_mascota(owner, pet, vet):
    consulta = ConsultationRecord.objects.create(
        pet=pet,
        veterinarian=vet,
        reason_for_visit="Vómito",
        diagnosis="Gastroenteritis",
        treatment="Dieta blanda",
        evolution_notes="Nota interna",
        temperature="39.10",
    )
    Hospitalization.objects.create(
        pet=pet,
        cage=Cage.objects.first(),
        admitted_by=vet,
        admission_reason="Deshidratación",
        current_status=HealthStatus.STABLE,
    )

    response = login(owner.user).get(summary_url(pet))

    assert response.status_code == 200
    body = response.json()
    assert body["patient"]["name"] == "Max"
    assert [c["id"] for c in body["consultations"]] == [str(consulta.pk)]
    visible = body["consultations"][0]
    assert visible["diagnosis"] == "Gastroenteritis"
    assert visible["veterinarian"] == "Ana Ruiz"
    # Signos vitales y notas internas no van al portal.
    assert "evolution_notes" not in visible
    assert "temperature" not in visible
    assert body["vaccinations"] == []
    assert body["hospitalization"]["current_status"] == "STABLE"
    # Lo visto queda en la bitácora (NFR_20, BR_12).
    assert AuditLog.objects.filter(
        user=owner.user, consultation_record=consulta, action=AuditAction.VIEW
    ).exists()


def test_sin_hospitalizacion_en_curso_viene_null(owner, pet):
    body = login(owner.user).get(summary_url(pet)).json()
    assert body["hospitalization"] is None
    assert body["consultations"] == []


def test_la_mascota_de_otro_propietario_responde_404(pet):
    otro = register_owner("otro@vetcare.co", "1099887766")
    assert login(otro.user).get(summary_url(pet)).status_code == 404


@pytest.mark.parametrize("role", [RoleName.VETERINARIAN, RoleName.RECEPTIONIST])
def test_solo_el_propietario_usa_el_resumen(role, pet):
    user = accounts.create_user(
        email=f"{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
        roles=[role],
    )
    assert login(user).get(summary_url(pet)).status_code == 403
    assert APIClient().get(summary_url(pet)).status_code == 401
