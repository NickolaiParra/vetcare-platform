"""Vistas (endpoints) del módulo Farmacia e inventario.

Solo validan la entrada, llaman a services y responden.
"""

from rest_framework import mixins, status, viewsets
from rest_framework.response import Response

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole

from . import services
from .serializers import InventoryItemSerializer, SupplierSerializer


class SupplierViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [HasRole(RoleName.ADMINISTRATOR)]
    serializer_class = SupplierSerializer

    def get_queryset(self):
        return services.supplier_queryset()

    def perform_create(self, serializer):
        serializer.instance = services.create_supplier(**serializer.validated_data)

    def perform_update(self, serializer):
        serializer.instance = services.update_supplier(
            serializer.instance, **serializer.validated_data
        )

    def destroy(self, request, *args, **kwargs):
        supplier = self.get_object()
        try:
            services.delete_supplier(supplier)
        except services.InventoryBusinessRuleError as exc:
            return Response(
                {"detail": str(exc), "code": "business_rule"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class InventoryItemViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [HasRole(RoleName.ADMINISTRATOR)]
    serializer_class = InventoryItemSerializer

    def get_queryset(self):
        return services.inventory_item_queryset()

    def perform_create(self, serializer):
        serializer.instance = services.create_inventory_item(**serializer.validated_data)

    def perform_update(self, serializer):
        serializer.instance = services.update_inventory_item(
            serializer.instance, **serializer.validated_data
        )

    def destroy(self, request, *args, **kwargs):
        item = self.get_object()
        try:
            services.delete_inventory_item(item)
        except services.InventoryBusinessRuleError as exc:
            return Response(
                {"detail": str(exc), "code": "business_rule"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
