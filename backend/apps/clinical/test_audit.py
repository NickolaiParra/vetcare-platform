"""Pruebas de la auditoría de la historia clínica (T21, NFR_20, BR_12)."""

from unittest import mock

import pytest
from django.db import DatabaseError
from django.test import Client
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName, User
from apps.clients.models import Owner, Pet, Species
from apps.clinical import services
from apps.clinical.models import AuditAction, AuditLog, ConsultationRecord

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
CONSULTATIONS = "/api/clinical/consultations/"


def make_user(role, email):
    return accounts.create_user(
        email=email, password=PASSWORD, first_name="Nombre", last_name="Apellido", roles=[role]
    )


def client_for(user):
    client = APIClient()
    tokens = accounts.login(email=user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def vet_user():
    return make_user(RoleName.VETERINARIAN, "vet@vetcare.co")


@pytest.fixture
def vet(vet_user):
    return client_for(vet_user)


@pytest.fixture
def assistant_user():
    return make_user(RoleName.ASSISTANT, "asistente@vetcare.co")


@pytest.fixture
def pet():
    owner = Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")
    perro = Species.objects.get(species_name="Perro")
    return Pet.objects.create(owner=owner, species=perro, name="Max")


@pytest.fixture
def record(vet, pet):
    response = vet.post(
        CONSULTATIONS, {"pet": str(pet.id), "reason_for_visit": "Control"}, format="json"
    )
    return ConsultationRecord.objects.get(pk=response.json()["id"])


def entries(**filters):
    return list(
        AuditLog.objects.filter(**filters)
        .order_by("performed_at")
        .values_list("user__email", "action", "consultation_record__version")
    )


# --- Modificaciones -------------------------------------------------------------------


def test_abrir_una_consulta_queda_registrado(record):
    log = AuditLog.objects.get(consultation_record=record)
    assert (log.user.email, log.action) == ("vet@vetcare.co", AuditAction.CREATE)
    assert log.performed_at is not None


def test_corregir_queda_registrado_sobre_la_version_nueva(vet, record):
    new_id = vet.post(f"{CONSULTATIONS}{record.id}/correct/", {"diagnosis": "Sano"}).json()["id"]
    log = AuditLog.objects.get(action=AuditAction.CORRECT)
    assert str(log.consultation_record_id) == new_id
    assert log.consultation_record.version == 2
    assert log.user.email == "vet@vetcare.co"


def test_una_correccion_rechazada_no_deja_registro(vet, record):
    vet.post(f"{CONSULTATIONS}{record.id}/correct/", {"diagnosis": "B"})
    vet.post(f"{CONSULTATIONS}{record.id}/correct/", {"diagnosis": "C"})  # v1 ya corregida
    assert AuditLog.objects.filter(action=AuditAction.CORRECT).count() == 1


def test_una_consulta_invalida_no_deja_registro(vet, pet):
    vet.post(CONSULTATIONS, {"pet": str(pet.id), "reason_for_visit": "x", "temperature": "80"})
    assert not AuditLog.objects.exists()


def test_si_la_bitacora_falla_la_consulta_no_se_guarda(vet_user, pet):
    with (
        mock.patch.object(AuditLog.objects, "bulk_create", side_effect=DatabaseError),
        pytest.raises(DatabaseError),
    ):
        services.open_consultation(pet=pet, veterinarian=vet_user, reason_for_visit="x")
    assert not ConsultationRecord.objects.exists()


# --- Vistas ---------------------------------------------------------------------------


def test_ver_una_consulta_queda_registrado(record, assistant_user):
    client_for(assistant_user).get(f"{CONSULTATIONS}{record.id}/")
    assert entries(action=AuditAction.VIEW) == [("asistente@vetcare.co", "VIEW", 1)]


def test_cada_vista_es_un_registro(vet, record):
    vet.get(f"{CONSULTATIONS}{record.id}/")
    vet.get(f"{CONSULTATIONS}{record.id}/")
    assert AuditLog.objects.filter(action=AuditAction.VIEW).count() == 2


def test_el_historial_registra_cada_consulta_mostrada(vet, pet, record):
    v2 = vet.post(f"{CONSULTATIONS}{record.id}/correct/", {"diagnosis": "B"}).json()
    vet.post(CONSULTATIONS, {"pet": str(pet.id), "reason_for_visit": "Vacunas"}, format="json")
    vet.get(f"/api/clinical/pets/{pet.id}/history/")
    views = AuditLog.objects.filter(action=AuditAction.VIEW)
    # Se ven dos consultas: la corregida (en su versión 2) y la nueva.
    assert views.count() == 2
    assert str(views.get(consultation_record__version=2).consultation_record_id) == v2["id"]


def test_historial_vacio_no_registra_nada(vet, pet):
    vet.get(f"/api/clinical/pets/{pet.id}/history/")
    assert not AuditLog.objects.exists()


def test_un_acceso_denegado_no_queda_como_vista(record):
    receptionist = client_for(make_user(RoleName.RECEPTIONIST, "recepcion@vetcare.co"))
    assert receptionist.get(f"{CONSULTATIONS}{record.id}/").status_code == 403
    assert not AuditLog.objects.filter(action=AuditAction.VIEW).exists()


def test_el_formulario_no_es_una_vista_de_la_historia(vet, pet):
    vet.get("/api/clinical/consultation-form/", {"pet": pet.id})
    assert not AuditLog.objects.exists()


# --- Admin de Django ------------------------------------------------------------------


@pytest.fixture
def admin_client():
    superuser = User.objects.create_superuser(
        email="root@vetcare.co", password=PASSWORD, first_name="Root", last_name="Admin"
    )
    client = Client()
    client.force_login(superuser)
    return client


def test_ver_una_historia_en_el_admin_queda_registrado(admin_client, record):
    url = f"/admin/clinical/consultationrecord/{record.id}/change/"
    assert admin_client.get(url).status_code == 200
    assert entries(action=AuditAction.VIEW) == [("root@vetcare.co", "VIEW", 1)]


def test_el_admin_no_edita_ni_borra_historias(admin_client, record):
    url = f"/admin/clinical/consultationrecord/{record.id}/"
    admin_client.post(f"{url}change/", {"diagnosis": "Cambiado"})
    admin_client.post(f"{url}delete/", {"post": "yes"})
    record.refresh_from_db()
    assert record.diagnosis == ""


def test_la_bitacora_no_se_edita_ni_se_borra_en_el_admin(admin_client, record):
    log = AuditLog.objects.get()
    url = f"/admin/clinical/auditlog/{log.id}/"
    admin_client.post(f"{url}change/", {"action": "VIEW"})
    admin_client.post(f"{url}delete/", {"post": "yes"})
    log.refresh_from_db()
    assert log.action == AuditAction.CREATE
