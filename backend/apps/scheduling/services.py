"""Lógica de negocio del módulo Agenda y citas. Las vistas llaman a estas funciones."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import RoleName, User
from apps.accounts.services import BusinessRuleError

from .models import (
    Appointment,
    AppointmentStatus,
    Room,
    RoomStatus,
    VeterinarianSchedule,
    VeterinarianTimeOff,
)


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


# --- Franjas disponibles (T24, FR_38, BR_18) ----------------------------------------------

# Duración por defecto de una franja ofrecida para una cita.
DEFAULT_SLOT_DURATION = timedelta(minutes=30)


@dataclass(frozen=True)
class AvailableSlot:
    """Franja libre de un veterinario: dentro de su horario, fuera de sus ausencias y de sus
    citas, y con al menos un consultorio disponible durante toda la franja (BR_17, BR_18)."""

    veterinarian: User
    start: datetime
    end: datetime
    rooms: tuple[Room, ...]


def _merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """Une intervalos [inicio, fin) ordenados y solapados (o adyacentes) en una lista ordenada."""
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _subtract_intervals(
    base: list[tuple[datetime, datetime]], busy: list[tuple[datetime, datetime]]
) -> list[tuple[datetime, datetime]]:
    """Quita de ``base`` (unidos) los intervalos de ``busy`` (unidos). Devuelve los libres."""
    free: list[tuple[datetime, datetime]] = []
    for base_start, base_end in base:
        cursor = base_start
        for busy_start, busy_end in busy:
            if busy_end <= cursor or busy_start >= base_end:
                continue
            if busy_start > cursor:
                free.append((cursor, busy_start))
            cursor = max(cursor, busy_end)
            if cursor >= base_end:
                break
        if cursor < base_end:
            free.append((cursor, base_end))
    return free


def _rooms_free_at(start: datetime, end: datetime) -> list[Room]:
    """Consultorios disponibles (no en mantenimiento ni ocupados) sin citas en [inicio, fin)."""
    busy_room_ids = set(
        Appointment.objects.filter(
            room__isnull=False,
            scheduled_start__lt=end,
            scheduled_end__gt=start,
        )
        .exclude(status=AppointmentStatus.CANCELLED)
        .values_list("room_id", flat=True)
    )
    return [
        room
        for room in Room.objects.filter(status=RoomStatus.AVAILABLE)
        if room.pk not in busy_room_ids
    ]


def available_slots(
    *,
    day: date,
    veterinarian: User | None = None,
    slot_duration: timedelta = DEFAULT_SLOT_DURATION,
) -> list[AvailableSlot]:
    """Franjas libres ofrecidas para citas en un día (FR_38, BR_18).

    Una franja se ofrece solo si cae dentro de un bloque de horario semanal del veterinario,
    fuera de sus ausencias, sin citas superpuestas (salvo canceladas) de ese veterinario y con
    al menos un consultorio disponible durante toda la franja (BR_17). No se ofrecen franjas
    pasadas ni que no quepan completas en el intervalo libre.
    """
    now = timezone.now()
    slots: list[AvailableSlot] = []
    vets = veterinarian_queryset()
    if veterinarian is not None:
        vets = vets.filter(pk=veterinarian.pk)
    for vet in vets:
        blocks = [
            (
                timezone.make_aware(datetime.combine(day, block.start_time)),
                timezone.make_aware(datetime.combine(day, block.end_time)),
            )
            for block in VeterinarianSchedule.objects.filter(
                veterinarian=vet, day_of_week=day.weekday()
            )
        ]
        busy = [
            (time_off.start_at, time_off.end_at)
            for time_off in VeterinarianTimeOff.objects.filter(veterinarian=vet)
        ]
        busy += [
            (appointment.scheduled_start, appointment.scheduled_end)
            for appointment in Appointment.objects.filter(veterinarian=vet).exclude(
                status=AppointmentStatus.CANCELLED
            )
        ]
        free_intervals = _subtract_intervals(_merge_intervals(blocks), _merge_intervals(busy))
        for free_start, free_end in free_intervals:
            cursor = free_start
            while cursor + slot_duration <= free_end:
                slot_start, slot_end = cursor, cursor + slot_duration
                if slot_start >= now:
                    rooms = _rooms_free_at(slot_start, slot_end)
                    if rooms:
                        slots.append(AvailableSlot(vet, slot_start, slot_end, tuple(rooms)))
                cursor += slot_duration
    slots.sort(
        key=lambda slot: (slot.start, slot.veterinarian.last_name, slot.veterinarian.first_name)
    )
    return slots
