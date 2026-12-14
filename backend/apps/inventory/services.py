"""Lógica de negocio del módulo Farmacia e inventario. Las vistas llaman a estas funciones."""

from datetime import date, timedelta

from django.db import transaction
from django.db.models import Prefetch, ProtectedError, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import User

from .models import (
    ConsumptionOrigin,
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

EXPIRATION_ALERT_WINDOW_DAYS = 30
EXPIRATION_ALERT_ITEM_TYPES = (InventoryItemType.MEDICINE, InventoryItemType.VACCINE)


class InventoryBusinessRuleError(Exception):
    """Operación de inventario rechazada por una regla de negocio."""


def supplier_queryset():
    return Supplier.objects.all()


@transaction.atomic
def create_supplier(**data) -> Supplier:
    return Supplier.objects.create(**data)


@transaction.atomic
def update_supplier(supplier: Supplier, **data) -> Supplier:
    for field, value in data.items():
        setattr(supplier, field, value)
    if data:
        supplier.save(update_fields=list(data))
    return supplier


@transaction.atomic
def delete_supplier(supplier: Supplier) -> None:
    if supplier.inventory_items.exists() or supplier.purchase_receipts.exists():
        raise InventoryBusinessRuleError(
            "No se puede eliminar un proveedor asociado a ítems o recepciones de compra."
        )
    try:
        supplier.delete()
    except ProtectedError as exc:
        raise InventoryBusinessRuleError(
            "No se puede eliminar un proveedor que tiene registros asociados."
        ) from exc


def inventory_item_queryset():
    return InventoryItem.objects.select_related("supplier", "vaccine")


@transaction.atomic
def create_inventory_item(**data) -> InventoryItem:
    vaccine = data.pop("vaccine", None)
    item = InventoryItem.objects.create(**data)
    _sync_vaccine(item, vaccine)
    return inventory_item_queryset().get(pk=item.pk)


@transaction.atomic
def update_inventory_item(item: InventoryItem, **data) -> InventoryItem:
    vaccine = data.pop("vaccine", None)
    for field, value in data.items():
        setattr(item, field, value)
    if data:
        item.save(update_fields=list(data))
    _sync_vaccine(item, vaccine)
    # Se relee para que la respuesta traiga la vacuna como quedó (o sin ella).
    return inventory_item_queryset().get(pk=item.pk)


def _sync_vaccine(item: InventoryItem, data: dict | None) -> None:
    """Mantiene la fila ``vaccine`` de un ítem de tipo vacuna (T39, BR_14).

    Toda vacuna tiene su fila, así se puede aplicar apenas tenga lotes; ``data`` trae el
    intervalo de revacunación y la enfermedad cuando se envían. Si el ítem deja de ser
    vacuna y nunca se aplicó, la fila se borra.
    """
    if item.item_type == InventoryItemType.VACCINE:
        vaccine, _ = Vaccine.objects.get_or_create(item=item)
        if data:
            for field, value in data.items():
                setattr(vaccine, field, value)
            vaccine.save(update_fields=list(data))
    else:
        Vaccine.objects.filter(item=item, vaccinations__isnull=True).delete()


@transaction.atomic
def delete_inventory_item(item: InventoryItem) -> None:
    if item.batches.exists() or item.consumptions.exists() or item.alerts.exists():
        raise InventoryBusinessRuleError(
            "No se puede eliminar un ítem con lotes, consumos o alertas asociadas."
        )
    try:
        # Los datos de la vacuna son parte del ítem: se borran con él si nunca se aplicó.
        Vaccine.objects.filter(item=item, vaccinations__isnull=True).delete()
        item.delete()
    except ProtectedError as exc:
        raise InventoryBusinessRuleError(
            "No se puede eliminar un ítem que tiene registros asociados."
        ) from exc


def purchase_receipt_queryset():
    return (
        PurchaseReceipt.objects.select_related("supplier", "received_by")
        .prefetch_related("batches__item")
    )


def inventory_batch_queryset():
    return (
        InventoryBatch.objects.select_related("item", "item__supplier")
        .order_by("expiration_date", "item__name", "lot_number")
    )


def available_stock(item: InventoryItem, today: date | None = None) -> int:
    """Unidades del ítem en lotes sin vencer: las vencidas no se pueden usar ni cuentan."""
    today = today or timezone.localdate()
    usable = item.batches.filter(expiration_date__gte=today)
    return usable.aggregate(total=Sum("quantity_remaining"))["total"] or 0


@transaction.atomic
def sync_low_stock_alert(
    item: InventoryItem, available_quantity: int | None = None
) -> tuple[bool, int]:
    if available_quantity is None:
        available_quantity = available_stock(item)

    open_alerts = StockAlert.objects.filter(
        item=item,
        alert_type=StockAlertType.LOW_STOCK,
        resolved_at__isnull=True,
    )
    if available_quantity < item.minimum_threshold:
        _, created = StockAlert.objects.get_or_create(
            item=item,
            alert_type=StockAlertType.LOW_STOCK,
            resolved_at=None,
        )
        return created, 0

    return False, open_alerts.update(resolved_at=timezone.now())


@transaction.atomic
def generate_expiration_alerts(*, today: date | None = None) -> tuple[int, int]:
    today = today or timezone.localdate()
    cutoff_date = today + timedelta(days=EXPIRATION_ALERT_WINDOW_DAYS)
    expiring_item_ids = set(
        InventoryBatch.objects.filter(
            item__item_type__in=EXPIRATION_ALERT_ITEM_TYPES,
            quantity_remaining__gt=0,
            expiration_date__lte=cutoff_date,
        )
        .values_list("item_id", flat=True)
        .distinct()
    )

    created = 0
    for item in InventoryItem.objects.filter(pk__in=expiring_item_ids):
        _, was_created = StockAlert.objects.get_or_create(
            item=item,
            alert_type=StockAlertType.EXPIRATION,
            resolved_at=None,
        )
        created += was_created

    resolved = StockAlert.objects.filter(
        alert_type=StockAlertType.EXPIRATION,
        resolved_at__isnull=True,
    ).exclude(item_id__in=expiring_item_ids).update(resolved_at=timezone.now())

    # Un lote que venció deja de contar en el stock: el ítem puede quedar por debajo del mínimo.
    expired_item_ids = (
        InventoryBatch.objects.filter(quantity_remaining__gt=0, expiration_date__lt=today)
        .values_list("item_id", flat=True)
        .distinct()
    )
    for item in InventoryItem.objects.filter(pk__in=expired_item_ids):
        sync_low_stock_alert(item, available_stock(item, today))
    return created, resolved


def inventory_dashboard(*, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    cutoff_date = today + timedelta(days=EXPIRATION_ALERT_WINDOW_DAYS)
    expiring_batches = InventoryBatch.objects.filter(
        item__item_type__in=EXPIRATION_ALERT_ITEM_TYPES,
        quantity_remaining__gt=0,
        expiration_date__lte=cutoff_date,
    ).order_by("expiration_date", "lot_number")
    alerts = list(
        StockAlert.objects.filter(resolved_at__isnull=True)
        .select_related("item", "item__supplier")
        .annotate(
            available_quantity=Coalesce(
                Sum(
                    "item__batches__quantity_remaining",
                    filter=Q(item__batches__expiration_date__gte=today),
                ),
                0,
            )
        )
        .prefetch_related(
            Prefetch(
                "item__batches",
                queryset=expiring_batches,
                to_attr="alert_expiring_batches",
            )
        )
        .order_by("alert_type", "generated_at")
    )
    expiration_alerts = [a for a in alerts if a.alert_type == StockAlertType.EXPIRATION]
    expired = sum(
        bool(getattr(a.item, "alert_expiring_batches", []))
        and a.item.alert_expiring_batches[0].expiration_date < today
        for a in expiration_alerts
    )
    return {
        "low_stock_count": sum(
            alert.alert_type == StockAlertType.LOW_STOCK for alert in alerts
        ),
        # Ítems con un lote ya vencido (hay que retirarlo) y con un lote que vence pronto.
        "expired_count": expired,
        "expiration_count": len(expiration_alerts) - expired,
        "alerts": alerts,
    }


@transaction.atomic
def create_purchase_receipt(
    *,
    supplier: Supplier,
    receipt_number: str,
    received_by,
    items: list[dict],
    notes: str = "",
) -> PurchaseReceipt:
    if not supplier.is_active:
        raise InventoryBusinessRuleError(
            "No se pueden registrar compras para un proveedor inactivo."
        )
    if PurchaseReceipt.objects.filter(supplier=supplier, receipt_number=receipt_number).exists():
        raise InventoryBusinessRuleError(
            "Ya existe una recepción con ese número para este proveedor."
        )

    seen_lots = set()
    for line in items:
        item = line["item"]
        lot_number = line["lot_number"]
        if item.supplier_id != supplier.pk:
            raise InventoryBusinessRuleError(
                "Todos los ítems deben pertenecer al proveedor de la recepción."
            )
        lot_key = (item.pk, lot_number)
        if lot_key in seen_lots or InventoryBatch.objects.filter(
            item=item, lot_number=lot_number
        ).exists():
            raise InventoryBusinessRuleError(
                "El número de lote ya está registrado para este ítem."
            )
        seen_lots.add(lot_key)

    receipt = PurchaseReceipt.objects.create(
        supplier=supplier,
        receipt_number=receipt_number,
        received_by=received_by,
        notes=notes,
    )
    InventoryBatch.objects.bulk_create(
        [
            InventoryBatch(
                item=line["item"],
                purchase_receipt=receipt,
                lot_number=line["lot_number"],
                expiration_date=line["expiration_date"],
                quantity_received=line["quantity_received"],
                quantity_remaining=line["quantity_received"],
            )
            for line in items
        ]
    )
    unique_items = {line["item"].pk: line["item"] for line in items}
    for item in unique_items.values():
        sync_low_stock_alert(item)
    return purchase_receipt_queryset().get(pk=receipt.pk)


class InventoryService:
    @staticmethod
    @transaction.atomic
    def deduct(
        item: InventoryItem,
        quantity: int,
        origin: str,
        consumed_by: User,
        reference: str = "",
    ) -> list[StockConsumption]:
        if quantity <= 0:
            raise InventoryBusinessRuleError("La cantidad a descontar debe ser mayor que cero.")
        if origin not in ConsumptionOrigin.values:
            raise InventoryBusinessRuleError("El origen del consumo no es válido.")

        # Primero el lote que vence antes (FEFO). Los vencidos no se entregan ni cuentan.
        batches = list(
            InventoryBatch.objects.select_for_update()
            .filter(item_id=item.pk, expiration_date__gte=timezone.localdate())
            .order_by("expiration_date", "lot_number")
        )
        available = sum(batch.quantity_remaining for batch in batches)
        if available < quantity:
            raise InventoryBusinessRuleError(
                f"Stock insuficiente de {item.name}: solicitado {quantity}, "
                f"disponible {available} (sin contar lotes vencidos)."
            )

        remaining = quantity
        consumptions = []
        for batch in batches:
            if batch.quantity_remaining == 0:
                continue
            deducted = min(batch.quantity_remaining, remaining)
            batch.quantity_remaining -= deducted
            batch.save(update_fields=["quantity_remaining"])
            consumptions.append(
                StockConsumption.objects.create(
                    item=item,
                    batch=batch,
                    quantity=deducted,
                    origin=origin,
                    consumed_by=consumed_by,
                    reference=reference,
                )
            )
            remaining -= deducted
            if remaining == 0:
                break

        sync_low_stock_alert(item, available - quantity)
        return consumptions

    @staticmethod
    @transaction.atomic
    def deduct_from_batch(
        batch: InventoryBatch,
        quantity: int,
        origin: str,
        consumed_by: User,
        reference: str = "",
        used_on: date | None = None,
    ) -> StockConsumption:
        """Descuenta de un lote concreto, p. ej. el de la vacuna que se aplicó (US_VET_03).

        A diferencia de ``deduct``, que escoge los lotes por vencimiento, aquí el lote lo
        indica quien registra el consumo. Rechaza un lote vencido en ``used_on`` (por defecto,
        hoy) o sin unidades suficientes. Actualiza la alerta de stock bajo igual que ``deduct``.
        """
        if quantity <= 0:
            raise InventoryBusinessRuleError("La cantidad a descontar debe ser mayor que cero.")
        if origin not in ConsumptionOrigin.values:
            raise InventoryBusinessRuleError("El origen del consumo no es válido.")

        batch = InventoryBatch.objects.select_for_update().select_related("item").get(pk=batch.pk)
        used_on = used_on or timezone.localdate()
        if batch.expiration_date < used_on:
            raise InventoryBusinessRuleError(
                f"El lote {batch.lot_number} venció el {batch.expiration_date:%d/%m/%Y}."
            )
        if batch.quantity_remaining < quantity:
            raise InventoryBusinessRuleError(
                f"Stock insuficiente en el lote {batch.lot_number}: "
                f"solicitado {quantity}, disponible {batch.quantity_remaining}."
            )

        batch.quantity_remaining -= quantity
        batch.save(update_fields=["quantity_remaining"])
        consumption = StockConsumption.objects.create(
            item=batch.item,
            batch=batch,
            quantity=quantity,
            origin=origin,
            consumed_by=consumed_by,
            reference=reference,
        )
        sync_low_stock_alert(batch.item)
        return consumption


# --- Existencias para recetar y consumo manual (FR_28, FR_29, BR_15) -------------------

# Lo que se registra a mano: insumos de procedimientos y medicamentos aplicados en la clínica.
# Las vacunas se descuentan al registrar la vacunación.
MANUAL_CONSUMPTION_TYPES = (InventoryItemType.SUPPLY, InventoryItemType.MEDICINE)


def stock_items(item_types, today: date | None = None):
    """Ítems activos de esos tipos con sus unidades usables hoy (sin lotes vencidos)."""
    today = today or timezone.localdate()
    return (
        InventoryItem.objects.filter(is_active=True, item_type__in=item_types)
        .annotate(
            available=Coalesce(
                Sum("batches__quantity_remaining", filter=Q(batches__expiration_date__gte=today)),
                0,
            )
        )
        .order_by("name")
    )


def register_manual_consumption(
    *, item: InventoryItem, quantity: int, consumed_by: User, notes: str = ""
) -> list[StockConsumption]:
    """Insumos usados en la atención, registrados por el veterinario o el asistente."""
    if item.item_type not in MANUAL_CONSUMPTION_TYPES or not item.is_active:
        raise InventoryBusinessRuleError(
            "Solo se registran a mano insumos y medicamentos activos; "
            "las vacunas se descuentan al registrar la vacunación."
        )
    return InventoryService.deduct(
        item, quantity, ConsumptionOrigin.SUPPLY, consumed_by, reference=notes.strip()
    )


def manual_consumptions():
    return (
        StockConsumption.objects.filter(origin=ConsumptionOrigin.SUPPLY)
        .select_related("item", "batch", "consumed_by")
        .order_by("-consumed_at")
    )
