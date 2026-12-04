"""Consultorios, horarios y ausencias de veterinarios, y citas (modelo relacional del Workshop 2).

Una cita solicitada en línea por el propietario queda pendiente hasta que la recepción la
confirma (BR_16). Consultorio y veterinario no se pueden doble-reservar en la misma franja:
la base de datos lo impide con restricciones de exclusión (BR_17). Las franjas ofrecidas están
dentro del horario del veterinario y fuera de sus ausencias (BR_18).
"""

import uuid

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField
from django.db import models
from django.db.models import F, Func, Q
from django.utils import timezone

from apps.clients.models import Owner, Pet


class RoomStatus(models.TextChoices):
    AVAILABLE = "AVAILABLE", "Disponible"
    OCCUPIED = "OCCUPIED", "Ocupado"
    MAINTENANCE = "MAINTENANCE", "En mantenimiento"


class ServiceType(models.TextChoices):
    """Tipo de servicio que se presta en la cita (FR_30)."""

    GENERAL_CONSULTATION = "GENERAL_CONSULTATION", "Consulta general"
    VACCINATION = "VACCINATION", "Vacunación"
    FOLLOW_UP = "FOLLOW_UP", "Control de seguimiento"


class AppointmentStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    CONFIRMED = "CONFIRMED", "Confirmada"
    CANCELLED = "CANCELLED", "Cancelada"
    COMPLETED = "COMPLETED", "Completada"
    NO_SHOW = "NO_SHOW", "No asistió"


class Room(models.Model):
    id = models.AutoField(primary_key=True, db_column="room_id")
    room_number_name = models.CharField(max_length=50)
    location = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=15, choices=RoomStatus.choices, default=RoomStatus.AVAILABLE
    )

    class Meta:
        db_table = "room"
        ordering = ["location", "room_number_name"]
        verbose_name = "consultorio"
        verbose_name_plural = "consultorios"

    def __str__(self) -> str:
        return self.room_number_name


class VeterinarianSchedule(models.Model):
    """Bloque de horario semanal de un veterinario (FR_37). Un veterinario puede tener varios
    bloques por día."""

    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="schedule_id"
    )
    veterinarian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="schedules",
        db_column="veterinarian_id",
    )
    # Día de la semana: 0 = lunes ... 6 = domingo (date.weekday()).
    day_of_week = models.SmallIntegerField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        db_table = "veterinarian_schedule"
        ordering = ["veterinarian", "day_of_week", "start_time"]
        verbose_name = "horario de veterinario"
        verbose_name_plural = "horarios de veterinarios"
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="schedule_end_after_start",
            ),
            # 0 = lunes ... 6 = domingo.
            models.CheckConstraint(
                condition=Q(day_of_week__gte=0) & Q(day_of_week__lte=6),
                name="schedule_day_of_week_in_range",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.veterinarian.get_full_name()} · día {self.day_of_week} · "
            f"{self.start_time:%H:%M}–{self.end_time:%H:%M}"
        )


class VeterinarianTimeOff(models.Model):
    """Ausencia de un veterinario (FR_37). Fuera de ella no se ofrecen franjas (BR_18)."""

    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="time_off_id"
    )
    veterinarian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="time_off_periods",
        db_column="veterinarian_id",
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "veterinarian_time_off"
        ordering = ["-start_at"]
        verbose_name = "ausencia de veterinario"
        verbose_name_plural = "ausencias de veterinarios"
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gt=F("start_at")),
                name="time_off_end_after_start",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.veterinarian.get_full_name()} · "
            f"{self.start_at:%Y-%m-%d %H:%M} → {self.end_at:%Y-%m-%d %H:%M}"
        )


class TsTzRange(Func):
    """``tstzrange(inicio, fin)`` de PostgreSQL: intervalo ``[inicio, fin)``."""

    function = "tstzrange"
    output_field = DateTimeRangeField()


class Appointment(models.Model):
    id = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False, db_column="appointment_id"
    )
    pet = models.ForeignKey(
        Pet, on_delete=models.PROTECT, related_name="appointments", db_column="pet_id"
    )
    owner = models.ForeignKey(
        Owner, on_delete=models.PROTECT, related_name="appointments", db_column="owner_id"
    )
    # La recepción los asigna al confirmar (FR_32, FR_36): una cita pendiente puede no
    # tenerlos todavía.
    veterinarian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="appointments",
        db_column="veterinarian_id",
        null=True,
        blank=True,
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="appointments",
        db_column="room_id",
        null=True,
        blank=True,
    )
    service_type = models.CharField(max_length=20, choices=ServiceType.choices)
    scheduled_start = models.DateTimeField()
    scheduled_end = models.DateTimeField()
    status = models.CharField(
        max_length=10, choices=AppointmentStatus.choices, default=AppointmentStatus.PENDING
    )
    initial_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "appointment"
        ordering = ["scheduled_start"]
        verbose_name = "cita"
        verbose_name_plural = "citas"
        constraints = [
            models.CheckConstraint(
                condition=Q(scheduled_end__gt=F("scheduled_start")),
                name="appointment_end_after_start",
            ),
            # BR_17: un veterinario y un consultorio no pueden tener dos citas superpuestas.
            # La cita cancelada libera la franja y los campos nulos no chocan (en una
            # restricción de exclusión de PostgreSQL, NULL nunca es igual a otro valor).
            ExclusionConstraint(
                name="no_overlapping_appointments_per_veterinarian",
                expressions=[
                    (F("veterinarian_id"), "="),
                    (TsTzRange(F("scheduled_start"), F("scheduled_end")), "&&"),
                ],
                condition=~Q(status=AppointmentStatus.CANCELLED),
            ),
            ExclusionConstraint(
                name="no_overlapping_appointments_per_room",
                expressions=[
                    (F("room_id"), "="),
                    (TsTzRange(F("scheduled_start"), F("scheduled_end")), "&&"),
                ],
                condition=~Q(status=AppointmentStatus.CANCELLED),
            ),
        ]

    def __str__(self) -> str:
        return (
            f"{self.pet.name} · {self.scheduled_start:%Y-%m-%d %H:%M} · "
            f"{self.get_status_display()}"
        )
