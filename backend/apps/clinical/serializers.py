"""Serializers (DTO de entrada y salida) del módulo Historia clínica."""

from decimal import Decimal

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.clients.models import Pet

from . import services, species_fields
from .models import ConsultationRecord

# --- Entrada ---------------------------------------------------------------------------


class ConsultationWriteSerializer(serializers.Serializer):
    """Entrada para abrir una consulta (FR_19, FR_20)."""

    pet = serializers.PrimaryKeyRelatedField(
        queryset=Pet.objects.select_related("species"),
        error_messages={"does_not_exist": "La mascota no existe."},
    )
    consultation_date = serializers.DateTimeField(required=False)
    reason_for_visit = serializers.CharField()
    weight = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True, min_value=Decimal("0.01")
    )
    temperature = serializers.DecimalField(
        max_digits=4, decimal_places=2, required=False, allow_null=True
    )
    heart_rate = serializers.IntegerField(required=False, allow_null=True)
    respiratory_rate = serializers.IntegerField(required=False, allow_null=True)
    diagnosis = serializers.CharField(required=False, allow_blank=True)
    treatment = serializers.CharField(required=False, allow_blank=True)
    evolution_notes = serializers.CharField(required=False, allow_blank=True)
    surgical_history = serializers.CharField(required=False, allow_blank=True)
    species_details = serializers.JSONField(
        required=False, help_text="Campos de la especie: ver GET /api/clinical/consultation-form/."
    )

    def validate_consultation_date(self, value):
        if value > timezone.now():
            raise serializers.ValidationError("La fecha de la consulta no puede ser futura.")
        return value

    def _species(self, attrs):
        return attrs["pet"].species

    def validate(self, attrs):
        errors = {}
        for key, (low, high) in species_fields.VITAL_LIMITS.items():
            value = attrs.get(key)
            if value is not None and not low <= value <= high:
                unit = species_fields.VITAL_UNITS[key]
                errors[key] = f"Revisa el valor: debe estar entre {low} y {high} {unit}."
        if "species_details" in attrs:
            try:
                attrs["species_details"] = species_fields.clean_species_details(
                    self._species(attrs), attrs["species_details"]
                )
            except ValueError as exc:
                errors["species_details"] = exc.args[0]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class CorrectionSerializer(ConsultationWriteSerializer):
    """Entrada para corregir una consulta: solo los campos que cambian (BR_11)."""

    def __init__(self, *args, record: ConsultationRecord | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.record = record
        del self.fields["pet"]
        for field in self.fields.values():
            field.required = False

    def _species(self, attrs):
        return self.record.pet.species

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Envía al menos un campo para corregir.")
        return super().validate(attrs)


# --- Salida ----------------------------------------------------------------------------


class PetSummarySerializer(serializers.ModelSerializer):
    species = serializers.CharField(source="species.species_name")
    consultation_group = serializers.CharField(source="species.consultation_group")
    owner = serializers.CharField(source="owner.get_full_name")

    class Meta:
        model = Pet
        fields = ["id", "name", "species", "consultation_group", "owner"]
        read_only_fields = fields


class VeterinarianSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "first_name", "last_name"]
        read_only_fields = fields


class ConsultationSerializer(serializers.ModelSerializer):
    """Salida: una versión de la consulta con todos sus datos (FR_21)."""

    pet = PetSummarySerializer(read_only=True)
    veterinarian = VeterinarianSerializer(read_only=True)
    is_latest = serializers.SerializerMethodField()
    out_of_range = serializers.SerializerMethodField()

    class Meta:
        model = ConsultationRecord
        fields = [
            "id",
            "pet",
            "veterinarian",
            "version",
            "previous_version",
            "is_latest",
            "consultation_date",
            "reason_for_visit",
            "weight",
            "temperature",
            "heart_rate",
            "respiratory_rate",
            "out_of_range",
            "diagnosis",
            "treatment",
            "evolution_notes",
            "surgical_history",
            "species_details",
        ]
        read_only_fields = fields

    def get_is_latest(self, record: ConsultationRecord) -> bool:
        return services.is_latest(record)

    @extend_schema_field(
        serializers.DictField(
            child=serializers.ChoiceField(choices=["LOW", "HIGH"]),
            help_text='Signos vitales fuera del rango normal, p. ej. {"temperature": "HIGH"}.',
        )
    )
    def get_out_of_range(self, record: ConsultationRecord) -> dict:
        values = {key: getattr(record, key) for key in species_fields.VITALS}
        return species_fields.out_of_range(record.pet.species, values)


class VersionSerializer(serializers.ModelSerializer):
    veterinarian = VeterinarianSerializer(read_only=True)

    class Meta:
        model = ConsultationRecord
        fields = ["id", "version", "veterinarian"]
        read_only_fields = fields


class ConsultationDetailSerializer(ConsultationSerializer):
    """Salida: la consulta con la lista de todas sus versiones."""

    versions = serializers.SerializerMethodField()

    class Meta(ConsultationSerializer.Meta):
        fields = [*ConsultationSerializer.Meta.fields, "versions"]
        read_only_fields = fields

    @extend_schema_field(VersionSerializer(many=True))
    def get_versions(self, record: ConsultationRecord) -> list:
        return VersionSerializer(services.versions_of(record), many=True).data


# --- Formulario por especie ------------------------------------------------------------


class ChoiceSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class SpeciesFieldSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    kind = serializers.ChoiceField(choices=["integer", "decimal", "choice", "text"])
    choices = ChoiceSerializer(many=True)
    min = serializers.DecimalField(max_digits=6, decimal_places=2, allow_null=True)
    max = serializers.DecimalField(max_digits=6, decimal_places=2, allow_null=True)
    unit = serializers.CharField(allow_blank=True)


class VitalSignSerializer(serializers.Serializer):
    key = serializers.CharField()
    unit = serializers.CharField()
    normal_min = serializers.DecimalField(max_digits=6, decimal_places=2, allow_null=True)
    normal_max = serializers.DecimalField(max_digits=6, decimal_places=2, allow_null=True)


class ConsultationFormSerializer(serializers.Serializer):
    """Qué mostrar en el formulario de la consulta para una mascota (FR_19, BR_10)."""

    pet = PetSummarySerializer()
    species = serializers.CharField()
    consultation_group = serializers.CharField()
    species_fields = SpeciesFieldSerializer(many=True)
    vital_signs = VitalSignSerializer(many=True)


# --- Historial del paciente ------------------------------------------------------------


class OwnerContactSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    phone = serializers.CharField()


class PatientSerializer(serializers.ModelSerializer):
    species = serializers.CharField(source="species.species_name")
    consultation_group = serializers.CharField(source="species.consultation_group")
    owner = OwnerContactSerializer()

    class Meta:
        model = Pet
        fields = [
            "id",
            "name",
            "species",
            "consultation_group",
            "breed",
            "date_of_birth",
            "gender",
            "current_weight",
            "allergies",
            "status",
            "owner",
        ]
        read_only_fields = fields


class PatientHistorySerializer(serializers.Serializer):
    """Datos del paciente, alergias y consultas anteriores (FR_24)."""

    patient = PatientSerializer()
    consultations = ConsultationSerializer(many=True)
