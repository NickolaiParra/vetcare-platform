"""Vistas (endpoints) del módulo Agenda y citas.

Solo validan la entrada, llaman a services y responden.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.exceptions import ValidationError

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole
from apps.accounts.services import BusinessRuleError

from . import services
from .serializers import VeterinarianScheduleSerializer, VeterinarianTimeOffSerializer

# El administrador define los horarios y las ausencias de cada veterinario (FR_37, US_ADMIN_03).
ADMIN_ONLY = [HasRole(RoleName.ADMINISTRATOR)]

VETERINARIAN_FILTER = OpenApiParameter(
    "veterinarian",
    str,
    description="Filtra por el id del veterinario.",
)


def _business_error(exc: BusinessRuleError) -> ValidationError:
    return ValidationError({"detail": str(exc), "code": "business_rule"})


@extend_schema_view(
    list=extend_schema(
        summary="Listar bloques de horario semanal de los veterinarios",
        parameters=[VETERINARIAN_FILTER],
    ),
)
class VeterinarianScheduleViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Horario semanal de cada veterinario (FR_37). Solo administradores."""

    permission_classes = ADMIN_ONLY
    serializer_class = VeterinarianScheduleSerializer

    def get_queryset(self):
        queryset = services.schedule_queryset()
        veterinarian = self.request.query_params.get("veterinarian")
        if veterinarian:
            queryset = queryset.filter(veterinarian_id=veterinarian)
        return queryset

    def perform_create(self, serializer):
        try:
            serializer.instance = services.create_schedule(**serializer.validated_data)
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc

    def perform_update(self, serializer):
        try:
            serializer.instance = services.update_schedule(
                serializer.instance, **serializer.validated_data
            )
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc

    def perform_destroy(self, instance):
        services.delete_schedule(instance)


@extend_schema_view(
    list=extend_schema(
        summary="Listar ausencias de los veterinarios",
        parameters=[VETERINARIAN_FILTER],
    ),
)
class VeterinarianTimeOffViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Ausencias de cada veterinario; fuera de ellas no se ofrecen franjas (FR_37, BR_18)."""

    permission_classes = ADMIN_ONLY
    serializer_class = VeterinarianTimeOffSerializer

    def get_queryset(self):
        queryset = services.time_off_queryset()
        veterinarian = self.request.query_params.get("veterinarian")
        if veterinarian:
            queryset = queryset.filter(veterinarian_id=veterinarian)
        return queryset

    def perform_create(self, serializer):
        try:
            serializer.instance = services.create_time_off(**serializer.validated_data)
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc

    def perform_update(self, serializer):
        try:
            serializer.instance = services.update_time_off(
                serializer.instance, **serializer.validated_data
            )
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc

    def perform_destroy(self, instance):
        services.delete_time_off(instance)
