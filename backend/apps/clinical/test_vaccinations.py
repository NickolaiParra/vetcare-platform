"""Pruebas del registro de vacunas (T39, US_VET_03, FR_26, FR_27, BR_14)."""

from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Owner, Pet, Species
from apps.clinical.models import Vaccination
from apps.inventory.models import (
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    StockAlert,
    StockAlertType,
    StockConsumption,
    Supplier,
    Vaccine,
)
from apps.inventory.services import InventoryBusinessRuleError, InventoryService

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
VACCINES = "/api/clinical/vaccines/"


def make_user(role, email=None):
    return accounts.create_user(
        email=email or f"{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
        roles=[role],
    )


def client_for(user):
    client = APIClient()
    tokens = accounts.login(email=user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def vet_user():
    return make_user(RoleName.VETERINARIAN)


@pytest.fixture
def vet(vet_user):
    return client_for(vet_user)


@pytest.fixture
def pet():
    owner = Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")
    perro = Species.objects.get(species_name="Perro")
    return Pet.objects.create(owner=owner, species=perro, name="Max")


@pytest.fixture
def supplier():
    return Supplier.objects.create(name="Vet Pharma")


@pytest.fixture
def receipt(supplier, vet_user):
    return PurchaseReceipt.objects.create(
        supplier=supplier, receipt_number="R-1", received_by=vet_user
    )


def vaccine_item(supplier, name="Antirrábica", interval=365, threshold=0):
    item = InventoryItem.objects.create(
        name=name,
        item_type=InventoryItemType.VACCINE,
        supplier=supplier,
        minimum_threshold=threshold,
    )
    Vaccine.objects.create(item=item, revaccination_interval_days=interval, target_disease="Rabia")
    return item


def batch_of(item, receipt, lot="L-1", days_to_expire=180, quantity=5):
    return InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number=lot,
        expiration_date=timezone.localdate() + timedelta(days=days_to_expire),
        quantity_received=quantity,
        quantity_remaining=quantity,
    )


@pytest.fixture
def rabies(supplier):
    return vaccine_item(supplier)


@pytest.fixture
def batch(rabies, receipt):
    return batch_of(rabies, receipt)


def register(client, pet, batch, **data):
    url = f"/api/clinical/pets/{pet.id}/vaccinations/"
    return client.post(url, {"batch": str(batch.id), **data}, format="json")


# --- Datos de la vacuna ---------------------------------------------------------------


def test_el_intervalo_debe_ser_positivo(rabies):
    with pytest.raises(IntegrityError):
        Vaccine.objects.filter(pk=rabies.pk).update(revaccination_interval_days=0)


# --- Descontar de un lote específico (inventario) -------------------------------------


def test_descuenta_del_lote_indicado(batch, vet_user, rabies, receipt):
    other = batch_of(rabies, receipt, lot="L-2", days_to_expire=30)
    consumption = InventoryService.deduct_from_batch(batch, 2, "VACCINATION", vet_user, "Ref")
    batch.refresh_from_db()
    other.refresh_from_db()
    assert (batch.quantity_remaining, other.quantity_remaining) == (3, 5)
    assert (consumption.item, consumption.batch, consumption.quantity) == (rabies, batch, 2)


def test_no_descuenta_de_un_lote_vencido(rabies, receipt, vet_user):
    expired = batch_of(rabies, receipt, lot="VIEJO", days_to_expire=-1)
    with pytest.raises(InventoryBusinessRuleError, match="venció"):
        InventoryService.deduct_from_batch(expired, 1, "VACCINATION", vet_user)


def test_no_descuenta_mas_de_lo_que_hay(batch, vet_user):
    with pytest.raises(InventoryBusinessRuleError, match="Stock insuficiente"):
        InventoryService.deduct_from_batch(batch, 6, "VACCINATION", vet_user)


def test_actualiza_la_alerta_de_stock_bajo(supplier, receipt, vet_user):
    item = vaccine_item(supplier, name="Moquillo", threshold=5)
    lot = batch_of(item, receipt, quantity=5)
    InventoryService.deduct_from_batch(lot, 1, "VACCINATION", vet_user)
    assert StockAlert.objects.filter(
        item=item, alert_type=StockAlertType.LOW_STOCK, resolved_at__isnull=True
    ).exists()


# --- Registrar la vacuna aplicada (FR_26, BR_14) --------------------------------------


