"""Lógica de negocio del módulo Farmacia e inventario. Las vistas llaman a estas funciones."""

from django.db import transaction
from django.db.models import ProtectedError

from .models import InventoryItem, Supplier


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
