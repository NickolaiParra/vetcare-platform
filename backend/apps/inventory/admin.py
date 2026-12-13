from django.contrib import admin

from .models import (
    InventoryBatch,
    InventoryItem,
    PurchaseReceipt,
    StockAlert,
    StockConsumption,
    Supplier,
    Vaccine,
)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ["name", "contact_name", "phone", "email"]
    search_fields = ["name", "contact_name", "email", "phone"]


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ["name", "item_type", "minimum_threshold", "supplier", "is_active"]
    list_filter = ["item_type", "is_active", "supplier"]
    search_fields = ["name", "sku", "supplier__name"]


@admin.register(PurchaseReceipt)
class PurchaseReceiptAdmin(admin.ModelAdmin):
    list_display = ["receipt_number", "supplier", "received_by", "received_at"]
    list_filter = ["supplier", "received_at"]
    search_fields = ["receipt_number", "supplier__name"]
    raw_id_fields = ["supplier", "received_by"]


@admin.register(InventoryBatch)
class InventoryBatchAdmin(admin.ModelAdmin):
    list_display = [
        "item",
        "lot_number",
        "expiration_date",
        "quantity_received",
        "quantity_remaining",
    ]
    list_filter = ["expiration_date", "item"]
    search_fields = ["lot_number", "item__name"]
    raw_id_fields = ["item", "purchase_receipt"]


@admin.register(StockConsumption)
class StockConsumptionAdmin(admin.ModelAdmin):
    list_display = ["item", "batch", "quantity", "origin", "consumed_by", "consumed_at"]
    list_filter = ["origin", "consumed_at"]
    search_fields = ["item__name", "batch__lot_number", "reference"]
    raw_id_fields = ["item", "batch", "consumed_by"]


@admin.register(StockAlert)
class StockAlertAdmin(admin.ModelAdmin):
    list_display = ["item", "alert_type", "generated_at", "resolved_at"]
    list_filter = ["alert_type", "resolved_at"]
    search_fields = ["item__name"]
    raw_id_fields = ["item"]


@admin.register(Vaccine)
class VaccineAdmin(admin.ModelAdmin):
    """Intervalo de revacunación y enfermedad de cada vacuna del inventario (T39)."""

    list_display = ["item", "target_disease", "revaccination_interval_days"]
    search_fields = ["item__name", "target_disease"]
    autocomplete_fields = ["item"]
