import pytest
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.accounts.models import RoleName
from apps.inventory.models import (
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    Supplier,
)

pytestmark = pytest.mark.django_db

SUPPLIER_URL = "/api/inventory/suppliers/"
ITEM_URL = "/api/inventory/items/"


def make_user(email, role):
    return account_services.create_user(
        email=email,
        password="Clave-segura-123",
        first_name="Ana",
        last_name="Ruiz",
        roles=[role],
    )


def client_for(user):
    client = APIClient()
    tokens = account_services.login(email=user.email, password="Clave-segura-123")
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def admin():
    return make_user("admin@vetcare.co", RoleName.ADMINISTRATOR)


@pytest.fixture
def api(admin):
    return client_for(admin)


@pytest.fixture
def supplier():
    return Supplier.objects.create(
        name="Vet Pharma",
        contact_name="Carlos López",
        email="ventas@vetpharma.co",
        phone="3001234567",
    )


def supplier_data(**overrides):
    return {
        "name": "Vet Pharma",
        "contact_name": "Carlos López",
        "email": "ventas@vetpharma.co",
        "phone": "3001234567",
        "address": "Calle 10",
        **overrides,
    }


def item_data(supplier_record, **overrides):
    return {
        "name": "Amoxicilina",
        "item_type": InventoryItemType.MEDICINE,
        "sku": "MED-001",
        "minimum_threshold": 10,
        "supplier": supplier_record.pk,
        "is_active": True,
        **overrides,
    }


def test_proveedores_requieren_autenticacion_y_rol_administrador():
    assert APIClient().get(SUPPLIER_URL).status_code == 401
    veterinarian = client_for(make_user("vet@vetcare.co", RoleName.VETERINARIAN))
    assert veterinarian.get(SUPPLIER_URL).status_code == 403
    assert veterinarian.post(SUPPLIER_URL, supplier_data(), format="json").status_code == 403


def test_crear_listar_y_consultar_proveedor(api):
    created = api.post(SUPPLIER_URL, supplier_data(), format="json")
    assert created.status_code == 201
    assert created.json()["name"] == "Vet Pharma"
    assert created.json()["email"] == "ventas@vetpharma.co"
    assert "results" in api.get(SUPPLIER_URL).json()
    detail = api.get(f"{SUPPLIER_URL}{created.json()['id']}/")
    assert detail.status_code == 200
    assert detail.json()["phone"] == "3001234567"


def test_crear_proveedor_valida_el_correo(api):
    response = api.post(SUPPLIER_URL, supplier_data(email="correo-invalido"), format="json")
    assert response.status_code == 400
    assert "email" in response.json()


def test_editar_proveedor(api):
    supplier = Supplier.objects.create(**supplier_data())
    response = api.patch(
        f"{SUPPLIER_URL}{supplier.pk}/",
        {"phone": "3017654321", "contact_name": "Laura Ruiz"},
        format="json",
    )
    assert response.status_code == 200
    supplier.refresh_from_db()
    assert (supplier.phone, supplier.contact_name) == ("3017654321", "Laura Ruiz")


def test_eliminar_proveedor_sin_referencias(api):
    supplier = Supplier.objects.create(**supplier_data())
    response = api.delete(f"{SUPPLIER_URL}{supplier.pk}/")
    assert response.status_code == 204
    assert not Supplier.objects.filter(pk=supplier.pk).exists()


def test_no_elimina_proveedor_asociado_a_un_item(api):
    supplier = Supplier.objects.create(**supplier_data())
    InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        supplier=supplier,
    )
    response = api.delete(f"{SUPPLIER_URL}{supplier.pk}/")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert Supplier.objects.filter(pk=supplier.pk).exists()


def test_items_requieren_autenticacion_y_rol_administrador():
    assert APIClient().get(ITEM_URL).status_code == 401
    veterinarian = client_for(make_user("vet@vetcare.co", RoleName.VETERINARIAN))
    assert veterinarian.get(ITEM_URL).status_code == 403
    assert veterinarian.post(
        ITEM_URL,
        {"name": "Amoxicilina", "item_type": InventoryItemType.MEDICINE},
        format="json",
    ).status_code == 403


def test_crear_listar_y_consultar_item(api, supplier):
    created = api.post(ITEM_URL, item_data(supplier), format="json")
    assert created.status_code == 201
    assert created.json()["name"] == "Amoxicilina"
    assert created.json()["minimum_threshold"] == 10
    assert created.json()["supplier"] == supplier.pk
    assert api.get(ITEM_URL).json()["results"][0]["id"] == created.json()["id"]
    detail = api.get(f"{ITEM_URL}{created.json()['id']}/")
    assert detail.status_code == 200
    assert detail.json()["item_type"] == InventoryItemType.MEDICINE


def test_editar_item_y_cambiar_proveedor(api, supplier):
    other_supplier = Supplier.objects.create(name="Otro proveedor")
    item = InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        minimum_threshold=10,
        supplier=supplier,
    )
    response = api.patch(
        f"{ITEM_URL}{item.pk}/",
        {"name": "Amoxicilina 500 mg", "minimum_threshold": 20, "supplier": other_supplier.pk},
        format="json",
    )
    assert response.status_code == 200
    item.refresh_from_db()
    assert (item.name, item.minimum_threshold, item.supplier_id) == (
        "Amoxicilina 500 mg",
        20,
        other_supplier.pk,
    )


def test_item_valida_tipo_umbral_y_proveedor(api, supplier):
    invalid_type = api.post(ITEM_URL, item_data(supplier, item_type="FOOD"), format="json")
    assert invalid_type.status_code == 400
    invalid_threshold = api.post(ITEM_URL, item_data(supplier, minimum_threshold=-1), format="json")
    assert invalid_threshold.status_code == 400
    missing_supplier = api.post(ITEM_URL, item_data(supplier, supplier=99999), format="json")
    assert missing_supplier.status_code == 400


def test_no_permite_repetir_nombre_y_tipo_de_item(api, supplier):
    api.post(ITEM_URL, item_data(supplier), format="json")
    duplicate = api.post(ITEM_URL, item_data(supplier), format="json")
    assert duplicate.status_code == 400
    assert "non_field_errors" in duplicate.json()


def test_eliminar_item_sin_historial(api, supplier):
    item = InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        supplier=supplier,
    )
    response = api.delete(f"{ITEM_URL}{item.pk}/")
    assert response.status_code == 204
    assert not InventoryItem.objects.filter(pk=item.pk).exists()


def test_no_elimina_item_con_lotes(api, supplier, admin):
    item = InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        supplier=supplier,
    )
    receipt = PurchaseReceipt.objects.create(
        supplier=supplier, receipt_number="RC-001", received_by=admin
    )
    InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number="LOT-001",
        expiration_date="2027-12-01",
        quantity_received=10,
        quantity_remaining=10,
    )
    response = api.delete(f"{ITEM_URL}{item.pk}/")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert InventoryItem.objects.filter(pk=item.pk).exists()
