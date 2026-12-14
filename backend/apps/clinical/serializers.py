"""Serializers (DTO de entrada y salida) del módulo Historia clínica."""

from decimal import Decimal

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.clients.models import Pet
from apps.inventory.models import InventoryBatch, InventoryItem, InventoryItemType, Vaccine

from . import services, species_fields
from .models import ConsultationRecord, Prescription, Vaccination

# --- Entrada ---------------------------------------------------------------------------


class PrescriptionWriteSerializer(serializers.Serializer):
    """Un medicamento de la receta: qué se entrega y cómo se administra (FR_28)."""

    item = serializers.PrimaryKeyRelatedField(
        queryset=InventoryItem.objects.filter(
            item_type=InventoryItemType.MEDICINE, is_active=True
        ),
        error_messages={"does_not_exist": "El medicamento no existe o no está activo."},
    )
    quantity = serializers.IntegerField(min_value=1, max_value=10_000)
    dose = serializers.CharField(max_length=100)
    frequency = serializers.CharField(max_length=100)
    duration = serializers.CharField(max_length=100)
    instructions = serializers.CharField(required=False, allow_blank=True, default="")


class ConsultationWriteSerializer(serializers.Serializer):
    """Entrada para abrir una consulta (FR_19, FR_20), con su receta (FR_28)."""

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
    prescriptions = PrescriptionWriteSerializer(
        many=True,
        required=False,
        help_text="Medicamentos recetados. Cada uno descuenta del inventario lo que se entrega.",
    )

    def validate_prescriptions(self, value):
        items = [entry["item"].pk for entry in value]
        if len(items) != len(set(items)):
            raise serializers.ValidationError(
                "Un medicamento aparece dos veces: deja una sola línea con la cantidad total."
            )
        return value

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
        # La receta ya se entregó: una corrección no la cambia (BR_15).
        del self.fields["prescriptions"]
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


class PrescriptionSerializer(serializers.ModelSerializer):
    """Salida: un medicamento de la receta (FR_28)."""

    medicine = serializers.CharField(source="item.name")

    class Meta:
        model = Prescription
        fields = [
            "id",
            "item",
            "medicine",
            "quantity",
            "dose",
            "frequency",
            "duration",
            "instructions",
        ]
        read_only_fields = fields


class ConsultationSerializer(serializers.ModelSerializer):
    """Salida: una versión de la consulta con todos sus datos (FR_21) y su receta."""

    pet = PetSummarySerializer(read_only=True)
    veterinarian = VeterinarianSerializer(read_only=True)
    is_latest = serializers.SerializerMethodField()
    out_of_range = serializers.SerializerMethodField()
    prescriptions = serializers.SerializerMethodField()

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
            "prescriptions",
        ]
        read_only_fields = fields

    @extend_schema_field(PrescriptionSerializer(many=True))
    def get_prescriptions(self, record: ConsultationRecord) -> list:
        return PrescriptionSerializer(services.prescriptions_of(record), many=True).data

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


# --- Vacunas --------------------------------------------------------------------------


class VaccineBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryBatch
        fields = ["id", "lot_number", "expiration_date", "quantity_remaining"]
        read_only_fields = fields


class AvailableVaccineSerializer(serializers.ModelSerializer):
    """Salida: vacuna con los lotes que se pueden aplicar hoy (con dosis y sin vencer)."""

    id = serializers.UUIDField(source="item_id")
    name = serializers.CharField(source="item.name")
    batches = VaccineBatchSerializer(source="item.usable_batches", many=True)

    class Meta:
        model = Vaccine
        fields = ["id", "name", "target_disease", "revaccination_interval_days", "batches"]
        read_only_fields = fields


class VaccinationWriteSerializer(serializers.Serializer):
    """Entrada para registrar una vacuna aplicada: el lote dice qué vacuna fue (FR_26)."""

    batch = serializers.PrimaryKeyRelatedField(
        queryset=InventoryBatch.objects.select_related("item"),
        error_messages={"does_not_exist": "El lote no existe."},
    )
    administered_date = serializers.DateField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate_administered_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("La fecha de aplicación no puede ser futura.")
        return value


class VaccinationSerializer(serializers.ModelSerializer):
    """Salida: vacuna aplicada con su lote y la próxima dosis (FR_27)."""

    vaccine = serializers.CharField(source="vaccine.item.name")
    target_disease = serializers.CharField(source="vaccine.target_disease")
    lot_number = serializers.CharField(source="batch.lot_number")
    administered_by = VeterinarianSerializer(read_only=True)

    class Meta:
        model = Vaccination
        fields = [
            "id",
            "vaccine",
            "target_disease",
            "lot_number",
            "administered_by",
            "administered_date",
            "next_due_date",
            "notes",
        ]
        read_only_fields = fields


class PatientHistorySerializer(serializers.Serializer):
    """Datos del paciente, alergias, consultas anteriores y vacunas (FR_24)."""

    patient = PatientSerializer()
    consultations = ConsultationSerializer(many=True)
    vaccinations = VaccinationSerializer(many=True)


# --- Resumen médico del portal del propietario (US_OWNER_02) ----------------------------


class OwnerConsultationSerializer(serializers.ModelSerializer):
    """Lo que el propietario ve de una consulta: motivo, diagnóstico y tratamiento. Los signos
    vitales y las notas internas quedan para el personal clínico."""

    veterinarian = serializers.CharField(source="veterinarian.get_full_name")
    prescriptions = serializers.SerializerMethodField()

    class Meta:
        model = ConsultationRecord
        fields = [
            "id",
            "consultation_date",
            "veterinarian",
            "reason_for_visit",
            "weight",
            "diagnosis",
            "treatment",
            "prescriptions",
        ]
        read_only_fields = fields

    @extend_schema_field(PrescriptionSerializer(many=True))
    def get_prescriptions(self, record: ConsultationRecord) -> list:
        return PrescriptionSerializer(services.prescriptions_of(record), many=True).data


class OwnerVaccinationSerializer(serializers.ModelSerializer):
    vaccine = serializers.CharField(source="vaccine.item.name")
    target_disease = serializers.CharField(source="vaccine.target_disease")

    class Meta:
        model = Vaccination
        fields = ["id", "vaccine", "target_disease", "administered_date", "next_due_date"]
        read_only_fields = fields


class OwnerHospitalizationSerializer(serializers.Serializer):
    admission_date = serializers.DateTimeField()
    admission_reason = serializers.CharField()
    current_status = serializers.CharField()
    current_status_label = serializers.CharField(source="get_current_status_display")


class OwnerPetSummarySerializer(serializers.Serializer):
    """Resumen médico de una mascota para su propietario (US_OWNER_02)."""

    patient = PatientSerializer()
    consultations = OwnerConsultationSerializer(many=True)
    vaccinations = OwnerVaccinationSerializer(many=True)
    hospitalization = OwnerHospitalizationSerializer(allow_null=True)
