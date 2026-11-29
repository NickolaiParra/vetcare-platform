from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory.models import (
    ConsumptionOrigin,
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    StockAlert,
    StockAlertType,
    StockConsumption,
    Supplier,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def administrator():
    return User.objects.create_user(
        email="admin@example.com", password="x", first_name="Ana", last_name="Ruiz"
    )


@pytest.fixture
def supplier():
    return Supplier.objects.create(
        name="Vet Pharma",
        contact_name="Carlos López",
        email="ventas@vetpharma.co",
        phone="3001234567",
    )


@pytest.fixture
def item(supplier):
    return InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        sku="MED-001",
        minimum_threshold=10,
        supplier=supplier,
    )


@pytest.fixture
def receipt(supplier, administrator):
    return PurchaseReceipt.objects.create(
        supplier=supplier,
        receipt_number="RC-001",
        received_by=administrator,
    )


@pytest.fixture
def batch(item, receipt):
    return InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number="LOT-001",
        expiration_date=timezone.now().date() + timedelta(days=180),
        quantity_received=50,
        quantity_remaining=50,
    )


def test_proveedor_e_item_tienen_valores_por_defecto(item, supplier):
    assert item.is_active
    assert item.available_quantity == 0
    assert item.minimum_threshold == 10
    assert str(supplier) == "Vet Pharma"


def test_nombre_e_tipo_de_item_son_unicos(item):
    with pytest.raises(IntegrityError):
        InventoryItem.objects.create(
            name="Amoxicilina",
            item_type=InventoryItemType.MEDICINE,
            supplier=item.supplier,
        )


def test_numero_de_recepcion_es_unico_por_proveedor(receipt, supplier, administrator):
    with pytest.raises(IntegrityError):
        PurchaseReceipt.objects.create(
            supplier=supplier,
            receipt_number="RC-001",
            received_by=administrator,
        )


def test_lote_pertenece_a_item_y_recepcion(batch, item):
    assert batch.item == item
    assert str(batch).startswith("Amoxicilina")
    assert item.available_quantity == 50


def test_lote_unico_por_item(batch, item, receipt):
    with pytest.raises(IntegrityError):
        InventoryBatch.objects.create(
            item=item,
            purchase_receipt=receipt,
            lot_number="LOT-001",
            expiration_date=timezone.now().date() + timedelta(days=120),
            quantity_received=20,
            quantity_remaining=20,
        )


def test_stock_restante_no_supera_lo_recibido(batch):
    batch.quantity_remaining = 51
    with pytest.raises(IntegrityError), transaction.atomic():
        batch.save()


def test_consumo_guarda_autor_y_descuento(batch, item, administrator):
    consumption = StockConsumption.objects.create(
        item=item,
        batch=batch,
        quantity=5,
        origin=ConsumptionOrigin.PRESCRIPTION,
        consumed_by=administrator,
        reference="Consulta-001",
    )
    batch.quantity_remaining -= consumption.quantity
    batch.save()
    assert consumption.quantity == 5
    assert item.available_quantity == 45
    assert list(item.consumptions.all()) == [consumption]


def test_cantidad_consumida_debe_ser_positiva(batch, item, administrator):
    with pytest.raises(IntegrityError), transaction.atomic():
        StockConsumption.objects.create(
            item=item,
            batch=batch,
            quantity=0,
            origin=ConsumptionOrigin.SUPPLY,
            consumed_by=administrator,
        )


def test_alerta_baja_de_stock_y_proveedor(item):
    alert = StockAlert.objects.create(item=item, alert_type=StockAlertType.LOW_STOCK)
    assert alert.generated_at is not None
    assert item.is_below_threshold
    assert item.supplier == alert.item.supplier


def test_no_se_borra_historial_de_inventario(item, supplier, receipt, batch, administrator):
    StockConsumption.objects.create(
        item=item,
        batch=batch,
        quantity=1,
        origin=ConsumptionOrigin.VACCINATION,
        consumed_by=administrator,
    )
    with pytest.raises(ProtectedError):
        batch.delete()
    with pytest.raises(ProtectedError):
        item.delete()
    with pytest.raises(ProtectedError):
        supplier.delete()
