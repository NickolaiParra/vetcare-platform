"""Serializers (DTO de entrada y salida) del módulo Hospitalización."""

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.clients.models import Pet

from .models import Cage, HealthStatus, Hospitalization

# --- Entrada ---------------------------------------------------------------------------


def _not_future(value):
    if value > timezone.now():
        raise serializers.ValidationError("La fecha no puede ser futura.")
    return value


class AdmissionSerializer(serializers.Serializer):
    """Entrada para internar un paciente (FR_44, FR_45)."""

    pet = serializers.PrimaryKeyRelatedField(
        queryset=Pet.objects.all(),
        error_messages={"does_not_exist": "La mascota no existe."},
    )
    cage = serializers.PrimaryKeyRelatedField(
        queryset=Cage.objects.all(),
        error_messages={"does_not_exist": "La jaula no existe."},
    )
    initial_status = serializers.ChoiceField(choices=HealthStatus.choices)
    admission_reason = serializers.CharField(max_length=2000)
    admission_date = serializers.DateTimeField(required=False, validators=[_not_future])


class DischargeSerializer(serializers.Serializer):
    """Entrada para dar de alta (FR_46, FR_47)."""

    discharge_summary = serializers.CharField(max_length=5000)
    discharge_date = serializers.DateTimeField(required=False, validators=[_not_future])


# --- Salida ----------------------------------------------------------------------------


class HospitalizedPetSerializer(serializers.ModelSerializer):
    species = serializers.CharField(source="species.species_name")
    owner = serializers.CharField(source="owner.get_full_name")
    owner_phone = serializers.CharField(source="owner.phone")

    class Meta:
        model = Pet
        fields = ["id", "name", "species", "breed", "allergies", "owner", "owner_phone"]
        read_only_fields = fields


class AdmittingVeterinarianSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "first_name", "last_name"]
        read_only_fields = fields


class HospitalizationSerializer(serializers.ModelSerializer):
    pet = HospitalizedPetSerializer(read_only=True)
    cage = serializers.CharField(source="cage.cage_code")
    cage_id = serializers.IntegerField(source="cage.id")
    admitted_by = AdmittingVeterinarianSerializer(read_only=True)
    is_active = serializers.BooleanField()

    class Meta:
        model = Hospitalization
        fields = [
            "id",
            "pet",
            "cage",
            "cage_id",
            "admitted_by",
            "admission_date",
            "admission_reason",
            "current_status",
            "discharge_date",
            "discharge_summary",
            "is_active",
        ]
        read_only_fields = fields


class CageMapSerializer(serializers.ModelSerializer):
    """Una jaula del mapa con su paciente internado, o ``null`` si no tiene (FR_42, FR_43)."""

    hospitalization = serializers.SerializerMethodField()

    class Meta:
        model = Cage
        fields = ["id", "cage_code", "ward_location", "occupancy_status", "hospitalization"]
        read_only_fields = fields

    @extend_schema_field(HospitalizationSerializer(allow_null=True))
    def get_hospitalization(self, cage: Cage):
        active = getattr(cage, "active_hospitalizations", None)
        if active is None:
            active = list(cage.hospitalizations.filter(discharge_date__isnull=True))
        return HospitalizationSerializer(active[0]).data if active else None


class RoundSerializer(serializers.Serializer):
    """Entrada: observación de una ronda (FR_45)."""

    notes = serializers.CharField(max_length=5000)


class StatusChangeInputSerializer(serializers.Serializer):
    """Entrada: nuevo estado del paciente (FR_46, BR_24)."""

    new_status = serializers.ChoiceField(choices=HealthStatus.choices)


class TimelineEventSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["ROUND", "STATUS"])
    at = serializers.DateTimeField()
    by = serializers.CharField(source="by.get_full_name")
    notes = serializers.CharField(allow_blank=True)
    previous_status = serializers.ChoiceField(choices=HealthStatus.choices, allow_null=True)
    new_status = serializers.ChoiceField(choices=HealthStatus.choices, allow_null=True)
