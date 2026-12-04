"""Serializers (DTO de entrada y salida) del módulo Agenda y citas."""

from rest_framework import serializers

from apps.accounts.models import RoleName, User

from .models import VeterinarianSchedule, VeterinarianTimeOff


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
