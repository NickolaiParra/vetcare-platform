"""Lógica de negocio del módulo Farmacia e inventario. Las vistas llaman a estas funciones."""

from django.db import transaction
from django.db.models import ProtectedError

from apps.accounts.models import User

from .models import (
    ConsumptionOrigin,
    InventoryBatch,
    InventoryItem,
    PurchaseReceipt,
    StockConsumption,
    Supplier,
)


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
    return InventoryItem.objects.select_related("supplier")


@transaction.atomic
def create_inventory_item(**data) -> InventoryItem:
    return InventoryItem.objects.create(**data)


@transaction.atomic
def update_inventory_item(item: InventoryItem, **data) -> InventoryItem:
    for field, value in data.items():
        setattr(item, field, value)
    if data:
        item.save(update_fields=list(data))
    return item


@transaction.atomic
def delete_inventory_item(item: InventoryItem) -> None:
    if item.batches.exists() or item.consumptions.exists() or item.alerts.exists():
        raise InventoryBusinessRuleError(
            "No se puede eliminar un ítem con lotes, consumos o alertas asociadas."
        )
    try:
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

        batches = list(
            InventoryBatch.objects.select_for_update()
            .filter(item_id=item.pk)
            .order_by("expiration_date", "lot_number")
        )
        available = sum(batch.quantity_remaining for batch in batches)
        if available < quantity:
            raise InventoryBusinessRuleError(
                f"Stock insuficiente: solicitado {quantity}, disponible {available}."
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

        return consumptions
