"""Lógica de negocio del módulo Agenda y citas. Las vistas llaman a estas funciones."""

from datetime import datetime, time

from django.db import transaction

from apps.accounts.models import RoleName, User
from apps.accounts.services import BusinessRuleError

from .models import VeterinarianSchedule, VeterinarianTimeOff


def veterinarian_queryset():
    """Veterinarios activos de la clínica, para escoger a quién definirle el horario (FR_37)."""
    return (
        User.objects.filter(roles__role_name=RoleName.VETERINARIAN, is_active=True)
        .distinct()
        .order_by("last_name", "first_name")
    )


def schedule_queryset():
    return VeterinarianSchedule.objects.select_related("veterinarian")


def time_off_queryset():
    return VeterinarianTimeOff.objects.select_related("veterinarian")


def _check_veterinarian(user: User) -> None:
    """El horario semanal y las ausencias son de un veterinario (FR_37)."""
    if not user.roles.filter(role_name=RoleName.VETERINARIAN).exists():
        raise BusinessRuleError(
            "El horario solo se puede definir para una cuenta con rol de veterinario."
        )


# --- Horario semanal (FR_37) --------------------------------------------------------------


@transaction.atomic
def create_schedule(
    *, veterinarian: User, day_of_week: int, start_time: time, end_time: time
) -> VeterinarianSchedule:
    _check_veterinarian(veterinarian)
    return VeterinarianSchedule.objects.create(
        veterinarian=veterinarian,
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
    )


@transaction.atomic
def update_schedule(schedule: VeterinarianSchedule, **data) -> VeterinarianSchedule:
    if "veterinarian" in data:
        _check_veterinarian(data["veterinarian"])
    for field, value in data.items():
        setattr(schedule, field, value)
    if data:
        schedule.save(update_fields=list(data))
    return schedule


@transaction.atomic
def delete_schedule(schedule: VeterinarianSchedule) -> None:
    schedule.delete()


# --- Ausencias (FR_37, BR_18) -------------------------------------------------------------


@transaction.atomic
def create_time_off(
    *, veterinarian: User, start_at: datetime, end_at: datetime, reason: str = ""
) -> VeterinarianTimeOff:
    _check_veterinarian(veterinarian)
    return VeterinarianTimeOff.objects.create(
        veterinarian=veterinarian, start_at=start_at, end_at=end_at, reason=reason.strip()
    )


@transaction.atomic
def update_time_off(time_off: VeterinarianTimeOff, **data) -> VeterinarianTimeOff:
    if "veterinarian" in data:
        _check_veterinarian(data["veterinarian"])
    if "reason" in data and data["reason"] is not None:
        data["reason"] = data["reason"].strip()
    for field, value in data.items():
        setattr(time_off, field, value)
    if data:
        time_off.save(update_fields=list(data))
    return time_off


@transaction.atomic
def delete_time_off(time_off: VeterinarianTimeOff) -> None:
    time_off.delete()
