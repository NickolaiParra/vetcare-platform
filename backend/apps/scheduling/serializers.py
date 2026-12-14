"""Serializers (DTO de entrada y salida) del módulo Agenda y citas."""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import RoleName, User
from apps.clients.models import Pet

from .models import (
    Appointment,
    AppointmentStatus,
    Room,
    ServiceType,
    VeterinarianSchedule,
    VeterinarianTimeOff,
)

APPOINTMENT_ERROR = {"does_not_exist": "No hay ninguna cita con ese id."}
PET_ERROR = {"does_not_exist": "No hay ninguna mascota con ese id."}
ROOM_ERROR = {"does_not_exist": "No hay ningún consultorio con ese id."}


def veterinarian_queryset():
    """Usuarios con rol de veterinario: el horario se define por veterinario (FR_37)."""
    return User.objects.filter(roles__role_name=RoleName.VETERINARIAN).distinct()


VETERINARIAN_ERROR = {"does_not_exist": "No hay ningún veterinario con ese id."}


class VeterinarianScheduleSerializer(serializers.ModelSerializer):
    """Bloque de horario semanal de un veterinario (FR_37)."""

    veterinarian = serializers.PrimaryKeyRelatedField(
        queryset=veterinarian_queryset(), error_messages=VETERINARIAN_ERROR
    )
    veterinarian_name = serializers.CharField(source="veterinarian.get_full_name", read_only=True)
    # 0 = lunes ... 6 = domingo (igual que en el modelo).
    day_of_week = serializers.IntegerField(min_value=0, max_value=6)

    class Meta:
        model = VeterinarianSchedule
        fields = [
            "id",
            "veterinarian",
            "veterinarian_name",
            "day_of_week",
            "start_time",
            "end_time",
        ]
        read_only_fields = ["id"]

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start is not None and end is not None and end <= start:
            raise serializers.ValidationError(
                {"end_time": "La hora de fin debe ser posterior a la de inicio."}
            )
        return attrs