def test_registrar_vacuna_calcula_la_proxima_dosis_y_descuenta(vet, vet_user, pet, batch):
    response = register(vet, pet, batch, notes="Sin reacciones")
    assert response.status_code == 201
    body = response.json()
    today = timezone.localdate()
    assert body["vaccine"] == "Antirrábica"
    assert body["target_disease"] == "Rabia"
    assert body["lot_number"] == "L-1"
    assert body["administered_date"] == today.isoformat()
    assert body["next_due_date"] == (today + timedelta(days=365)).isoformat()
    assert body["administered_by"]["id"] == str(vet_user.id)
    batch.refresh_from_db()
    assert batch.quantity_remaining == 4
    consumption = StockConsumption.objects.get(batch=batch)
    assert consumption.origin == "VACCINATION"
    assert body["id"] in consumption.reference


def test_la_proxima_dosis_se_cuenta_desde_la_fecha_de_aplicacion(vet, pet, batch):
    applied = timezone.localdate() - timedelta(days=10)
    body = register(vet, pet, batch, administered_date=applied.isoformat()).json()
    assert body["next_due_date"] == (applied + timedelta(days=365)).isoformat()


def test_vacuna_de_dosis_unica_no_tiene_proxima_dosis(vet, pet, supplier, receipt):
    item = vaccine_item(supplier, name="Leptospira única", interval=None)
    body = register(vet, pet, batch_of(item, receipt)).json()
    assert body["next_due_date"] is None


def test_el_asistente_tambien_registra(pet, batch):
    assistant = client_for(make_user(RoleName.ASSISTANT))
    assert register(assistant, pet, batch).status_code == 201


@pytest.mark.parametrize("role", [RoleName.RECEPTIONIST, RoleName.ADMINISTRATOR, RoleName.OWNER])
def test_otros_roles_no_registran(role, pet, batch):
    assert register(client_for(make_user(role)), pet, batch).status_code == 403
    assert not Vaccination.objects.exists()


def test_fecha_futura(vet, pet, batch):
    tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
    response = register(vet, pet, batch, administered_date=tomorrow)
    assert response.status_code == 400
    assert "administered_date" in response.json()


def test_lote_vencido_no_registra_nada(vet, pet, rabies, receipt):
    expired = batch_of(rabies, receipt, lot="VIEJO", days_to_expire=-1)
    response = register(vet, pet, expired)
    assert response.status_code == 400
    assert "venció" in response.json()["detail"]
    assert not Vaccination.objects.exists()
    expired.refresh_from_db()
    assert expired.quantity_remaining == 5


def test_lote_sin_dosis_no_registra_nada(vet, pet, rabies, receipt):
    empty = batch_of(rabies, receipt, lot="VACIO", quantity=1)
    register(vet, pet, empty)
    response = register(vet, pet, empty)
    assert response.status_code == 400
    assert Vaccination.objects.count() == 1


def test_un_lote_que_no_es_de_vacuna(vet, pet, supplier, receipt):
    medicine = InventoryItem.objects.create(
        name="Amoxicilina", item_type=InventoryItemType.MEDICINE, supplier=supplier
    )
    response = register(vet, pet, batch_of(medicine, receipt))
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


def test_lote_o_mascota_inexistentes(vet, pet, batch):
    missing = "00000000-0000-0000-0000-000000000000"
    response = vet.post(f"/api/clinical/pets/{pet.id}/vaccinations/", {"batch": missing})
    assert response.status_code == 400
    assert (
        vet.post(
            f"/api/clinical/pets/{missing}/vaccinations/", {"batch": str(batch.id)}
        ).status_code
        == 404
    )


# --- Vacunas disponibles y historial (FR_24, FR_27) -----------------------------------


def test_vacunas_disponibles_solo_con_lotes_aplicables(vet, rabies, receipt):
    batch_of(rabies, receipt, lot="BUENO", days_to_expire=60)
    batch_of(rabies, receipt, lot="VENCIDO", days_to_expire=-1)
    batch_of(rabies, receipt, lot="VACIO", quantity=0)
    body = vet.get(VACCINES).json()
    assert len(body) == 1
    assert body[0]["name"] == "Antirrábica"
    assert body[0]["revaccination_interval_days"] == 365
    assert [lot["lot_number"] for lot in body[0]["batches"]] == ["BUENO"]


def test_vacunas_disponibles_no_incluye_inactivas(vet, rabies, batch):
    InventoryItem.objects.filter(pk=rabies.pk).update(is_active=False)
    assert vet.get(VACCINES).json() == []


def test_el_historial_trae_las_vacunas(vet, pet, batch):
    register(vet, pet, batch)
    body = vet.get(f"/api/clinical/pets/{pet.id}/history/").json()
    assert [(v["vaccine"], v["lot_number"]) for v in body["vaccinations"]] == [
        ("Antirrábica", "L-1")
    ]


def test_recepcion_no_ve_las_vacunas_disponibles():
    receptionist = client_for(make_user(RoleName.RECEPTIONIST))
    assert receptionist.get(VACCINES).status_code == 403
