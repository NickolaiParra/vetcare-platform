from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.accounts.models import RoleName
from apps.inventory.models import (
    ConsumptionOrigin,
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    StockAlert,
    StockAlertType,
    Supplier,
)
from apps.inventory.services import InventoryService, create_purchase_receipt

pytestmark = pytest.mark.django_db

DASHBOARD_URL = "/api/inventory/dashboard/"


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
def administrator():
    return make_user("inventory-alert-admin@vetcare.co", RoleName.ADMINISTRATOR)


@pytest.fixture
def api(administrator):
    return client_for(administrator)


@pytest.fixture
def supplier():
    return Supplier.objects.create(
        name="Vet Pharma",
        contact_name="Carlos López",
        email="ventas@vetpharma.co",
        phone="3001234567",
        address="Calle 10",
    )


@pytest.fixture
def receipt(administrator, supplier):
    return PurchaseReceipt.objects.create(
        supplier=supplier,
        receipt_number="RC-ALERT-001",
        received_by=administrator,
    )


def make_item(supplier, name, item_type, minimum_threshold=0):
    return InventoryItem.objects.create(
        name=name,
        item_type=item_type,
        minimum_threshold=minimum_threshold,
        supplier=supplier,
    )


def make_batch(item, receipt, lot_number, expiration_date, quantity):
    return InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number=lot_number,
        expiration_date=expiration_date,
        quantity_received=quantity,
        quantity_remaining=quantity,
    )


def test_deduccion_crea_una_sola_alerta_de_stock_bajo(administrator, supplier, receipt):
    item = make_item(
        supplier,
        "Gasas",
        InventoryItemType.SUPPLY,
        minimum_threshold=5,
    )
    make_batch(item, receipt, "GASA-001", timezone.localdate() + timedelta(days=180), 10)

    InventoryService.deduct(item, 6, ConsumptionOrigin.SUPPLY, administrator)
    InventoryService.deduct(item, 1, ConsumptionOrigin.SUPPLY, administrator)

    alerts = StockAlert.objects.filter(
        item=item,
        alert_type=StockAlertType.LOW_STOCK,
        resolved_at__isnull=True,
    )
    assert alerts.count() == 1


def test_deduccion_hasta_el_umbral_no_genera_alerta(administrator, supplier, receipt):
    item = make_item(
        supplier,
        "Vendas",
        InventoryItemType.SUPPLY,
        minimum_threshold=5,
    )
    make_batch(item, receipt, "VENDA-001", timezone.localdate() + timedelta(days=180), 6)

    InventoryService.deduct(item, 1, ConsumptionOrigin.SUPPLY, administrator)

    assert not StockAlert.objects.filter(
        item=item,
        alert_type=StockAlertType.LOW_STOCK,
        resolved_at__isnull=True,
    ).exists()


def test_recepcion_resuelve_alerta_de_stock_bajo(administrator, supplier, receipt):
    item = make_item(
        supplier,
        "Jeringa",
        InventoryItemType.SUPPLY,
        minimum_threshold=5,
    )
    make_batch(item, receipt, "JERINGA-001", timezone.localdate() + timedelta(days=180), 5)
    InventoryService.deduct(item, 1, ConsumptionOrigin.SUPPLY, administrator)
    alert = StockAlert.objects.get(item=item, alert_type=StockAlertType.LOW_STOCK)

    create_purchase_receipt(
        supplier=supplier,
        receipt_number="RC-ALERT-RESTOCK",
        received_by=administrator,
        items=[
            {
                "item": item,
                "lot_number": "JERINGA-002",
                "expiration_date": timezone.localdate() + timedelta(days=180),
                "quantity_received": 1,
            }
        ],
    )

    alert.refresh_from_db()
    assert alert.resolved_at is not None


