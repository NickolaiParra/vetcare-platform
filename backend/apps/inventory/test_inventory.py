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
RECEIPT_URL = "/api/inventory/receipts/"
BATCHES_URL = "/api/inventory/batches/"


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


def test_desactivar_y_reactivar_proveedor_conserva_el_registro(api, supplier):
    deactivate = api.patch(
        f"{SUPPLIER_URL}{supplier.pk}/",
        {"is_active": False},
        format="json",
    )
    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False
    supplier.refresh_from_db()
    assert not supplier.is_active

    activate = api.patch(
        f"{SUPPLIER_URL}{supplier.pk}/",
        {"is_active": True},
        format="json",
    )
    assert activate.status_code == 200
    supplier.refresh_from_db()
    assert supplier.is_active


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


def test_recepcion_crea_lotes_con_stock_inicial_y_autor(api, supplier, admin):
    item = api.post(ITEM_URL, item_data(supplier), format="json").json()
    response = api.post(
        RECEIPT_URL,
        {
            "supplier": supplier.pk,
            "receipt_number": "RC-2026-001",
            "items": [
                {
                    "item": item["id"],
                    "lot_number": "LOT-2026-A",
                    "expiration_date": "2027-12-01",
                    "quantity_received": 25,
                },
                {
                    "item": item["id"],
                    "lot_number": "LOT-2026-B",
                    "expiration_date": "2028-01-15",
                    "quantity_received": 10,
                },
            ],
        },
        format="json",
    )

    assert response.status_code == 201
    receipt = PurchaseReceipt.objects.get(pk=response.json()["id"])
    batches = list(InventoryBatch.objects.filter(purchase_receipt=receipt).order_by("lot_number"))
    assert receipt.received_by == admin
    assert len(batches) == 2
    quantities = [
        (batch.lot_number, batch.quantity_received, batch.quantity_remaining) for batch in batches
    ]
    assert quantities == [
        ("LOT-2026-A", 25, 25),
        ("LOT-2026-B", 10, 10),
    ]
    assert response.json()["batches"][0]["item_name"] == "Amoxicilina"


def test_recepciones_requieren_autenticacion_y_rol_administrador(supplier):
    assert APIClient().get(RECEIPT_URL).status_code == 401
    veterinarian = client_for(make_user("vet-receipt@vetcare.co", RoleName.VETERINARIAN))
    assert veterinarian.get(RECEIPT_URL).status_code == 403
    response = veterinarian.post(
        RECEIPT_URL, {"supplier": supplier.pk}, format="json"
    )
    assert response.status_code == 403


def test_recepcion_rechaza_items_de_otro_proveedor_sin_guardar(api, supplier):
    other_supplier = Supplier.objects.create(name="Otro proveedor")
    item = api.post(ITEM_URL, item_data(other_supplier, name="Vacuna antirrábica"), format="json")
    response = api.post(
        RECEIPT_URL,
        {
            "supplier": supplier.pk,
            "receipt_number": "RC-2026-002",
            "items": [
                {
                    "item": item.json()["id"],
                    "lot_number": "LOT-2026-C",
                    "expiration_date": "2027-12-01",
                    "quantity_received": 5,
                }
            ],
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert not PurchaseReceipt.objects.filter(receipt_number="RC-2026-002").exists()
    assert not InventoryBatch.objects.filter(lot_number="LOT-2026-C").exists()


def test_recepcion_rechaza_proveedor_inactivo(api, supplier):
    supplier.is_active = False
    supplier.save(update_fields=["is_active"])
    item = InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        supplier=supplier,
    )

    response = api.post(
        RECEIPT_URL,
        {
            "supplier": supplier.pk,
            "receipt_number": "RC-2026-INACTIVE",
            "items": [
                {
                    "item": str(item.pk),
                    "lot_number": "LOT-INACTIVE",
                    "expiration_date": "2027-12-01",
                    "quantity_received": 5,
                }
            ],
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert not PurchaseReceipt.objects.filter(receipt_number="RC-2026-INACTIVE").exists()


def test_listar_lotes_por_vencimiento_con_datos_de_item_y_proveedor(api, supplier, admin):
    item = InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        minimum_threshold=10,
        supplier=supplier,
    )
    receipt = PurchaseReceipt.objects.create(
        supplier=supplier,
        receipt_number="RC-BATCH-LIST",
        received_by=admin,
    )
    InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number="LOT-LATER",
        expiration_date="2027-12-01",
        quantity_received=10,
        quantity_remaining=7,
    )
    InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number="LOT-SOONER",
        expiration_date="2027-06-01",
        quantity_received=15,
        quantity_remaining=12,
    )

    response = api.get(BATCHES_URL)

    assert response.status_code == 200
    rows = response.json()["results"]
    assert [row["lot_number"] for row in rows] == ["LOT-SOONER", "LOT-LATER"]
    assert rows[0]["item_name"] == "Amoxicilina"
    assert rows[0]["supplier_id"] == supplier.pk
    assert rows[0]["supplier_name"] == supplier.name
    assert rows[0]["minimum_threshold"] == 10
    assert rows[0]["quantity_remaining"] == 12


def test_lotes_exigen_rol_administrador_o_asistente():
    assert APIClient().get(BATCHES_URL).status_code == 401
    veterinarian = client_for(make_user("vet-batches@vetcare.co", RoleName.VETERINARIAN))
    assert veterinarian.get(BATCHES_URL).status_code == 403
    assistant = client_for(make_user("assistant-batches@vetcare.co", RoleName.ASSISTANT))
    assert assistant.get(BATCHES_URL).status_code == 200


def test_recepcion_exige_items_y_cantidades_positivas(api, supplier):
    empty = api.post(
        RECEIPT_URL,
        {"supplier": supplier.pk, "receipt_number": "RC-2026-003", "items": []},
        format="json",
    )
    item = api.post(ITEM_URL, item_data(supplier), format="json").json()
    zero_quantity = api.post(
        RECEIPT_URL,
        {
            "supplier": supplier.pk,
            "receipt_number": "RC-2026-004",
            "items": [
                {
                    "item": item["id"],
                    "lot_number": "LOT-2026-D",
                    "expiration_date": "2027-12-01",
                    "quantity_received": 0,
                }
            ],
        },
        format="json",
    )

    assert empty.status_code == 400
    assert zero_quantity.status_code == 400
    assert PurchaseReceipt.objects.count() == 0


def test_recepcion_no_duplica_numero_ni_lote(api, supplier):
    item = api.post(ITEM_URL, item_data(supplier), format="json").json()
    body = {
        "supplier": supplier.pk,
        "receipt_number": "RC-2026-005",
        "items": [
            {
                "item": item["id"],
                "lot_number": "LOT-2026-E",
                "expiration_date": "2027-12-01",
                "quantity_received": 5,
            }
        ],
    }
    assert api.post(RECEIPT_URL, body, format="json").status_code == 201

    duplicate_receipt = api.post(RECEIPT_URL, body, format="json")
    duplicate_lot = api.post(
        RECEIPT_URL,
        {**body, "receipt_number": "RC-2026-006"},
        format="json",
    )

    assert duplicate_receipt.status_code == 400
    assert duplicate_lot.status_code == 400
    assert PurchaseReceipt.objects.count() == 1
    assert InventoryBatch.objects.count() == 1
