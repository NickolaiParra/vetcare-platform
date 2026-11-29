"""Especies, propietarios y mascotas (modelo relacional del Workshop 2).

Cada mascota pertenece a un propietario, y un propietario puede tener varias (BR_08).
"""

import uuid

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models import Func
from django.utils import timezone


def search_index(field: str, name: str) -> GinIndex:
    """Índice de trigramas para buscar texto contenido sin tildes ni mayúsculas (NFR_08).

    Indexa ``unaccent_upper(campo)``, la expresión que usa la búsqueda ``campo__search``
    (ver ``lookups.py``).
    """
    expression = Func(field, function="unaccent_upper")
    return GinIndex(OpClass(expression, name="gin_trgm_ops"), name=name)


class SpeciesGroup(models.TextChoices):
    """Grupo de consulta: define qué campos clínicos usa la ficha (BR_10)."""

    DOG = "DOG", "Perro"
    CAT = "CAT", "Gato"
    EXOTIC = "EXOTIC", "Exótico"


class ContactChannel(models.TextChoices):
    """Canal por el que se envían los mensajes automáticos al propietario (BR_09)."""

    EMAIL = "EMAIL", "Correo electrónico"
    SMS = "SMS", "SMS"
    WHATSAPP = "WHATSAPP", "WhatsApp"


class PetStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Activa"
    INACTIVE = "INACTIVE", "Inactiva"
    DECEASED = "DECEASED", "Fallecida"


class Species(models.Model):
    id = models.AutoField(primary_key=True, db_column="species_id")
    species_name = models.CharField(max_length=50, unique=True)
    consultation_group = models.CharField(max_length=10, choices=SpeciesGroup.choices)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "species"
        ordering = ["species_name"]
        verbose_name = "especie"
        verbose_name_plural = "especies"

    def __str__(self) -> str:
        return self.species_name


class Owner(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="owner_id"
    )
    # Cuenta del portal. Es opcional: la recepción registra al propietario antes de que la active.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owner_profile",
        db_column="user_id",
    )
    national_id = models.CharField(max_length=20, unique=True)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    email = models.EmailField(max_length=255, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=255, blank=True)
    preferred_contact_channel = models.CharField(
        max_length=10, choices=ContactChannel.choices, default=ContactChannel.EMAIL
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "owner"
        ordering = ["last_name", "first_name"]
        verbose_name = "propietario"
        verbose_name_plural = "propietarios"
        indexes = [
            search_index("first_name", "owner_first_name_search"),
            search_index("last_name", "owner_last_name_search"),
            search_index("national_id", "owner_national_id_search"),
        ]

    def __str__(self) -> str:
        return f"{self.get_full_name()} ({self.national_id})"

    def get_full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()


class Pet(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, db_column="pet_id")
    owner = models.ForeignKey(
        Owner, on_delete=models.PROTECT, related_name="pets", db_column="owner_id"
    )
    species = models.ForeignKey(
        Species, on_delete=models.PROTECT, related_name="pets", db_column="species_id"
    )
    name = models.CharField(max_length=50)
    breed = models.CharField(max_length=50, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, blank=True)
    current_weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    photo_url = models.CharField(max_length=255, blank=True)
    allergies = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=PetStatus.choices, default=PetStatus.ACTIVE)

    class Meta:
        db_table = "pet"
        ordering = ["name"]
        verbose_name = "mascota"
        verbose_name_plural = "mascotas"
        indexes = [search_index("name", "pet_name_search")]

    def __str__(self) -> str:
        return f"{self.name} ({self.species})"
