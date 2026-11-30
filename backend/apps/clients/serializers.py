"""Serializers (DTO de entrada y salida) del módulo Clientes y pacientes."""

from django.utils import timezone
from rest_framework import serializers

from .models import ContactChannel, Owner, Pet, Species


class SpeciesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Species
        fields = ["id", "species_name", "consultation_group"]
        read_only_fields = fields


# --- Mascotas ----------------------------------------------------------------------------


class PetSerializer(serializers.ModelSerializer):
    """Salida: mascota con el nombre de su especie."""

    species = SpeciesSerializer(read_only=True)

    class Meta:
        model = Pet
        fields = [
            "id",
            "name",
            "species",
            "breed",
            "date_of_birth",
            "gender",
            "current_weight",
            "allergies",
            "status",
        ]
        read_only_fields = fields


class PetWriteSerializer(serializers.Serializer):
    """Entrada para registrar una mascota. ``species`` es el id de la especie."""

    species = serializers.PrimaryKeyRelatedField(
        queryset=Species.objects.all(),
        error_messages={"does_not_exist": "La especie no existe."},
    )
    name = serializers.CharField(max_length=50)
    breed = serializers.CharField(max_length=50, required=False, allow_blank=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    gender = serializers.CharField(max_length=10, required=False, allow_blank=True)
    current_weight = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True
    )
    allergies = serializers.CharField(required=False, allow_blank=True)

    def validate_date_of_birth(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError("La fecha de nacimiento no puede ser futura.")
        return value

    def validate_current_weight(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("El peso debe ser mayor que cero.")
        return value


# --- Propietarios ------------------------------------------------------------------------


class OwnerSerializer(serializers.ModelSerializer):
    """Salida: propietario con sus mascotas."""

    pets = PetSerializer(many=True, read_only=True)
    has_portal_account = serializers.SerializerMethodField()
    portal_account_active = serializers.SerializerMethodField()

    class Meta:
        model = Owner
        fields = [
            "id",
            "national_id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "address",
            "preferred_contact_channel",
            "has_portal_account",
            "portal_account_active",
            "created_at",
            "pets",
        ]
        read_only_fields = fields

    def get_has_portal_account(self, owner: Owner) -> bool:
        return owner.user_id is not None

    def get_portal_account_active(self, owner: Owner) -> bool | None:
        """Si la cuenta del portal está activa; ``None`` si aún no tiene cuenta."""
        return owner.user.is_active if owner.user_id else None


class OwnerWriteSerializer(serializers.Serializer):
    """Entrada para registrar un propietario y, si se quiere, sus mascotas de una vez."""

    national_id = serializers.CharField(max_length=20)
    first_name = serializers.CharField(max_length=50)
    last_name = serializers.CharField(max_length=50)
    email = serializers.EmailField(max_length=255, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    preferred_contact_channel = serializers.ChoiceField(
        choices=ContactChannel.choices, default=ContactChannel.EMAIL
    )
    pets = PetWriteSerializer(many=True, required=False)
