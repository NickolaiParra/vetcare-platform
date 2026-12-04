"""Serializers (DTO de entrada y salida) del módulo Farmacia e inventario."""

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import (
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    StockAlert,
    Supplier,
)


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "contact_name", "email", "phone", "address", "is_active"]
        read_only_fields = ["id"]


class InventoryItemSerializer(serializers.ModelSerializer):
    # Datos de la vacuna (T39, BR_14). Solo aplican si el tipo es VACCINE; en otros tipos
    # se devuelven en null y lo que se envíe se ignora.
    revaccination_interval_days = serializers.IntegerField(
        source="vaccine.revaccination_interval_days",
        min_value=1,
        required=False,
        allow_null=True,
        help_text="Días hasta la siguiente dosis. Vacío si es de dosis única.",
    )
    target_disease = serializers.CharField(
        source="vaccine.target_disease",
        max_length=100,
        required=False,
        allow_null=True,
        allow_blank=True,
    )

    class Meta:
        model = InventoryItem
        fields = [
            "id",
            "name",
            "item_type",
            "sku",
            "minimum_threshold",
            "supplier",
            "is_active",
            "revaccination_interval_days",
            "target_disease",
        ]
        read_only_fields = ["id"]

    def validate(self, attrs):
        item_type = attrs.get("item_type", getattr(self.instance, "item_type", None))
        if item_type != InventoryItemType.VACCINE:
            attrs.pop("vaccine", None)
            vaccine = getattr(self.instance, "vaccine", None) if self.instance else None
            if vaccine is not None and vaccine.vaccinations.exists():
                message = "Esta vacuna ya se aplicó a pacientes: no se puede cambiar su tipo."
                raise serializers.ValidationError({"item_type": message})
        elif attrs.get("vaccine", {}).get("target_disease", "") is None:
            attrs["vaccine"]["target_disease"] = ""
        return attrs


class PurchaseReceiptItemInputSerializer(serializers.Serializer):
    item = serializers.PrimaryKeyRelatedField(
        queryset=InventoryItem.objects.filter(is_active=True)
    )
    lot_number = serializers.CharField(max_length=100)
    expiration_date = serializers.DateField()
    quantity_received = serializers.IntegerField(min_value=1)


class InventoryBatchReadSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_type = serializers.CharField(source="item.item_type", read_only=True)
    item_is_active = serializers.BooleanField(source="item.is_active", read_only=True)
    supplier_id = serializers.IntegerField(source="item.supplier_id", read_only=True)
    supplier_name = serializers.CharField(source="item.supplier.name", read_only=True)
    minimum_threshold = serializers.IntegerField(source="item.minimum_threshold", read_only=True)

    class Meta:
        model = InventoryBatch
        fields = [
            "id",
            "item",
            "item_name",
            "item_type",
            "item_is_active",
            "supplier_id",
            "supplier_name",
            "minimum_threshold",
            "lot_number",
            "expiration_date",
            "quantity_received",
            "quantity_remaining",
        ]
        read_only_fields = fields


class SupplierContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["name", "contact_name", "email", "phone", "address"]


class ExpirationBatchSerializer(serializers.Serializer):
    lot_number = serializers.CharField()
    expiration_date = serializers.DateField()
    quantity_remaining = serializers.IntegerField()
    days_until_expiration = serializers.IntegerField()


class StockAlertSerializer(serializers.ModelSerializer):
    item = serializers.UUIDField(source="item_id", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_type = serializers.CharField(source="item.item_type", read_only=True)
    available_quantity = serializers.IntegerField(read_only=True)
    minimum_threshold = serializers.IntegerField(source="item.minimum_threshold", read_only=True)
    supplier = SupplierContactSerializer(source="item.supplier", read_only=True)
    expiration_batch = serializers.SerializerMethodField()

    class Meta:
        model = StockAlert
        fields = [
            "id",
            "alert_type",
            "generated_at",
            "item",
            "item_name",
            "item_type",
            "available_quantity",
            "minimum_threshold",
            "supplier",
            "expiration_batch",
        ]
        read_only_fields = fields

    @extend_schema_field(ExpirationBatchSerializer(allow_null=True))
    def get_expiration_batch(self, alert):
        if alert.alert_type != "EXPIRATION":
            return None
        batches = getattr(alert.item, "alert_expiring_batches", [])
        if not batches:
            return None

        batch = batches[0]
        days_until_expiration = (batch.expiration_date - timezone.localdate()).days
        return {
            "lot_number": batch.lot_number,
            "expiration_date": batch.expiration_date,
            "quantity_remaining": batch.quantity_remaining,
            "days_until_expiration": days_until_expiration,
        }


class InventoryDashboardSerializer(serializers.Serializer):
    low_stock_count = serializers.IntegerField()
    expiration_count = serializers.IntegerField()
    alerts = StockAlertSerializer(many=True)


class PurchaseReceiptSerializer(serializers.ModelSerializer):
    items = PurchaseReceiptItemInputSerializer(many=True, write_only=True)
    batches = InventoryBatchReadSerializer(many=True, read_only=True)

    class Meta:
        model = PurchaseReceipt
        fields = [
            "id",
            "supplier",
            "receipt_number",
            "received_by",
            "received_at",
            "notes",
            "items",
            "batches",
        ]
        read_only_fields = ["id", "received_by", "received_at"]

    def validate(self, attrs):
        items = attrs.get("items", [])
        if not items:
            raise serializers.ValidationError({"items": "Agregue al menos un ítem."})
        return attrs