class VeterinarianTimeOffSerializer(serializers.ModelSerializer):
    """Ausencia de un veterinario (FR_37). Fuera de ella no se ofrecen franjas (BR_18)."""

    veterinarian = serializers.PrimaryKeyRelatedField(
        queryset=veterinarian_queryset(), error_messages=VETERINARIAN_ERROR
    )
    veterinarian_name = serializers.CharField(source="veterinarian.get_full_name", read_only=True)

    class Meta:
        model = VeterinarianTimeOff
        fields = ["id", "veterinarian", "veterinarian_name", "start_at", "end_at", "reason"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        start = attrs.get("start_at", getattr(self.instance, "start_at", None))
        end = attrs.get("end_at", getattr(self.instance, "end_at", None))
        if start is not None and end is not None and end <= start:
            raise serializers.ValidationError(
                {"end_at": "El fin de la ausencia debe ser posterior al inicio."}
            )
        return attrs


class AvailableSlotsQuerySerializer(serializers.Serializer):
    """Parámetros de consulta de las franjas disponibles (FR_38)."""

    date = serializers.DateField()
    veterinarian = serializers.PrimaryKeyRelatedField(
        # Solo veterinarios activos: un inactivo no puede tener franjas que ofrecer.
        queryset=veterinarian_queryset().filter(is_active=True),
        required=False,
        error_messages=VETERINARIAN_ERROR,
    )
    # Tipo de servicio de la cita (FR_30), obligatorio: los inicios de la rejilla dependen de
    # la duración, que el servidor deriva del tipo de servicio. El cliente no inventa duraciones.
    service_type = serializers.ChoiceField(choices=ServiceType.choices)
    # Cita que se aparta del cálculo (p. ej. la que la recepción confirma o reprograma, FR_32,
    # FR_36, FR_40). Solo la recepción puede usarlo: la vista lo verifica por rol.
    exclude_appointment = serializers.PrimaryKeyRelatedField(
        queryset=Appointment.objects.all(),
        required=False,
        error_messages=APPOINTMENT_ERROR,
    )


class SlotRoomSerializer(serializers.Serializer):
    """Consultorio disponible durante toda la franja. Solo lo ve la recepción (FR_36)."""

    id = serializers.IntegerField()
    room_number_name = serializers.CharField()


class AvailableSlotSerializer(serializers.Serializer):
    """Franja libre ofrecida para una cita (FR_38, BR_18)."""

    veterinarian = serializers.UUIDField(source="veterinarian.pk")
    veterinarian_name = serializers.CharField(source="veterinarian.get_full_name")
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    rooms = SlotRoomSerializer(many=True, required=False)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # El propietario solo ve que la franja está disponible; los consultorios los asigna la
        # recepción (FR_36), así que solo la recepción recibe la lista.
        if not self.context.get("show_rooms", False):
            data.pop("rooms", None)
        return data


class AvailableSlotsSerializer(serializers.Serializer):
    """Respuesta de franjas disponibles de un día."""

    date = serializers.DateField()
    service_type = serializers.ChoiceField(choices=ServiceType.choices)
    slot_duration_minutes = serializers.IntegerField()
    slots = AvailableSlotSerializer(many=True)


class AppointmentRequestSerializer(serializers.Serializer):
    """Solicitud de cita en línea del propietario (FR_30, US_OWNER_01): mascota, tipo de
    servicio y franja de las ofrecidas, más el motivo. FR_30 no pide veterinario: la recepción
    asigna veterinario y consultorio al confirmar (FR_32, FR_36). El tipo de servicio define la
    duración de la franja."""

    pet = serializers.PrimaryKeyRelatedField(queryset=Pet.objects.all(), error_messages=PET_ERROR)
    service_type = serializers.ChoiceField(choices=ServiceType.choices)
    scheduled_start = serializers.DateTimeField()
    initial_reason = serializers.CharField(required=False, allow_blank=True, default="")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Las opciones de mascota son solo las del propietario de la cuenta: un id ajeno o
        # inexistente da el mismo error de validación y no revela qué mascotas existen.
        request = self.context.get("request")
        owner = getattr(request.user, "owner_profile", None) if request is not None else None
        if owner is not None:
            self.fields["pet"].queryset = Pet.objects.filter(owner=owner)


class AppointmentSerializer(serializers.ModelSerializer):
    """Cita: una solicitud pendiente (BR_16) o una cita confirmada por la recepción."""

    pet_name = serializers.CharField(source="pet.name", read_only=True)
    owner_name = serializers.CharField(source="owner.get_full_name", read_only=True)
    # Puede ser None: la solicitud pendiente todavía no tiene veterinario (FR_32).
    veterinarian_name = serializers.SerializerMethodField()
    # Puede ser None: la solicitud pendiente todavía no tiene consultorio (FR_36).
    room_name = serializers.SerializerMethodField()

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_veterinarian_name(self, obj):
        return obj.veterinarian.get_full_name() if obj.veterinarian else None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_room_name(self, obj):
        return obj.room.room_number_name if obj.room else None

    class Meta:
        model = Appointment
        fields = [
            "id",
            "pet",
            "pet_name",
            "owner",
            "owner_name",
            "veterinarian",
            "veterinarian_name",
            "room",
            "room_name",
            "service_type",
            "scheduled_start",
            "scheduled_end",
            "status",
            "initial_reason",
            "created_at",
        ]
        read_only_fields = fields


def assignable_veterinarian_field(**kwargs):
    """Veterinario que la recepción asigna a una cita (FR_32, FR_36): solo activos, porque un
    inactivo no puede atenderla."""
    return serializers.PrimaryKeyRelatedField(
        queryset=veterinarian_queryset().filter(is_active=True),
        error_messages=VETERINARIAN_ERROR,
        **kwargs,
    )


def room_field(**kwargs):
    """Consultorio que la recepción asigna a una cita (FR_36)."""
    return serializers.PrimaryKeyRelatedField(
        queryset=Room.objects.all(), error_messages=ROOM_ERROR, **kwargs
    )


class AppointmentListQuerySerializer(serializers.Serializer):
    """Filtros de los listados de citas (recepción y Mis citas). Un estado o una fecha que no
    existen son un 400, no un listado vacío que parezca «no hay citas»."""

    status = serializers.ChoiceField(choices=AppointmentStatus.choices, required=False)
    # Día de inicio en hora local de la clínica: la agenda diaria de la recepción (T27).
    date = serializers.DateField(required=False)


class ConfirmAppointmentSerializer(serializers.Serializer):
    """Confirmación de una solicitud pendiente (FR_32, FR_36, US_RECEPTIONIST_02): el
    veterinario y el consultorio que la recepción le asigna a la cita."""

    veterinarian = assignable_veterinarian_field()
    room = room_field()


class RescheduleAppointmentSerializer(serializers.Serializer):
    """Reprogramación (FR_33): la nueva franja de inicio, obligatoria, y opcionalmente un nuevo
    veterinario y/o consultorio para la nueva franja (FR_36), validados juntos en la misma
    operación. La duración sale del tipo de servicio de la cita, que no cambia; lo que no se
    envía se conserva. Para reasignar sin cambiar la franja está ``assign``."""

    scheduled_start = serializers.DateTimeField()
    veterinarian = assignable_veterinarian_field(required=False)
    room = room_field(required=False)


class AssignAppointmentSerializer(serializers.Serializer):
    """Asignación de veterinario y/o consultorio sin cambiar la franja (FR_36): al menos uno
    de los dos es obligatorio. El estado de la cita no cambia."""

    veterinarian = assignable_veterinarian_field(required=False)
    room = room_field(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Indica el veterinario o el consultorio a asignar.")
        return attrs


class OwnerRescheduleSerializer(serializers.Serializer):
    """Reprogramación por el propietario (FR_40): solo la nueva franja de inicio. Veterinario y
    consultorio los vuelve a asignar la recepción al confirmar."""

    scheduled_start = serializers.DateTimeField()
