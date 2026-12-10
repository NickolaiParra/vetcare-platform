"""Lógica de negocio del módulo Agenda y citas. Las vistas llaman a estas funciones."""

from collections import defaultdict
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
    ServiceType,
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

# Duración de la cita según el tipo de servicio (FR_30). La define la clínica, no el cliente:
# el propietario elige el tipo de servicio y el servidor deriva la duración de la franja.
SERVICE_TYPE_DURATIONS = {
    ServiceType.GENERAL_CONSULTATION: 30,
    ServiceType.VACCINATION: 15,
    ServiceType.FOLLOW_UP: 15,
}


def slot_duration_for(service_type: str | None) -> timedelta:
    """Duración de la franja para un tipo de servicio (FR_30); sin tipo, la duración estándar."""
    if service_type is None:
        return DEFAULT_SLOT_DURATION
    return timedelta(minutes=SERVICE_TYPE_DURATIONS[service_type])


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


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    """Inicio y fin (exclusivo) del día en la zona horaria local."""
    start = timezone.make_aware(datetime.combine(day, time.min))
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))
    return start, end


def _schedule_blocks(day, schedules):
    """Bloques de horario del día como intervalos [inicio, fin), unidos."""
    return _merge_intervals(
        [
            (
                timezone.make_aware(datetime.combine(day, block.start_time)),
                timezone.make_aware(datetime.combine(day, block.end_time)),
            )
            for block in schedules
        ]
    )


def _free_intervals_from(day, schedules, time_off, appointments):
    """Intervalos libres a partir de filas ya cargadas: bloques de horario del día, ausencias y
    citas (sin las canceladas) que tocan el día."""
    busy = [(period.start_at, period.end_at) for period in time_off]
    busy += [
        (appointment.scheduled_start, appointment.scheduled_end) for appointment in appointments
    ]
    return _subtract_intervals(_schedule_blocks(day, schedules), _merge_intervals(busy))


def _covers(intervals, start: datetime, end: datetime) -> bool:
    """True si algún intervalo de ``intervals`` contiene por completo [start, end)."""
    return any(free_start <= start and end <= free_end for free_start, free_end in intervals)


def _overlaps(intervals, start: datetime, end: datetime) -> bool:
    """True si algún intervalo de ``intervals`` se solapa con [start, end)."""
    return any(busy_start < end and busy_end > start for busy_start, busy_end in intervals)


def free_intervals(vet: User, day: date) -> list[tuple[datetime, datetime]]:
    """Intervalos libres del veterinario en el día (BR_18): dentro de su horario semanal, fuera
    de sus ausencias y sin citas superpuestas (salvo canceladas). Solo consulta las ausencias y
    citas que tocan el día."""
    day_start, day_end = _day_bounds(day)
    schedules = VeterinarianSchedule.objects.filter(veterinarian=vet, day_of_week=day.weekday())
    time_off = VeterinarianTimeOff.objects.filter(
        veterinarian=vet, start_at__lt=day_end, end_at__gt=day_start
    )
    appointments = Appointment.objects.filter(
        veterinarian=vet, scheduled_start__lt=day_end, scheduled_end__gt=day_start
    ).exclude(status=AppointmentStatus.CANCELLED)
    return _free_intervals_from(day, schedules, time_off, appointments)


def free_rooms(start: datetime, end: datetime) -> list[Room]:
    """Consultorios que se pueden asignar en [inicio, fin): los que no están en mantenimiento y
    sin citas (salvo canceladas) en la franja. El estado OCCUPIED solo dice que el consultorio
    está en uso ahora; no lo saca de las franjas futuras."""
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
        for room in Room.objects.exclude(status=RoomStatus.MAINTENANCE)
        if room.pk not in busy_room_ids
    ]


def is_slot_available(vet: User, start: datetime, end: datetime) -> bool:
    """True si [start, end) es una franja ofrecida al veterinario (BR_18, BR_19): ``start`` es un
    inicio válido de la rejilla fija (inicio de un bloque de horario más múltiplos de la duración
    de la franja) y toda la franja está libre: dentro del horario, fuera de ausencias y sin citas
    superpuestas (salvo canceladas). ``start`` y ``end`` deben ser datetimes con zona horaria.
    Las tareas de reserva, confirmación y reprogramación (FR_30, FR_32, FR_36, FR_40) deben usar
    esta función y ``free_rooms`` en lugar de reimplementar la regla."""
    if end <= start:
        return False
    duration = end - start
    day = timezone.localtime(start).date()
    blocks = _schedule_blocks(
        day, VeterinarianSchedule.objects.filter(veterinarian=vet, day_of_week=day.weekday())
    )
    grid_start = any(
        block_start <= start
        and end <= block_end
        and (start - block_start) % duration == timedelta(0)
        for block_start, block_end in blocks
    )
    if not grid_start:
        return False
    return _covers(free_intervals(vet, day), start, end)


