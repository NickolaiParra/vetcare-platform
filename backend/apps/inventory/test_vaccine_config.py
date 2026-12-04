"""Pruebas de la configuración de vacunas desde la API de ítems (T39, NFR_16).

El intervalo de revacunación y la enfermedad se guardan con el ítem, sin pasar por el admin.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Owner, Pet, Species
from apps.clinical import services as clinical
from apps.inventory.models import (
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    Supplier,
    Vaccine,
)

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
ITEMS = "/api/inventory/items/"


@pytest.fixture
def admin_user():
    return accounts.create_user(
        email="admin@vetcare.co",
        password=PASSWORD,
        first_name="Ana",
        last_name="Admin",
        roles=[RoleName.ADMINISTRATOR],
    )


@pytest.fixture
def api(admin_user):
    client = APIClient()
    tokens = accounts.login(email=admin_user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def supplier():
    return Supplier.objects.create(name="Vet Pharma")


def new_item(supplier, **overrides):
    data = {"name": "Antirrábica", "item_type": "VACCINE", "supplier": supplier.id}
    return {**data, **overrides}


def test_crear_vacuna_con_intervalo_y_enfermedad(api, supplier):
    response = api.post(
        ITEMS,
        new_item(supplier, revaccination_interval_days=365, target_disease="Rabia"),
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert (body["revaccination_interval_days"], body["target_disease"]) == (365, "Rabia")
    vaccine = Vaccine.objects.get(item_id=body["id"])
    assert (vaccine.revaccination_interval_days, vaccine.target_disease) == (365, "Rabia")


def test_una_vacuna_sin_intervalo_es_de_dosis_unica(api, supplier):
    body = api.post(ITEMS, new_item(supplier), format="json").json()
    assert body["revaccination_interval_days"] is None
    assert Vaccine.objects.filter(item_id=body["id"], revaccination_interval_days=None).exists()


def test_la_vacuna_creada_se_puede_aplicar_sin_pasar_por_el_admin(api, supplier):
    body = api.post(
        ITEMS, new_item(supplier, revaccination_interval_days=180), format="json"
    ).json()
    assert [vaccine.item_id for vaccine in clinical.available_vaccines()] == [
        InventoryItem.objects.get(pk=body["id"]).pk
    ]


def test_otros_tipos_ignoran_los_datos_de_vacuna(api, supplier):
    data = new_item(
        supplier, item_type="MEDICINE", revaccination_interval_days=30, target_disease="X"
    )
    body = api.post(ITEMS, data, format="json").json()
    assert (body["revaccination_interval_days"], body["target_disease"]) == (None, None)
    assert not Vaccine.objects.exists()


def test_editar_solo_el_intervalo_conserva_la_enfermedad(api, supplier):
    data = new_item(supplier, revaccination_interval_days=180, target_disease="Moquillo")
    item_id = api.post(ITEMS, data, format="json").json()["id"]
    body = api.patch(
        f"{ITEMS}{item_id}/", {"revaccination_interval_days": 365}, format="json"
    ).json()
    assert (body["revaccination_interval_days"], body["target_disease"]) == (365, "Moquillo")


def test_el_intervalo_debe_ser_mayor_que_cero(api, supplier):
    response = api.post(ITEMS, new_item(supplier, revaccination_interval_days=0), format="json")
    assert response.status_code == 400
    assert "revaccination_interval_days" in response.json()


def test_una_vacuna_sin_aplicar_puede_cambiar_de_tipo_y_borrarse(api, supplier):
    item_id = api.post(ITEMS, new_item(supplier), format="json").json()["id"]
    body = api.patch(f"{ITEMS}{item_id}/", {"item_type": "SUPPLY"}, format="json").json()
    assert body["revaccination_interval_days"] is None
    assert not Vaccine.objects.exists()
    api.patch(f"{ITEMS}{item_id}/", {"item_type": "VACCINE"}, format="json")
    assert api.delete(f"{ITEMS}{item_id}/").status_code == 204
    assert not InventoryItem.objects.exists()


def test_una_vacuna_ya_aplicada_no_cambia_de_tipo(api, admin_user, supplier):
    item_id = api.post(ITEMS, new_item(supplier), format="json").json()["id"]
    receipt = PurchaseReceipt.objects.create(
        supplier=supplier, receipt_number="R-1", received_by=admin_user
    )
    batch = InventoryBatch.objects.create(
        item_id=item_id,
        purchase_receipt=receipt,
        lot_number="L-1",
        expiration_date=timezone.localdate() + timedelta(days=90),
        quantity_received=5,
        quantity_remaining=5,
    )
    owner = Owner.objects.create(national_id="1", first_name="Laura", last_name="Gómez")
    pet = Pet.objects.create(
        owner=owner, species=Species.objects.get(species_name="Perro"), name="Max"
    )
    clinical.register_vaccination(pet=pet, batch=batch, administered_by=admin_user)

    response = api.patch(f"{ITEMS}{item_id}/", {"item_type": "SUPPLY"}, format="json")
    assert response.status_code == 400
    assert "item_type" in response.json()
    assert InventoryItem.objects.get(pk=item_id).item_type == InventoryItemType.VACCINE
