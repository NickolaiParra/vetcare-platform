"""Vistas (endpoints) del módulo Agenda y citas.

Solo validan la entrada, llaman a services y responden.
"""

from datetime import timedelta

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole, RoleActionPermission, has_any_role
from apps.accounts.serializers import ErrorSerializer
from apps.accounts.services import BusinessRuleError

from . import services
from .models import AppointmentStatus, ServiceType
from .serializers import (
    AppointmentListQuerySerializer,
    AppointmentRequestSerializer,
    AppointmentSerializer,
    AssignAppointmentSerializer,
    AvailableSlotsQuerySerializer,
    AvailableSlotsSerializer,
    ConfirmAppointmentSerializer,
    OwnerRescheduleSerializer,
    RescheduleAppointmentSerializer,
    VeterinarianScheduleSerializer,
    VeterinarianTimeOffSerializer,
)

# El administrador define los horarios y las ausencias de cada veterinario (FR_37, US_ADMIN_03).
# El administrador define horarios y ausencias (FR_37); la recepción los consulta para
# ubicar las citas en la agenda del día.
AGENDA_READ_PERMISSIONS = {
    "list": [RoleName.ADMINISTRATOR, RoleName.RECEPTIONIST],
    "retrieve": [RoleName.ADMINISTRATOR, RoleName.RECEPTIONIST],
    "create": [RoleName.ADMINISTRATOR],
    "update": [RoleName.ADMINISTRATOR],
    "partial_update": [RoleName.ADMINISTRATOR],
    "destroy": [RoleName.ADMINISTRATOR],
}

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

STATUS_FILTER = OpenApiParameter(
    "status",
    str,
    enum=[choice[0] for choice in AppointmentStatus.choices],
    description="Filtra las citas por estado (p. ej. PENDING para las solicitudes por confirmar).",
)

APPOINTMENT_DATE_FILTER = OpenApiParameter(
    "date",
    OpenApiTypes.DATE,
    description="Solo las citas que empiezan ese día (hora local de la clínica), en formato "
    "AAAA-MM-DD: la agenda diaria de la recepción.",
)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "El recurso cambió mientras se procesaba la solicitud."
    default_code = "conflict"


