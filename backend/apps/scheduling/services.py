"""Lógica de negocio del módulo Agenda y citas. Las vistas llaman a estas funciones."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.db.models import Q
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
    citas, con capacidad libre para las solicitudes pendientes sin asignar y con al menos un
    consultorio disponible durante toda la franja (FR_30, BR_17, BR_18)."""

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


def _free_intervals(vet: User, day: date) -> list[tuple[datetime, datetime]]:
    """Intervalos del día en que el veterinario está dentro de su horario, fuera de sus
    ausencias y sin citas superpuestas (salvo canceladas)."""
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
    return _subtract_intervals(_merge_intervals(blocks), _merge_intervals(busy))


def _unassigned_requests(start: datetime, end: datetime) -> int:
    """Solicitudes de cita aún sin asignar (sin veterinario o sin consultorio, FR_30) que se
    solapan con [inicio, fin). Cada una reserva una unidad de capacidad de veterinario y una
    de consultorio, porque la recepción todavía puede asignarle cualquiera (BR_16)."""
    return (
        Appointment.objects.filter(
            Q(scheduled_start__lt=end),
            Q(scheduled_end__gt=start),
            Q(veterinarian__isnull=True) | Q(room__isnull=True),
        )
        .exclude(status=AppointmentStatus.CANCELLED)
        .count()
    )


def _count_free_vets(
    free_by_vet: dict[User, list[tuple[datetime, datetime]]], start: datetime, end: datetime
) -> int:
    """Veterinarios libres durante toda la franja [inicio, fin)."""
    return sum(
        1
        for intervals in free_by_vet.values()
        if any(free_start <= start and end <= free_end for free_start, free_end in intervals)
    )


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

    Las solicitudes pendientes sin asignar (sin veterinario o sin consultorio, FR_30) también
    reservan capacidad: la franja solo se ofrece si hay más veterinarios libres y más
    consultorios libres que solicitudes de esas que se solapan con ella.
    """
    now = timezone.now()
    free_by_vet = {vet: _free_intervals(vet, day) for vet in veterinarian_queryset()}
    target_vets = [
        vet for vet in free_by_vet if veterinarian is None or vet.pk == veterinarian.pk
    ]
    slots: list[AvailableSlot] = []
    for vet in target_vets:
        for free_start, free_end in free_by_vet[vet]:
            cursor = free_start
            while cursor + slot_duration <= free_end:
                slot_start, slot_end = cursor, cursor + slot_duration
                if slot_start >= now:
                    unassigned = _unassigned_requests(slot_start, slot_end)
                    free_vets = _count_free_vets(free_by_vet, slot_start, slot_end)
                    rooms = _rooms_free_at(slot_start, slot_end)
                    # Sobran un veterinario y un consultorio para la cita nueva solo si
                    # alcanzan después de reservar uno por cada solicitud pendiente sin asignar.
                    if free_vets > unassigned and len(rooms) > unassigned:
                        slots.append(AvailableSlot(vet, slot_start, slot_end, tuple(rooms)))
                cursor += slot_duration
    slots.sort(
        key=lambda slot: (slot.start, slot.veterinarian.last_name, slot.veterinarian.first_name)
    )
    return slots
