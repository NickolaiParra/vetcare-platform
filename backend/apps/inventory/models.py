"""Modelos del módulo Farmacia e inventario (modelo relacional del Workshop 2).

El stock se administra por lote (BR_27). Las entradas solo se registran mediante recepciones
(BR_28) y los consumos descuentan existencias mediante transacciones atómicas (BR_29).
"""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class InventoryItemType(models.TextChoices):
    MEDICINE = "MEDICINE", "Medicamento"
    VACCINE = "VACCINE", "Vacuna"
    SUPPLY = "SUPPLY", "Insumo"


class Supplier(models.Model):
    id = models.AutoField(primary_key=True, db_column="supplier_id")
    name = models.CharField(max_length=150)
    contact_name = models.CharField(max_length=100, blank=True)
    email = models.EmailField(max_length=255, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "supplier"
        ordering = ["name"]
        verbose_name = "proveedor"
        verbose_name_plural = "proveedores"

    def __str__(self) -> str:
        return self.name


class InventoryItem(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="inventory_item_id"
    )
    name = models.CharField(max_length=150)
    item_type = models.CharField(max_length=10, choices=InventoryItemType.choices)
    sku = models.CharField(max_length=50, blank=True)
    minimum_threshold = models.PositiveIntegerField(default=0)
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="inventory_items",
        db_column="supplier_id",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "inventory_item"
        ordering = ["name"]
        verbose_name = "ítem de inventario"
        verbose_name_plural = "ítems de inventario"
        constraints = [
            models.UniqueConstraint(fields=["name", "item_type"], name="unique_inventory_item"),
        ]

    def __str__(self) -> str:
        return f"{self.name} · {self.get_item_type_display()}"

    @property
    def available_quantity(self) -> int:
        """Unidades que se pueden usar hoy: las de los lotes que no han vencido."""
        usable = self.batches.filter(expiration_date__gte=timezone.localdate())
        return sum(usable.values_list("quantity_remaining", flat=True))

    @property
    def is_below_threshold(self) -> bool:
        return self.available_quantity < self.minimum_threshold


class Vaccine(models.Model):
    """Datos propios de un ítem de tipo vacuna (tabla ``vaccine`` del Workshop 2, BR_14).

    Con el intervalo de revacunación se calcula la próxima dosis al aplicarla (FR_27).
    """

    item = models.OneToOneField(
        InventoryItem,
        on_delete=models.PROTECT,
        primary_key=True,
        related_name="vaccine",
        db_column="inventory_item_id",
        limit_choices_to={"item_type": InventoryItemType.VACCINE},
    )
    revaccination_interval_days = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Días hasta la siguiente dosis. Vacío si es de dosis única.",
    )
    target_disease = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "vaccine"
        ordering = ["item__name"]
        verbose_name = "vacuna"
        verbose_name_plural = "vacunas"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(revaccination_interval_days__isnull=True)
                | models.Q(revaccination_interval_days__gte=1),
                name="vaccine_interval_positive",
            ),
        ]

    def __str__(self) -> str:
        return self.item.name

    def clean(self):
        if self.item_id and self.item.item_type != InventoryItemType.VACCINE:
            raise ValidationError({"item": "El ítem debe ser de tipo vacuna."})


class PurchaseReceipt(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="purchase_receipt_id"
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="purchase_receipts",
        db_column="supplier_id",
    )
    receipt_number = models.CharField(max_length=100)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="purchase_receipts",
        db_column="received_by_user_id",
    )
    received_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "purchase_receipt"
        ordering = ["-received_at"]
        verbose_name = "recepción de compra"
        verbose_name_plural = "recepciones de compra"
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "receipt_number"], name="unique_supplier_receipt"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.receipt_number} · {self.supplier}"


class InventoryBatch(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="inventory_batch_id"
    )
    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name="batches",
        db_column="inventory_item_id",
    )
    purchase_receipt = models.ForeignKey(
        PurchaseReceipt,
        on_delete=models.PROTECT,
        related_name="batches",
        db_column="purchase_receipt_id",
    )
    lot_number = models.CharField(max_length=100)
    expiration_date = models.DateField()
    quantity_received = models.PositiveIntegerField()
    quantity_remaining = models.PositiveIntegerField()

    class Meta:
        db_table = "inventory_batch"
        ordering = ["expiration_date", "lot_number"]
        verbose_name = "lote de inventario"
        verbose_name_plural = "lotes de inventario"
        constraints = [
            models.UniqueConstraint(fields=["item", "lot_number"], name="unique_item_lot"),
            models.CheckConstraint(
                condition=models.Q(quantity_remaining__lte=models.F("quantity_received")),
                name="remaining_not_over_received",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item.name} · lote {self.lot_number}"


class ConsumptionOrigin(models.TextChoices):
    PRESCRIPTION = "PRESCRIPTION", "Prescripción"
    VACCINATION = "VACCINATION", "Vacunación"
    SUPPLY = "SUPPLY", "Consumo de insumos"
    ADJUSTMENT = "ADJUSTMENT", "Ajuste"


class StockConsumption(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="stock_consumption_id"
    )
    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name="consumptions",
        db_column="inventory_item_id",
    )
    batch = models.ForeignKey(
        InventoryBatch,
        on_delete=models.PROTECT,
        related_name="consumptions",
        db_column="inventory_batch_id",
    )
    quantity = models.PositiveIntegerField()
    origin = models.CharField(max_length=20, choices=ConsumptionOrigin.choices)
    consumed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stock_consumptions",
        db_column="consumed_by_user_id",
    )
    consumed_at = models.DateTimeField(default=timezone.now)
    reference = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "stock_consumption"
        ordering = ["-consumed_at"]
        verbose_name = "consumo de stock"
        verbose_name_plural = "consumos de stock"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="consumption_quantity_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.quantity} × {self.item.name}"


class StockAlertType(models.TextChoices):
    LOW_STOCK = "LOW_STOCK", "Stock bajo"
    EXPIRATION = "EXPIRATION", "Próximo a vencer"


class StockAlert(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="stock_alert_id"
    )
    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name="alerts",
        db_column="inventory_item_id",
    )
    alert_type = models.CharField(max_length=15, choices=StockAlertType.choices)
    generated_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "stock_alert"
        ordering = ["-generated_at"]
        verbose_name = "alerta de stock"
        verbose_name_plural = "alertas de stock"
        constraints = [
            models.UniqueConstraint(
                fields=["item", "alert_type"],
                condition=models.Q(resolved_at__isnull=True),
                name="uniq_open_alert_item_type",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item.name} · {self.get_alert_type_display()}"
