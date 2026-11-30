"""Serializers (DTO de entrada y salida) del módulo Farmacia e inventario."""

from rest_framework import serializers

from .models import InventoryBatch, InventoryItem, PurchaseReceipt, Supplier


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "contact_name", "email", "phone", "address", "is_active"]
        read_only_fields = ["id"]


class InventoryItemSerializer(serializers.ModelSerializer):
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
        ]
        read_only_fields = ["id"]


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