def _business_error(exc: BusinessRuleError) -> APIException:
    # Una carrera con otra recepción (la cita cambió de día durante la operación) no es una
    # elección inválida: 409 con su propio código para que el cliente recargue y reintente.
    if isinstance(exc, services.AppointmentChangedError):
        return Conflict({"detail": str(exc), "code": "appointment_changed"})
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
    """Horario semanal de cada veterinario (FR_37). Lo define el administrador; recepción lo ve."""

    permission_classes = [RoleActionPermission]
    role_permissions = AGENDA_READ_PERMISSIONS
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

    permission_classes = [RoleActionPermission]
    role_permissions = AGENDA_READ_PERMISSIONS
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
    # La recepción aparta cualquier cita; el propietario, solo una suya al reprogramarla (FR_40).
    if (
        exclude_appointment is not None
        and not has_any_role(request, [RoleName.RECEPTIONIST])
        and exclude_appointment.owner.user_id != request.user.pk
    ):
        raise PermissionDenied("Solo puedes apartar del cálculo una cita tuya.")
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
    list=extend_schema(
        summary="Listar citas",
        description=(
            "Citas de la clínica, con la más próxima primero (FR_32–FR_34). La recepción usa "
            "este listado para confirmar, reprogramar y cancelar solicitudes, y con date arma "
            "la agenda del día (T27)."
        ),
        parameters=[STATUS_FILTER, APPOINTMENT_DATE_FILTER],
        responses={200: AppointmentSerializer, 400: ErrorSerializer, 403: ErrorSerializer},
    ),
    agenda=extend_schema(
        summary="Mi agenda (veterinario)",
        description=(
            "Citas confirmadas, completadas o con inasistencia del veterinario en sesión, el día "
            "indicado (hoy si no se envía), por hora. Sin paginar."
        ),
        parameters=[APPOINTMENT_DATE_FILTER],
        responses={200: AppointmentSerializer(many=True), 403: ErrorSerializer},
    ),
    complete=extend_schema(
        summary="Marcar una cita como atendida",
        description=(
            "El veterinario asignado cierra su cita confirmada como completada, desde el día de "
            "la cita. Las de otro veterinario responden 404."
        ),
        request=None,
        responses={200: AppointmentSerializer, 400: ErrorSerializer, 404: ErrorSerializer},
    ),
    no_show=extend_schema(
        summary="Marcar inasistencia",
        description=(
            "La mascota no llegó a una cita confirmada cuya hora ya pasó. La marca el "
            "veterinario asignado o la recepción."
        ),
        request=None,
        responses={200: AppointmentSerializer, 400: ErrorSerializer, 404: ErrorSerializer},
    ),
    mine=extend_schema(
        summary="Mis citas (portal del propietario)",
        description=(
            "Citas de la ficha de propietario de esta cuenta, con la más próxima primero. La usa "
            "el portal para ver el estado de las solicitudes (FR_30); T43 (FR_39, FR_40) "
            "reutilizará esta acción."
        ),
        parameters=[STATUS_FILTER, APPOINTMENT_DATE_FILTER],
        responses={200: AppointmentSerializer, 400: ErrorSerializer, 403: ErrorSerializer},
    ),
    retrieve=extend_schema(
        summary="Detalle de una cita",
        responses={200: AppointmentSerializer, 404: ErrorSerializer},
    ),
    confirm=extend_schema(
        summary="Confirmar una solicitud pendiente",
        description=(
            "La recepción confirma una cita pendiente asignándole veterinario y consultorio "
            "(FR_32, FR_36, US_RECEPTIONIST_02). La franja debe estar ofrecida para ese "
            "veterinario y el consultorio libre durante toda ella, sin doble reserva (BR_17)."
        ),
        request=ConfirmAppointmentSerializer,
        responses={
            200: AppointmentSerializer,
            400: ErrorSerializer,
            404: ErrorSerializer,
            409: ErrorSerializer,
        },
    ),
    reschedule=extend_schema(
        summary="Reprogramar una cita a otra franja",
        description=(
            "Cambia la franja de inicio de una cita pendiente o confirmada (FR_33) y, si se "
            "envían, su veterinario y/o consultorio en la misma operación (FR_36); el fin se "
            "recalcula con la duración del tipo de servicio y lo que no se envía se conserva. "
            "La nueva franja debe estar ofrecida para el veterinario resultante (o para "
            "cualquiera si la cita no tiene) y el consultorio resultante libre en ella, sin "
            "doble reserva (BR_17). Para reasignar sin cambiar la franja, usa assign. 409 "
            "(appointment_changed) si otra recepción movió la cita mientras tanto. El "
            "propietario también puede reprogramar sus propias citas (FR_40): solo envía "
            "scheduled_start, la franja debe estar ofrecida para cualquier veterinario y la "
            "cita vuelve a quedar pendiente, sin veterinario ni consultorio, para que la "
            "recepción la confirme."
        ),
        request=RescheduleAppointmentSerializer,
        responses={
            200: AppointmentSerializer,
            400: ErrorSerializer,
            404: ErrorSerializer,
            409: ErrorSerializer,
        },
    ),
    assign=extend_schema(
        summary="Asignar o reasignar veterinario y consultorio",
        description=(
            "Asigna veterinario y/o consultorio a una cita pendiente o confirmada sin cambiar "
            "su franja (FR_36), p. ej. cuando un consultorio entra en mantenimiento. Al menos "
            "uno de los dos es obligatorio; el estado no cambia, no puede haber doble reserva "
            "(BR_17) y solo se revalida lo que cambia: el veterinario nuevo debe tener la franja "
            "ofrecida y el consultorio nuevo debe estar libre en ella."
        ),
        request=AssignAppointmentSerializer,
        responses={
            200: AppointmentSerializer,
            400: ErrorSerializer,
            404: ErrorSerializer,
            409: ErrorSerializer,
        },
    ),
    cancel=extend_schema(
        summary="Cancelar una cita",
        description=(
            "Cancela una cita pendiente o confirmada (FR_34); su franja vuelve a ofrecerse en "
            "available-slots (BR_20). El propietario puede cancelar las suyas antes de que "
            "empiecen (FR_41); la recepción recibe un aviso."
        ),
        responses={
            200: AppointmentSerializer,
            400: ErrorSerializer,
            404: ErrorSerializer,
            409: ErrorSerializer,
        },
    ),
)
class AppointmentViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Citas del módulo Agenda: la solicitud en línea del propietario (T25, FR_30, BR_16) y
    la gestión en recepción — listar, confirmar, reprogramar, asignar y cancelar (T26,
    FR_32–FR_36).

    Permisos por acción para que T43 (propietario) reutilice la misma ruta sin reestructurar:
    cualquier acción que no aparezca en ``role_permissions`` queda denegada por defecto.
    """

    permission_classes = [RoleActionPermission]
    # La solicitud en línea la hace el propietario (FR_30); la gestión, la recepción (T26).
    role_permissions = {
        "create": [RoleName.OWNER],
        "mine": [RoleName.OWNER],
        "list": [RoleName.RECEPTIONIST],
        "retrieve": [RoleName.RECEPTIONIST],
        "confirm": [RoleName.RECEPTIONIST],
        # El propietario reprograma y cancela sus propias citas (T43, FR_40, FR_41).
        "reschedule": [RoleName.RECEPTIONIST, RoleName.OWNER],
        "assign": [RoleName.RECEPTIONIST],
        "cancel": [RoleName.RECEPTIONIST, RoleName.OWNER],
        # Agenda del veterinario (T33): ve sus citas y las cierra.
        "agenda": [RoleName.VETERINARIAN],
        "complete": [RoleName.VETERINARIAN],
        "no_show": [RoleName.VETERINARIAN, RoleName.RECEPTIONIST],
    }
    serializer_class = AppointmentSerializer

    def _as_owner(self) -> bool:
        """La petición actúa como propietario: tiene ese rol y no el de recepción."""
        return has_any_role(self.request, [RoleName.OWNER]) and not has_any_role(
            self.request, [RoleName.RECEPTIONIST]
        )

    def get_queryset(self):
        # Los filtros son de los listados; las acciones sobre una cita la buscan solo por id.
        if getattr(self, "swagger_fake_view", False):  # Generación del esquema OpenAPI.
            return services.appointment_queryset()
        if self.action in ("complete", "no_show") and not has_any_role(
            self.request, [RoleName.RECEPTIONIST]
        ):
            # El veterinario solo cierra sus citas: las de otros responden 404.
            return services.appointment_queryset().filter(veterinarian=self.request.user)
        if self.action not in ("list", "mine"):
            if self._as_owner():
                # El propietario solo encuentra sus citas: las de otros responden 404.
                owner = getattr(self.request.user, "owner_profile", None)
                if owner is None:
                    return services.appointment_queryset().none()
                return services.appointment_queryset(owner=owner)
            return services.appointment_queryset()
        query = AppointmentListQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)
        owner = None
        if self.action == "mine":
            owner = getattr(self.request.user, "owner_profile", None)
            if owner is None:
                raise _business_error(
                    BusinessRuleError("Tu cuenta no tiene una ficha de propietario vinculada.")
                )
        return services.appointment_queryset(
            status=query.validated_data.get("status"),
            day=query.validated_data.get("date"),
            owner=owner,
        )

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

    @action(detail=False, methods=["get"])
    def mine(self, request):
        """Mis citas: listado del propietario en sesión (portal). El queryset ya filtra por su
        ficha (get_queryset); aquí solo se reutiliza el listado paginado."""
        return self.list(request)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        """Confirma una solicitud pendiente asignándole veterinario y consultorio (FR_32, FR_36)."""
        appointment = self.get_object()
        data = ConfirmAppointmentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            appointment = services.confirm_appointment(
                appointment_id=appointment.pk, **data.validated_data
            )
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc
        return Response(AppointmentSerializer(appointment).data)

    @action(detail=True, methods=["post"])
    def reschedule(self, request, pk=None):
        """Reprograma una cita a una nueva franja y, opcionalmente, le cambia veterinario y/o
        consultorio en la misma operación (FR_33, FR_36)."""
        appointment = self.get_object()
        if self._as_owner():
            data = OwnerRescheduleSerializer(data=request.data)
            data.is_valid(raise_exception=True)
            try:
                appointment = services.owner_reschedule_appointment(
                    owner_user=request.user,
                    appointment_id=appointment.pk,
                    **data.validated_data,
                )
            except BusinessRuleError as exc:
                raise _business_error(exc) from exc
            return Response(AppointmentSerializer(appointment).data)
        data = RescheduleAppointmentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            appointment = services.reschedule_appointment(
                appointment_id=appointment.pk, **data.validated_data
            )
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc
        return Response(AppointmentSerializer(appointment).data)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        """Asigna o reasigna veterinario y/o consultorio sin cambiar la franja (FR_36)."""
        appointment = self.get_object()
        data = AssignAppointmentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            appointment = services.assign_appointment(
                appointment_id=appointment.pk, **data.validated_data
            )
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc
        return Response(AppointmentSerializer(appointment).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancela una cita pendiente o confirmada (FR_34); la franja se libera (BR_20)."""
        appointment = self.get_object()
        try:
            if self._as_owner():
                appointment = services.owner_cancel_appointment(
                    owner_user=request.user, appointment_id=appointment.pk
                )
            else:
                appointment = services.cancel_appointment(appointment_id=appointment.pk)
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc
        return Response(AppointmentSerializer(appointment).data)

    @action(detail=False, methods=["get"])
    def agenda(self, request):
        query = AppointmentListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        day = query.validated_data.get("date") or timezone.localdate()
        appointments = services.vet_agenda(request.user, day)
        return Response(AppointmentSerializer(appointments, many=True).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        appointment = self.get_object()
        try:
            appointment = services.complete_appointment(appointment_id=appointment.pk)
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc
        return Response(AppointmentSerializer(appointment).data)

    @action(detail=True, methods=["post"], url_path="no-show")
    def no_show(self, request, pk=None):
        appointment = self.get_object()
        try:
            appointment = services.mark_no_show(appointment_id=appointment.pk)
        except BusinessRuleError as exc:
            raise _business_error(exc) from exc
        return Response(AppointmentSerializer(appointment).data)
