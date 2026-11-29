from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import close_old_connections
from django.db.models import Sum

from apps.accounts import services as account_services
from apps.accounts.models import RoleName, User
from apps.inventory.models import (
    ConsumptionOrigin,
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    StockConsumption,
    Supplier,
)
from apps.inventory.services import InventoryBusinessRuleError, InventoryService

pytestmark = pytest.mark.django_db


@pytest.fixture
def administrator():
    return account_services.create_user(
        email="inventory-consumption-admin@vetcare.co",
        password="Clave-segura-123",
        first_name="Ana",
        last_name="Ruiz",
        roles=[RoleName.ADMINISTRATOR],
    )


@pytest.fixture
def stock_context(administrator):
    supplier = Supplier.objects.create(name="Proveedor de prueba")
    item = InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        supplier=supplier,
    )
    receipt = PurchaseReceipt.objects.create(
        supplier=supplier,
        receipt_number="RC-CONSUMPTION-001",
        received_by=administrator,
    )
    return {"administrator": administrator, "item": item, "receipt": receipt}


def create_batch(item, receipt, lot_number, expiration_date, quantity):
    return InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number=lot_number,
        expiration_date=expiration_date,
        quantity_received=quantity,
        quantity_remaining=quantity,
    )


def test_deduct_consume_primero_el_lote_que_vence_antes(stock_context):
    item = stock_context["item"]
    receipt = stock_context["receipt"]
    administrator = stock_context["administrator"]
    later_batch = create_batch(item, receipt, "LOTE-B", "2027-02-01", 8)
    earlier_batch = create_batch(item, receipt, "LOTE-A", "2027-01-01", 3)

    consumptions = InventoryService.deduct(
        item,
        5,
        ConsumptionOrigin.SUPPLY,
        administrator,
    )

    earlier_batch.refresh_from_db()
    later_batch.refresh_from_db()
    assert earlier_batch.quantity_remaining == 0
    assert later_batch.quantity_remaining == 6
    assert [(entry.batch_id, entry.quantity) for entry in consumptions] == [
        (earlier_batch.pk, 3),
        (later_batch.pk, 2),
    ]
    assert all(entry.consumed_by == administrator for entry in consumptions)
    assert all(entry.origin == ConsumptionOrigin.SUPPLY for entry in consumptions)
    assert item.available_quantity == 6


def test_deduct_insuficiente_no_modifica_lotes_ni_crea_consumos(stock_context):
    item = stock_context["item"]
    receipt = stock_context["receipt"]
    administrator = stock_context["administrator"]
    batch = create_batch(item, receipt, "LOTE-A", "2027-01-01", 4)

    with pytest.raises(InventoryBusinessRuleError, match="solicitado 5, disponible 4"):
        InventoryService.deduct(
            item,
            5,
            ConsumptionOrigin.PRESCRIPTION,
            administrator,
        )

    batch.refresh_from_db()
    assert batch.quantity_remaining == 4
    assert not StockConsumption.objects.filter(item=item).exists()


@pytest.mark.parametrize(
    ("quantity", "origin"),
    [(0, ConsumptionOrigin.SUPPLY), (-1, ConsumptionOrigin.SUPPLY), (1, "INVALID")],
)
def test_deduct_rechaza_cantidad_u_origen_invalidos(stock_context, quantity, origin):
    item = stock_context["item"]
    administrator = stock_context["administrator"]
    with pytest.raises(InventoryBusinessRuleError):
        InventoryService.deduct(item, quantity, origin, administrator)

    assert not StockConsumption.objects.filter(item=item).exists()


@pytest.mark.django_db(transaction=True)
def test_deduct_concurrente_no_sobrevende_el_mismo_lote(stock_context):
    item = stock_context["item"]
    administrator = stock_context["administrator"]
    receipt = stock_context["receipt"]
    batch = create_batch(item, receipt, "LOTE-A", "2027-01-01", 8)
    start = Barrier(2)

    def consume():
        close_old_connections()
        try:
            worker_item = InventoryItem.objects.get(pk=item.pk)
            worker_admin = User.objects.get(pk=administrator.pk)
            start.wait(timeout=10)
            InventoryService.deduct(
                worker_item,
                5,
                ConsumptionOrigin.SUPPLY,
                worker_admin,
            )
            return "deducted"
        except InventoryBusinessRuleError:
            return "insufficient"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: consume(), range(2)))

    batch.refresh_from_db()
    assert results.count("deducted") == 1
    assert results.count("insufficient") == 1
    assert batch.quantity_remaining == 3
    total_consumed = StockConsumption.objects.filter(batch=batch).aggregate(total=Sum("quantity"))[
        "total"
    ]
    assert total_consumed == 5