def available_slots(
    *,
    day: date,
    veterinarian: User | None = None,
    slot_duration: timedelta = DEFAULT_SLOT_DURATION,
) -> list[AvailableSlot]:
    """Franjas libres ofrecidas para citas en un día (FR_38, BR_18).

    Una franja se ofrece solo si cae dentro de un bloque de horario semanal del veterinario,
    fuera de sus ausencias, sin citas superpuestas (salvo canceladas) de ese veterinario y con
    al menos un consultorio disponible durante toda la franja (BR_17). Los inicios son fijos:
    inicio de cada bloque de horario más múltiplos de la duración de la franja, y las ocupadas
    se descartan. No se ofrecen franjas pasadas ni que no quepan completas en el bloque.

    Las solicitudes pendientes sin asignar (sin veterinario o sin consultorio, FR_30) también
    reservan capacidad: la franja solo se ofrece si hay más veterinarios libres y más
    consultorios libres que solicitudes de esas que se solapan con ella.

    Carga veterinarios, horarios del día, ausencias del día, citas del día y consultorios en 5
    consultas fijas y calcula el resto en memoria (NFR_10), sobre los mismos helpers que
    ``free_intervals`` y ``free_rooms``.
    """
    now = timezone.now()
    day_start, day_end = _day_bounds(day)

    # 5 consultas fijas, sin importar cuántos veterinarios, citas o franjas haya.
    vets = list(veterinarian_queryset())
    schedules_by_vet: defaultdict[int, list] = defaultdict(list)
    for block in VeterinarianSchedule.objects.filter(
        veterinarian__in=vets, day_of_week=day.weekday()
    ):
        schedules_by_vet[block.veterinarian_id].append(block)
    time_off_by_vet: defaultdict[int, list] = defaultdict(list)
    for period in VeterinarianTimeOff.objects.filter(
        veterinarian__in=vets, start_at__lt=day_end, end_at__gt=day_start
    ):
        time_off_by_vet[period.veterinarian_id].append(period)
    appointments_by_vet: defaultdict[int, list] = defaultdict(list)
    room_busy: defaultdict[int, list] = defaultdict(list)
    unassigned: list[tuple[datetime, datetime]] = []
    for appointment in Appointment.objects.filter(
        scheduled_start__lt=day_end, scheduled_end__gt=day_start
    ).exclude(status=AppointmentStatus.CANCELLED):
        if appointment.veterinarian_id is not None:
            appointments_by_vet[appointment.veterinarian_id].append(appointment)
        if appointment.room_id is not None:
            room_busy[appointment.room_id].append(
                (appointment.scheduled_start, appointment.scheduled_end)
            )
        # Solicitud pendiente sin asignar (FR_30): reserva una unidad de cada capacidad.
        if appointment.veterinarian_id is None or appointment.room_id is None:
            unassigned.append((appointment.scheduled_start, appointment.scheduled_end))
    available_rooms = list(Room.objects.exclude(status=RoomStatus.MAINTENANCE))
    room_busy = {room_id: _merge_intervals(pairs) for room_id, pairs in room_busy.items()}

    blocks_by_vet = {
        vet: _schedule_blocks(day, schedules_by_vet[vet.pk]) for vet in vets
    }
    free_by_vet = {
        vet: _free_intervals_from(
            day,
            schedules_by_vet[vet.pk],
            time_off_by_vet[vet.pk],
            appointments_by_vet[vet.pk],
        )
        for vet in vets
    }

    def rooms_free_at(start: datetime, end: datetime) -> list[Room]:
        return [
            room
            for room in available_rooms
            if not _overlaps(room_busy.get(room.pk, []), start, end)
        ]

    def unassigned_count(start: datetime, end: datetime) -> int:
        return sum(1 for u_start, u_end in unassigned if u_start < end and u_end > start)

    def free_vets_count(start: datetime, end: datetime) -> int:
        return sum(
            1 for intervals in free_by_vet.values() if _covers(intervals, start, end)
        )

    target_vets = [vet for vet in vets if veterinarian is None or vet.pk == veterinarian.pk]
    slots: list[AvailableSlot] = []
    for vet in target_vets:
        free = free_by_vet[vet]
        # Inicios fijos de la rejilla: inicio del bloque + múltiplos de la duración. Una cita o
        # ausencia de duración rara no desplaza las demás franjas del día; solo descarta las
        # que quedan ocupadas.
        for block_start, block_end in blocks_by_vet[vet]:
            cursor = block_start
            while cursor + slot_duration <= block_end:
                slot_start, slot_end = cursor, cursor + slot_duration
                if slot_start >= now and _covers(free, slot_start, slot_end):
                    unassigned_n = unassigned_count(slot_start, slot_end)
                    free_vets = free_vets_count(slot_start, slot_end)
                    rooms = rooms_free_at(slot_start, slot_end)
                    # Sobran un veterinario y un consultorio para la cita nueva solo si
                    # alcanzan después de reservar uno por cada solicitud pendiente sin asignar.
                    if free_vets > unassigned_n and len(rooms) > unassigned_n:
                        slots.append(AvailableSlot(vet, slot_start, slot_end, tuple(rooms)))
                cursor += slot_duration
    slots.sort(
        key=lambda slot: (slot.start, slot.veterinarian.last_name, slot.veterinarian.first_name)
    )
    return slots
