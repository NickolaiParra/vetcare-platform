"""Historia clínica y bitácora de auditoría (modelo relacional del Workshop 2).

Las entradas clínicas no se borran. Una corrección se guarda como una versión nueva que
apunta a la anterior (BR_11, NFR_21, NFR_22). Cada consulta o cambio de una historia queda
en la bitácora con el usuario, la acción y la fecha (BR_12, NFR_20). Las vacunas aplicadas
guardan su lote y la fecha de la próxima dosis (BR_14). Los medicamentos recetados en una
consulta descuentan del inventario lo que se entrega (FR_28, FR_29, BR_15).
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.clients.models import Pet
from apps.inventory.models import InventoryBatch, InventoryItem, Vaccine


class ConsultationRecord(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="consultation_record_id"
    )
    pet = models.ForeignKey(
        Pet, on_delete=models.PROTECT, related_name="consultation_records", db_column="pet_id"
    )
    veterinarian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="consultation_records",
        db_column="veterinarian_id",
    )
    version = models.PositiveIntegerField(default=1)
    # Versión que esta fila corrige. Una versión solo puede corregirse una vez, así el
    # historial de una consulta es una cadena: v1 → v2 → v3.
    previous_version = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="next_version",
        db_column="previous_version_id",
    )
    consultation_date = models.DateTimeField(default=timezone.now)
    reason_for_visit = models.TextField()
    weight = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    temperature = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    heart_rate = models.PositiveIntegerField(null=True, blank=True)
    respiratory_rate = models.PositiveIntegerField(null=True, blank=True)
    diagnosis = models.TextField(blank=True)
    treatment = models.TextField(blank=True)
    # Notas internas: el propietario no las ve en el portal (BR_13).
    evolution_notes = models.TextField(blank=True)
    surgical_history = models.TextField(blank=True)
    # Campos propios de la especie del paciente (BR_10), por ejemplo el plumaje de un ave.
    species_details = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "consultation_record"
        ordering = ["-consultation_date", "-version"]
        verbose_name = "historia clínica"
        verbose_name_plural = "historias clínicas"
        constraints = [
            models.CheckConstraint(
                condition=Q(version=1, previous_version__isnull=True)
                | Q(version__gt=1, previous_version__isnull=False),
                name="consultation_version_matches_previous",
            ),
            models.CheckConstraint(
                condition=~Q(previous_version=F("id")),
                name="consultation_not_own_previous_version",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pet.name} · {self.consultation_date:%Y-%m-%d} · v{self.version}"


class AuditAction(models.TextChoices):
    VIEW = "VIEW", "Consulta"
    CREATE = "CREATE", "Creación"
    CORRECT = "CORRECT", "Corrección"


class AuditLog(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="audit_log_id"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="audit_logs",
        db_column="user_id",
    )
    consultation_record = models.ForeignKey(
        ConsultationRecord,
        on_delete=models.PROTECT,
        related_name="audit_logs",
        db_column="consultation_record_id",
    )
    action = models.CharField(max_length=10, choices=AuditAction.choices)
    performed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "audit_log"
        ordering = ["-performed_at"]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "bitácora de auditoría"

    def __str__(self) -> str:
        return f"{self.user} · {self.get_action_display()} · {self.performed_at:%Y-%m-%d %H:%M}"


class Vaccination(models.Model):
    """Vacuna aplicada a una mascota con su lote y su fecha (FR_26, BR_14).

    La próxima dosis se calcula al registrarla con el intervalo de la vacuna (FR_27).
    """

    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="vaccination_id"
    )
    pet = models.ForeignKey(
        Pet, on_delete=models.PROTECT, related_name="vaccinations", db_column="pet_id"
    )
    vaccine = models.ForeignKey(
        Vaccine, on_delete=models.PROTECT, related_name="vaccinations", db_column="vaccine_id"
    )
    batch = models.ForeignKey(
        InventoryBatch, on_delete=models.PROTECT, related_name="vaccinations", db_column="batch_id"
    )
    administered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="vaccinations",
        db_column="administered_by_user_id",
    )
    administered_date = models.DateField()
    next_due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "vaccination"
        ordering = ["-administered_date"]
        verbose_name = "vacunación"
        verbose_name_plural = "vacunaciones"
        constraints = [
            models.CheckConstraint(
                condition=Q(next_due_date__isnull=True)
                | Q(next_due_date__gt=F("administered_date")),
                name="vaccination_next_due_after_application",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pet.name} · {self.vaccine} · {self.administered_date:%Y-%m-%d}"


class Prescription(models.Model):
    """Medicamento recetado en una consulta, con lo que se entrega del inventario (FR_28).

    Se registra al abrir la consulta (versión 1) y no se edita ni se borra: lo entregado ya
    salió del stock (FR_29, BR_15). Las versiones que corrigen la consulta la heredan.
    """

    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="prescription_id"
    )
    consultation = models.ForeignKey(
        ConsultationRecord,
        on_delete=models.PROTECT,
        related_name="prescriptions",
        db_column="consultation_record_id",
    )
    item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name="prescriptions",
        db_column="inventory_item_id",
    )
    # Orden en la receta, para mostrarla como se escribió.
    line = models.PositiveSmallIntegerField()
    quantity = models.PositiveIntegerField(help_text="Unidades que se entregan del inventario.")
    dose = models.CharField(max_length=100)
    frequency = models.CharField(max_length=100)
    duration = models.CharField(max_length=100)
    instructions = models.TextField(blank=True)

    class Meta:
        db_table = "prescription"
        ordering = ["consultation", "line"]
        verbose_name = "prescripción"
        verbose_name_plural = "prescripciones"
        constraints = [
            models.UniqueConstraint(
                fields=["consultation", "line"], name="unique_prescription_line"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="prescription_quantity_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item.name} × {self.quantity}"
