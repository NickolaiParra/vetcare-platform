"""Vistas (endpoints) del módulo Farmacia e inventario.

Solo validan la entrada, llaman a services y responden.
"""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole

from . import services
from .serializers import (
    InventoryBatchReadSerializer,
    InventoryDashboardSerializer,
    InventoryItemSerializer,
    ManualConsumptionWriteSerializer,
    PurchaseReceiptSerializer,
    StockConsumptionSerializer,
    StockItemSerializer,
    SupplierSerializer,
)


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


class PurchaseReceiptViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [HasRole(RoleName.ADMINISTRATOR)]
    serializer_class = PurchaseReceiptSerializer

    def get_queryset(self):
        return services.purchase_receipt_queryset()

    def perform_create(self, serializer):
        data = serializer.validated_data.copy()
        items = data.pop("items")
        try:
            serializer.instance = services.create_purchase_receipt(
                **data,
                items=items,
                received_by=self.request.user,
            )
        except services.InventoryBusinessRuleError as exc:
            raise ValidationError({"detail": str(exc), "code": "business_rule"}) from exc


class InventoryBatchViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [HasRole(RoleName.ADMINISTRATOR, RoleName.ASSISTANT)]
    serializer_class = InventoryBatchReadSerializer

    def get_queryset(self):
        return services.inventory_batch_queryset()


class InventoryDashboardView(APIView):
    permission_classes = [HasRole(RoleName.ADMINISTRATOR)]

    @extend_schema(
        summary="Consultar el tablero de alertas de inventario",
        responses=InventoryDashboardSerializer,
    )
    def get(self, request):
        serializer = InventoryDashboardSerializer(services.inventory_dashboard())
        return Response(serializer.data)


# --- Existencias y consumo manual (FR_28, FR_29, BR_15) -----------------------------------

# Quienes atienden recetan y gastan insumos: el veterinario y el asistente.
CLINICAL_STAFF = (RoleName.VETERINARIAN, RoleName.ASSISTANT)


class StockItemsView(APIView):
    permission_classes = [HasRole(*CLINICAL_STAFF)]

    @extend_schema(
        summary="Ítems con su stock usable",
        description=(
            "Ítems activos con las unidades de lotes sin vencer. `?item_type=MEDICINE` para "
            "recetar; sin filtro, insumos y medicamentos (lo que se registra a mano)."
        ),
        parameters=[
            OpenApiParameter(
                "item_type", OpenApiTypes.STR, enum=["MEDICINE", "SUPPLY"], required=False
            )
        ],
        responses=StockItemSerializer(many=True),
    )
    def get(self, request):
        item_type = request.query_params.get("item_type")
        types = (
            [item_type]
            if item_type in services.MANUAL_CONSUMPTION_TYPES
            else list(services.MANUAL_CONSUMPTION_TYPES)
        )
        return Response(StockItemSerializer(services.stock_items(types), many=True).data)


class ManualConsumptionView(APIView):
    """Insumos gastados en la atención, que no van en una receta (BR_29)."""

    permission_classes = [HasRole(*CLINICAL_STAFF)]
    RECENT = 50

    @extend_schema(
        summary="Últimos consumos de insumos registrados a mano",
        responses=StockConsumptionSerializer(many=True),
    )
    def get(self, request):
        recent = services.manual_consumptions()[: self.RECENT]
        return Response(StockConsumptionSerializer(recent, many=True).data)

    @extend_schema(
        summary="Registrar un consumo de insumos",
        description=(
            "Descuenta del lote que vence primero, sin lotes vencidos. Responde una fila por "
            "lote usado. 400 si no alcanza o si el ítem es una vacuna o está inactivo."
        ),
        request=ManualConsumptionWriteSerializer,
        responses={201: StockConsumptionSerializer(many=True)},
    )
    def post(self, request):
        data = ManualConsumptionWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            consumptions = services.register_manual_consumption(
                consumed_by=request.user, **data.validated_data
            )
        except services.InventoryBusinessRuleError as exc:
            return Response(
                {"detail": str(exc), "code": "business_rule"}, status=status.HTTP_400_BAD_REQUEST
            )
        rows = services.manual_consumptions().filter(pk__in=[c.pk for c in consumptions])
        return Response(
            StockConsumptionSerializer(rows, many=True).data, status=status.HTTP_201_CREATED
        )
