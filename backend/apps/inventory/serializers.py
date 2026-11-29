"""Serializers (DTO de entrada y salida) del módulo Farmacia e inventario."""

from rest_framework import serializers

from .models import InventoryItem, Supplier


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "contact_name", "email", "phone", "address"]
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
