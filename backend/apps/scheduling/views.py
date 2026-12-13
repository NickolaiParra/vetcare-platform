"""Vistas (endpoints) del módulo Agenda y citas.

Solo validan la entrada, llaman a services y responden.
"""

from datetime import timedelta

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole, RoleActionPermission, has_any_role
from apps.accounts.serializers import ErrorSerializer
from apps.accounts.services import BusinessRuleError

from . import services
from .models import ServiceType
from .serializers import (
    AppointmentRequestSerializer,
    AppointmentSerializer,
    AvailableSlotsQuerySerializer,
    AvailableSlotsSerializer,
    VeterinarianScheduleSerializer,
    VeterinarianTimeOffSerializer,
)

# El administrador define los horarios y las ausencias de cada veterinario (FR_37, US_ADMIN_03).
ADMIN_ONLY = [HasRole(RoleName.ADMINISTRATOR)]

# El propietario y la recepción ven las franjas disponibles para citar (FR_38).
SLOT_ROLES = (RoleName.OWNER, RoleName.RECEPTIONIST)

VETERINARIAN_FILTER = OpenApiParameter(
    "veterinarian",
    str,
    description="Filtra por el id del veterinario.",
)

DATE_FILTER = OpenApiParameter(
    "date",
    OpenApiTypes.DATE,
    required=True,
    description="Día consultado, en formato AAAA-MM-DD.",
)

SERVICE_TYPE_FILTER = OpenApiParameter(
    "service_type",
    str,
    required=True,
    enum=[choice[0] for choice in ServiceType.choices],
    description="Tipo de servicio de la cita (FR_30); el servidor deriva la duración de la franja.",
)

EXCLUDE_APPOINTMENT_FILTER = OpenApiParameter(
    "exclude_appointment",
    OpenApiTypes.UUID,
    description="Id de la cita que se aparta del cálculo para no bloquearse a sí misma "
    "(solo recepción; FR_32, FR_36, FR_40).",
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


@extend_schema(
    summary="Franjas disponibles para citas en un día",
    description=(
        "Franjas libres de cada veterinario en la fecha indicada: dentro de su horario semanal, "
        "fuera de sus ausencias, sin citas superpuestas y con al menos un consultorio disponible "
        "(FR_38, BR_18)."
    ),
    parameters=[DATE_FILTER, VETERINARIAN_FILTER, SERVICE_TYPE_FILTER, EXCLUDE_APPOINTMENT_FILTER],
    responses={200: AvailableSlotsSerializer, 400: ErrorSerializer, 403: ErrorSerializer},
)
@api_view(["GET"])
@permission_classes([HasRole(*SLOT_ROLES)])
def available_slots(request):
    """Franjas disponibles para citas (FR_38, BR_18). Propietario o recepción."""
    query = AvailableSlotsQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    validated = query.validated_data
    service_type = validated["service_type"]
    exclude_appointment = validated.get("exclude_appointment")
    if exclude_appointment is not None and not has_any_role(request, [RoleName.RECEPTIONIST]):
        raise PermissionDenied("Solo la recepción puede apartar una cita del cálculo.")
    slot_duration = services.slot_duration_for(service_type)
    slots = services.available_slots(
        day=validated["date"],
        veterinarian=validated.get("veterinarian"),
        slot_duration=slot_duration,
        exclude_appointment=exclude_appointment,
    )
    payload = {
        "date": validated["date"],
        "service_type": service_type,
        "slot_duration_minutes": int(slot_duration / timedelta(minutes=1)),
        "slots": slots,
    }
    # Solo la recepción ve los consultorios libres de cada franja (FR_36).
    show_rooms = has_any_role(request, [RoleName.RECEPTIONIST])
    return Response(AvailableSlotsSerializer(payload, context={"show_rooms": show_rooms}).data)


@extend_schema_view(
    create=extend_schema(
        summary="Solicitar una cita en línea",
        description=(
            "El propietario solicita una cita eligiendo mascota, tipo de servicio y una franja "
            "de las ofrecidas en available-slots (FR_30, US_OWNER_01). La cita queda pendiente "
            "hasta que la recepción la confirma, asignándole veterinario y consultorio (FR_32, "
            "FR_36), y se le avisa por correo (FR_31, BR_16, BR_21)."
        ),
        request=AppointmentRequestSerializer,
        responses={201: AppointmentSerializer, 400: ErrorSerializer},
    ),
)
class AppointmentViewSet(mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Citas del módulo Agenda: hoy solo la solicitud en línea del propietario (FR_30, BR_16).

    Permisos por acción para que T26 (recepción) y T43 (propietario) reutilicen la misma ruta
    sin reestructurar: solo ``create`` está permitido y solo para el propietario; cualquier
    acción que no aparezca en ``role_permissions`` queda denegada por defecto.
    """

    permission_classes = [RoleActionPermission]
    # La solicitud de cita en línea la hace el propietario (FR_30, US_OWNER_01).
    role_permissions = {
        "create": [RoleName.OWNER],
    }
    serializer_class = AppointmentSerializer

    def create(self, request):
        data = AppointmentRequestSerializer(data=request.data, context={"request": request})
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        pet = values.pop("pet")
        try:
            appointment = services.request_appointment(
                owner_user=request.user, pet=pet, **values
            )
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc
        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)
