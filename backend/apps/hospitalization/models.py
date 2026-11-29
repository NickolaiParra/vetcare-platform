"""Jaulas, hospitalizaciones, rondas y cambios de estado (modelo relacional del Workshop 2).

Un paciente solo ingresa a una jaula libre y la ocupa hasta el alta (BR_23). Tiene un único
estado a la vez, fijado al ingreso (BR_24). Cada ronda y cada cambio de estado guarda su
autor y su hora (BR_25). El alta registra fecha y resumen, y libera la jaula (BR_26).
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.clients.models import Pet


class CageStatus(models.TextChoices):
    FREE = "FREE", "Libre"
    OCCUPIED = "OCCUPIED", "Ocupada"
    OUT_OF_SERVICE = "OUT_OF_SERVICE", "Fuera de servicio"


class HealthStatus(models.TextChoices):
    """Estado del paciente hospitalizado; define el color en el mapa de ocupación (FR_43)."""

    CRITICAL = "CRITICAL", "Crítico"
    STABLE = "STABLE", "Estable"
    UNDER_OBSERVATION = "UNDER_OBSERVATION", "En observación"


class Cage(models.Model):
    id = models.AutoField(primary_key=True, db_column="cage_id")
    cage_code = models.CharField(max_length=20, unique=True)
    ward_location = models.CharField(max_length=100, blank=True)
    occupancy_status = models.CharField(
        max_length=15, choices=CageStatus.choices, default=CageStatus.FREE
    )

    class Meta:
        db_table = "cage"
        ordering = ["ward_location", "cage_code"]
        verbose_name = "jaula"
        verbose_name_plural = "jaulas"

    def __str__(self) -> str:
        return self.cage_code


class Hospitalization(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="hospitalization_id"
    )
    pet = models.ForeignKey(
        Pet, on_delete=models.PROTECT, related_name="hospitalizations", db_column="pet_id"
    )
    cage = models.ForeignKey(
        Cage, on_delete=models.PROTECT, related_name="hospitalizations", db_column="cage_id"
    )
    admitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="admitted_hospitalizations",
        db_column="admitted_by_user_id",
    )
    admission_date = models.DateTimeField(default=timezone.now)
    admission_reason = models.TextField(blank=True)
    current_status = models.CharField(max_length=20, choices=HealthStatus.choices)
    discharge_date = models.DateTimeField(null=True, blank=True)
    discharge_summary = models.TextField(blank=True)

    class Meta:
        db_table = "hospitalization"
        ordering = ["-admission_date"]
        verbose_name = "hospitalización"
        verbose_name_plural = "hospitalizaciones"
        constraints = [
            # Una jaula tiene como máximo un paciente internado a la vez (BR_23).
            models.UniqueConstraint(
                fields=["cage"],
                condition=Q(discharge_date__isnull=True),
                name="one_active_hospitalization_per_cage",
            ),
            # Un paciente no puede estar internado dos veces al mismo tiempo.
            models.UniqueConstraint(
                fields=["pet"],
                condition=Q(discharge_date__isnull=True),
                name="one_active_hospitalization_per_pet",
            ),
            models.CheckConstraint(
                condition=Q(discharge_date__isnull=True)
                | Q(discharge_date__gte=F("admission_date")),
                name="discharge_after_admission",
            ),
            # El alta exige un resumen (BR_26).
            models.CheckConstraint(
                condition=Q(discharge_date__isnull=True) | ~Q(discharge_summary=""),
                name="discharge_requires_summary",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pet.name} · {self.cage} · {self.admission_date:%Y-%m-%d}"

    @property
    def is_active(self) -> bool:
        return self.discharge_date is None


class RoundObservation(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="observation_id"
    )
    hospitalization = models.ForeignKey(
        Hospitalization,
        on_delete=models.PROTECT,
        related_name="round_observations",
        db_column="hospitalization_id",
    )
    staff_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="round_observations",
        db_column="staff_user_id",
    )
    observed_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField()

    class Meta:
        db_table = "round_observation"
        ordering = ["-observed_at"]
        verbose_name = "observación de ronda"
        verbose_name_plural = "observaciones de ronda"
        constraints = [
            models.CheckConstraint(condition=~Q(notes=""), name="round_observation_has_notes"),
        ]

    def __str__(self) -> str:
        return f"{self.hospitalization.pet.name} · {self.observed_at:%Y-%m-%d %H:%M}"


class StatusChange(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="status_change_id"
    )
    hospitalization = models.ForeignKey(
        Hospitalization,
        on_delete=models.PROTECT,
        related_name="status_changes",
        db_column="hospitalization_id",
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="status_changes",
        db_column="changed_by_user_id",
    )
    # Vacío en el registro del estado inicial, al ingresar (BR_24).
    previous_status = models.CharField(max_length=20, choices=HealthStatus.choices, blank=True)
    new_status = models.CharField(max_length=20, choices=HealthStatus.choices)
    changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "status_change"
        ordering = ["-changed_at"]
        verbose_name = "cambio de estado"
        verbose_name_plural = "cambios de estado"
        constraints = [
            models.CheckConstraint(
                condition=~Q(previous_status=F("new_status")),
                name="status_change_changes_status",
            ),
        ]

    def __str__(self) -> str:
        before = self.get_previous_status_display() or "Ingreso"
        return f"{self.hospitalization.pet.name} · {before} → {self.get_new_status_display()}"