def test_comando_de_vencimientos_es_idempotente_y_resuelve_alertas(
    administrator, supplier, receipt
):
    today = timezone.localdate()
    medicine = make_item(supplier, "Vacuna A", InventoryItemType.MEDICINE)
    vaccine = make_item(supplier, "Vacuna B", InventoryItemType.VACCINE)
    late_medicine = make_item(supplier, "Vacuna C", InventoryItemType.MEDICINE)
    supply = make_item(supplier, "Guantes", InventoryItemType.SUPPLY)
    batches = [
        make_batch(medicine, receipt, "MED-30", today + timedelta(days=30), 2),
        make_batch(vaccine, receipt, "VAC-EXPIRED", today - timedelta(days=1), 2),
        make_batch(late_medicine, receipt, "MED-31", today + timedelta(days=31), 2),
        make_batch(supply, receipt, "SUP-01", today + timedelta(days=1), 2),
    ]

    call_command("generate_expiration_alerts")
    call_command("generate_expiration_alerts")

    open_alerts = StockAlert.objects.filter(
        alert_type=StockAlertType.EXPIRATION,
        resolved_at__isnull=True,
    )
    assert open_alerts.count() == 2
    assert set(open_alerts.values_list("item_id", flat=True)) == {
        medicine.pk,
        vaccine.pk,
    }

    for batch in batches[:2]:
        batch.quantity_remaining = 0
        batch.save(update_fields=["quantity_remaining"])
    call_command("generate_expiration_alerts")

    assert open_alerts.count() == 0
    assert StockAlert.objects.filter(
        alert_type=StockAlertType.EXPIRATION,
        resolved_at__isnull=False,
    ).count() == 2


def test_dashboard_muestra_metricas_alertas_y_contacto_de_proveedor(
    api, administrator, supplier, receipt
):
    item = make_item(
        supplier,
        "Amoxicilina",
        InventoryItemType.MEDICINE,
        minimum_threshold=10,
    )
    batch = make_batch(
        item,
        receipt,
        "AMOX-ALERT",
        timezone.localdate() + timedelta(days=10),
        4,
    )
    StockAlert.objects.create(item=item, alert_type=StockAlertType.LOW_STOCK)
    call_command("generate_expiration_alerts")
    StockAlert.objects.create(
        item=make_item(supplier, "Ítem resuelto", InventoryItemType.SUPPLY),
        alert_type=StockAlertType.LOW_STOCK,
        resolved_at=timezone.now(),
    )

    response = api.get(DASHBOARD_URL)

    assert response.status_code == 200
    data = response.json()
    assert data["low_stock_count"] == 1
    assert data["expiration_count"] == 1
    low_stock = next(alert for alert in data["alerts"] if alert["alert_type"] == "LOW_STOCK")
    assert low_stock["available_quantity"] == 4
    assert low_stock["minimum_threshold"] == 10
    assert low_stock["supplier"]["email"] == supplier.email
    expiration = next(alert for alert in data["alerts"] if alert["alert_type"] == "EXPIRATION")
    assert expiration["expiration_batch"]["lot_number"] == batch.lot_number
    assert expiration["expiration_batch"]["days_until_expiration"] == 10


def test_dashboard_requiere_rol_administrador():
    assert APIClient().get(DASHBOARD_URL).status_code == 401
    assistant = client_for(make_user("inventory-alert-assistant@vetcare.co", RoleName.ASSISTANT))
    assert assistant.get(DASHBOARD_URL).status_code == 403


def test_los_lotes_vencidos_no_cuentan_en_el_stock_ni_en_el_tablero(
    api, administrator, supplier, receipt
):
    today = timezone.localdate()
    item = make_item(supplier, "Meloxicam", InventoryItemType.MEDICINE, minimum_threshold=5)
    make_batch(item, receipt, "MLX-VENCIDO", today - timedelta(days=2), 10)
    make_batch(item, receipt, "MLX-BUENO", today + timedelta(days=200), 3)
    pronto = make_item(supplier, "Amoxicilina", InventoryItemType.MEDICINE)
    make_batch(pronto, receipt, "AMX-PRONTO", today + timedelta(days=5), 3)

    assert item.available_quantity == 3
    # El comando de vencimientos también revisa el stock: lo vencido dejó al ítem bajo mínimo.
    call_command("generate_expiration_alerts")

    data = api.get(DASHBOARD_URL).json()
    assert data["low_stock_count"] == 1
    assert data["expired_count"] == 1
    assert data["expiration_count"] == 1
    low = next(a for a in data["alerts"] if a["alert_type"] == "LOW_STOCK")
    assert low["available_quantity"] == 3
