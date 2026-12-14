"""Lógica de negocio del módulo Agenda y citas. Las vistas llaman a estas funciones."""

import hashlib
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import IntegrityError, connection, transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import RoleName, User
from apps.accounts.services import BusinessRuleError
from apps.clients.models import Owner, Pet, PetStatus

from .models import (
    Appointment,
    AppointmentStatus,
    Room,
    RoomStatus,
    ServiceType,
    VeterinarianSchedule,
    VeterinarianTimeOff,
)

logger = logging.getLogger(__name__)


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


def _check_schedule_overlap(
    *, veterinarian: User, day_of_week: int, start_time: time, end_time: time, exclude_id=None
) -> None:
    """Un veterinario no puede tener dos bloques que se solapen el mismo día."""
    clash = VeterinarianSchedule.objects.filter(
        veterinarian=veterinarian,
        day_of_week=day_of_week,
        start_time__lt=end_time,
        end_time__gt=start_time,
    )
    if exclude_id is not None:
        clash = clash.exclude(pk=exclude_id)
    if clash.exists():
        raise BusinessRuleError(
            "El bloque se solapa con otro horario del mismo veterinario ese día."
        )


@transaction.atomic
def create_schedule(
    *, veterinarian: User, day_of_week: int, start_time: time, end_time: time
) -> VeterinarianSchedule:
    _check_veterinarian(veterinarian)
    _check_schedule_overlap(
        veterinarian=veterinarian,
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
    )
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
    _check_schedule_overlap(
        veterinarian=data.get("veterinarian", schedule.veterinarian),
        day_of_week=data.get("day_of_week", schedule.day_of_week),
        start_time=data.get("start_time", schedule.start_time),
        end_time=data.get("end_time", schedule.end_time),
        exclude_id=schedule.pk,
    )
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


def _peak_overlap(intervals, start: datetime, end: datetime) -> int:
    """Máximo número de intervalos de ``intervals`` que coinciden a la vez dentro de
    [start, end) (barrido de eventos, intervalos semiabiertos [inicio, fin))."""
    events: list[tuple[datetime, int]] = []
    for interval_start, interval_end in intervals:
        clipped_start, clipped_end = max(interval_start, start), min(interval_end, end)
        if clipped_start < clipped_end:
            events.append((clipped_start, 1))
            events.append((clipped_end, -1))
    events.sort(key=lambda event: (event[0], event[1]))  # a la misma hora, primero el -1
    peak = current = 0
    for _, delta in events:
        current += delta
        peak = max(peak, current)
    return peak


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


def _rooms_free_from(available_rooms, room_busy, start: datetime, end: datetime) -> list[Room]:
    """De ``available_rooms`` (ya sin los de mantenimiento), los consultorios sin citas en
    [start, end). ``room_busy`` es ``{room_id: intervalos ocupados unidos}``. Es la única regla
    de consultorios libres: la usa ``free_rooms`` y el listado ``available_slots``."""
    return [
        room
        for room in available_rooms
        if not _overlaps(room_busy.get(room.pk, []), start, end)
    ]


def free_rooms(
    start: datetime, end: datetime, *, exclude_appointment: Appointment | None = None
) -> list[Room]:
    """Consultorios que se pueden asignar en [inicio, fin): los que no están en mantenimiento y
    sin citas (salvo canceladas) en la franja. El estado OCCUPIED solo dice que el consultorio
    está en uso ahora; no lo saca de las franjas futuras. ``exclude_appointment`` aparta una
    cita del cálculo (p. ej. la que se confirma, reasigna o reprograma) para que su propio
    consultorio no la bloquee."""
    busy: defaultdict[int, list] = defaultdict(list)
    appointments = Appointment.objects.filter(
        room__isnull=False,
        scheduled_start__lt=end,
        scheduled_end__gt=start,
    ).exclude(status=AppointmentStatus.CANCELLED)
    if exclude_appointment is not None:
        appointments = appointments.exclude(pk=exclude_appointment.pk)
    for appointment in appointments:
        busy[appointment.room_id].append((appointment.scheduled_start, appointment.scheduled_end))
    room_busy = {room_id: _merge_intervals(pairs) for room_id, pairs in busy.items()}
    available_rooms = list(Room.objects.exclude(status=RoomStatus.MAINTENANCE))
    return _rooms_free_from(available_rooms, room_busy, start, end)


def is_slot_available(
    vet: User,
    start: datetime,
    end: datetime,
    *,
    exclude_appointment: Appointment | None = None,
    now: datetime | None = None,
) -> bool:
    """True si [start, end) es una franja que el listado ofrecería para ese veterinario
    (BR_18, BR_19): misma comprobación que ``available_slots``, así que no pueden discrepar.
    Cubre rejilla fija, horario, ausencias, citas, capacidad de solicitudes pendientes,
    consultorio libre, veterinario activo y que la franja no haya pasado. ``start`` y ``end``
    deben ser datetimes con zona horaria. ``exclude_appointment`` aparta la cita que se está
    confirmando o reprogramando (FR_32, FR_36, FR_40) para que no se bloquee a sí misma.
    Las tareas de reserva, confirmación y reprogramación (FR_30, FR_32, FR_36, FR_40) deben usar
    esta función en lugar de reimplementar la regla."""
    if end <= start:
        return False
    day = timezone.localtime(start).date()
    slots = available_slots(
        day=day,
        veterinarian=vet,
        slot_duration=end - start,
        exclude_appointment=exclude_appointment,
        now=now,
    )
    return any(slot.start == start for slot in slots)


def available_slots(
    *,
    day: date,
    veterinarian: User | None = None,
    slot_duration: timedelta = DEFAULT_SLOT_DURATION,
    exclude_appointment: Appointment | None = None,
    now: datetime | None = None,
) -> list[AvailableSlot]:
    """Franjas libres ofrecidas para citas en un día (FR_38, BR_18).

    Una franja se ofrece solo si cae dentro de un bloque de horario semanal del veterinario,
    fuera de sus ausencias, sin citas superpuestas (salvo canceladas) de ese veterinario y con
    al menos un consultorio disponible durante toda la franja (BR_17). Los inicios son fijos:
    inicio de cada bloque de horario más múltiplos de la duración de la franja, y las ocupadas
    se descartan. No se ofrecen franjas pasadas ni que no quepan completas en el bloque.

    Las solicitudes pendientes que aún no tienen veterinario o consultorio (FR_30) reservan
    capacidad solo por lo que les falta: las que no tienen veterinario cuentan contra los
    veterinarios libres y las que no tienen consultorio contra los consultorios libres, en su
    pico de solapamiento dentro de la franja. La franja se ofrece solo si sobran veterinarios y
    consultorios después de esa reserva.

    ``exclude_appointment`` aparta una cita existente (p. ej. la que se confirma o reprograma)
    para que no se cuente contra sí misma. ``now`` permite inyectar el instante de referencia
    en las pruebas; por defecto es la hora actual.

    Carga veterinarios, horarios del día, ausencias del día, citas del día y consultorios en 5
    consultas fijas y calcula el resto en memoria (NFR_10), sobre los mismos helpers que
    ``free_intervals`` y ``free_rooms``.
    """
    now = now or timezone.now()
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
    needs_vet: list[tuple[datetime, datetime]] = []
    needs_room: list[tuple[datetime, datetime]] = []
    for appointment in Appointment.objects.filter(
        scheduled_start__lt=day_end, scheduled_end__gt=day_start
    ).exclude(status=AppointmentStatus.CANCELLED):
        if exclude_appointment is not None and appointment.pk == exclude_appointment.pk:
            continue  # la cita que se está gestionando no se cuenta contra sí misma
        if appointment.veterinarian_id is not None:
            appointments_by_vet[appointment.veterinarian_id].append(appointment)
        else:
            # Solicitud pendiente sin veterinario (FR_30): reserva un veterinario.
            needs_vet.append((appointment.scheduled_start, appointment.scheduled_end))
        if appointment.room_id is not None:
            room_busy[appointment.room_id].append(
                (appointment.scheduled_start, appointment.scheduled_end)
            )
        else:
            # Solicitud pendiente sin consultorio: reserva un consultorio.
            needs_room.append((appointment.scheduled_start, appointment.scheduled_end))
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
        return _rooms_free_from(available_rooms, room_busy, start, end)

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
                    free_vets = free_vets_count(slot_start, slot_end)
                    rooms = rooms_free_at(slot_start, slot_end)
                    # Sobran veterinario y consultorio para la cita nueva solo si alcanzan
                    # después de reservar lo que falta a las solicitudes pendientes.
                    if free_vets > _peak_overlap(needs_vet, slot_start, slot_end) and (
                        len(rooms) > _peak_overlap(needs_room, slot_start, slot_end)
                    ):
                        slots.append(AvailableSlot(vet, slot_start, slot_end, tuple(rooms)))
                cursor += slot_duration
    slots.sort(
        key=lambda slot: (slot.start, slot.veterinarian.last_name, slot.veterinarian.first_name)
    )
    return slots


# --- Solicitud de cita en línea (T25, FR_30, FR_31, BR_16, BR_21) ------------------------------


def _agenda_lock_key(day: date) -> int:
    """Clave determinista (bigint con signo) para el bloqueo advisory de un día de la agenda."""
    digest = hashlib.sha256(f"vetcare-agenda-{day.isoformat()}".encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def lock_agenda(day: date) -> None:
    """Bloqueo advisory de transacción (``pg_advisory_xact_lock``) sobre el día de la agenda.

    Serializa el cálculo de franjas y la escritura de citas de ese día entre todos los
    veterinarios y consultorios — la capacidad de consultorios es compartida y las solicitudes
    pendientes tienen consultorio NULL, así que el bloqueo por fila del veterinario no alcanza.
    Hay que llamarlo dentro de una transacción: fuera de ``transaction.atomic`` falla con
    ``RuntimeError`` en vez de liberar el bloqueo en silencio al terminar la sentencia. El
    bloqueo se libera al hacer commit o rollback.
    T25 (solicitud en línea) y T26 (confirmar, reprogramar, asignar) deben tomar el mismo
    bloqueo para ese día."""
    if not connection.in_atomic_block:
        raise RuntimeError("lock_agenda debe llamarse dentro de transaction.atomic")
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_agenda_lock_key(day)])


def notify_reception_new_request(appointment: Appointment) -> None:
    """FR_31, BR_21: avisa por correo al equipo de recepción de la nueva solicitud pendiente.

    Privacidad (Ley 1581 de 2012): el cuerpo solo trae lo que la recepción necesita para
    clasificar la solicitud — sin la cédula del propietario — y los destinatarios van en bcc,
    así que ninguno ve las direcciones de los demás.

    En desarrollo el correo se imprime en la consola (`docker compose logs api`); en producción
    sale por el servicio de mensajería configurado. Un fallo del envío no debe deshacer la cita:
    se registra en el log (NFR_31) y se traga. Llamar con ``transaction.on_commit`` para que el
    correo solo salga si la transacción se confirma y para no esperar al SMTP con el bloqueo
    tomado."""
    recipients = list(
        User.objects.filter(roles__role_name=RoleName.RECEPTIONIST, is_active=True)
        .distinct()
        .values_list("email", flat=True)
    )
    if not recipients:
        return
    owner = appointment.owner
    try:
        EmailMessage(
            subject=f"Nueva solicitud de cita pendiente · {appointment.pet.name}",
            body=(
                "Hay una nueva solicitud de cita pendiente de confirmar:\n\n"
                f"Propietario: {owner.first_name} {owner.last_name}\n"
                f"Mascota: {appointment.pet.name}\n"
                f"Servicio: {appointment.get_service_type_display()}\n"
                f"Veterinario: por asignar por la recepción (FR_32)\n"
                f"Franja: {appointment.scheduled_start:%Y-%m-%d %H:%M} – "
                f"{appointment.scheduled_end:%H:%M}\n"
                f"Motivo: {appointment.initial_reason or '—'}\n"
            ),
            from_email=None,
            # Un solo mensaje con los destinatarios en bcc: nadie expone su dirección.
            to=[settings.DEFAULT_FROM_EMAIL],
            bcc=recipients,
        ).send()
    except Exception:
        logger.exception(
            "No se pudo notificar a la recepción la solicitud de cita %s", appointment.pk
        )


@transaction.atomic
def request_appointment(
    *,
    owner_user: User,
    pet: Pet,
    service_type: str,
    scheduled_start: datetime,
    initial_reason: str = "",
) -> Appointment:
    """FR_30, BR_16: el propietario solicita una cita en línea eligiendo mascota, tipo de
    servicio y franja (US_OWNER_01); la cita queda pendiente hasta que la recepción la
    confirma. FR_30 no pide veterinario: la recepción asigna veterinario y consultorio al
    confirmar (FR_32, FR_36), así que aquí ambos quedan vacíos.

    La franja ``scheduled_start`` debe ser el inicio de una franja ofrecida por
    ``available_slots`` para ese tipo de servicio, de cualquier veterinario (BR_18, BR_19);
    el fin se deriva de la duración del servicio. Antes de comprobarlo se toma
    ``lock_agenda`` del día (bloqueo advisory por fecha), que cubre toda la capacidad
    compartida del día y serializa solicitudes simultáneas; dentro del bloqueo se rechaza
    también si la mascota ya tiene otra cita (salvo cancelada) que se solape con la pedida,
    para que una misma mascota no se cite dos veces a la misma hora. La restricción de
    exclusión de la base (BR_17) es la red de seguridad y se traduce a un error de negocio."""
    owner = getattr(owner_user, "owner_profile", None)
    if owner is None:
        raise BusinessRuleError("Tu cuenta no tiene una ficha de propietario vinculada.")
    if pet.owner_id != owner.pk:
        raise BusinessRuleError("Esa mascota no está registrada a tu nombre.")
    if pet.status != PetStatus.ACTIVE:
        raise BusinessRuleError("Esa mascota no está activa; no se le pueden solicitar citas.")
    scheduled_end = scheduled_start + slot_duration_for(service_type)
    day = timezone.localtime(scheduled_start).date()
    lock_agenda(day)
    # La misma mascota no puede tener dos citas a la vez (el bloqueo ya evitó la carrera).
    if Appointment.objects.filter(
        pet=pet, scheduled_start__lt=scheduled_end, scheduled_end__gt=scheduled_start
    ).exclude(status=AppointmentStatus.CANCELLED).exists():
        raise BusinessRuleError("Esa mascota ya tiene una cita en ese horario.")
    offered = available_slots(day=day, slot_duration=scheduled_end - scheduled_start)
    if not any(slot.start == scheduled_start for slot in offered):
        raise BusinessRuleError("Esa franja ya no está disponible; elige otra.")
    try:
        with transaction.atomic():
            appointment = Appointment.objects.create(
                pet=pet,
                owner=owner,
                veterinarian=None,  # la recepción lo asigna al confirmar (FR_32)
                room=None,  # la recepción lo asigna al confirmar (FR_36)
                service_type=service_type,
                scheduled_start=scheduled_start,
                scheduled_end=scheduled_end,
                status=AppointmentStatus.PENDING,
                initial_reason=initial_reason.strip(),
            )
    except IntegrityError as exc:
        raise BusinessRuleError("Esa franja ya quedó reservada; elige otra.") from exc
    # La notificación sale solo si la transacción se confirma, y sin bloquear la escritura.
    transaction.on_commit(lambda: notify_reception_new_request(appointment))  # FR_31, BR_21
    return appointment


# --- Gestión de citas en recepción (T26, FR_32–FR_36, BR_17, BR_20) ----------------------------


def appointment_queryset(
    *, status: str | None = None, day: date | None = None, owner: Owner | None = None
) -> QuerySet[Appointment]:
    """Citas con la más próxima primero (FR_32–FR_34). Filtros opcionales: estado (p. ej. las
    solicitudes pendientes), día de inicio en hora local — la agenda diaria de la recepción
    (T27) pide solo ese día en vez de todo el historial — y propietario (Mis citas del
    portal)."""
    queryset = Appointment.objects.select_related(
        "pet", "owner", "veterinarian", "room"
    ).order_by("scheduled_start")
    if status:
        queryset = queryset.filter(status=status)
    if day is not None:
        day_start, day_end = _day_bounds(day)
        queryset = queryset.filter(scheduled_start__gte=day_start, scheduled_start__lt=day_end)
    if owner is not None:
        queryset = queryset.filter(owner=owner)
    return queryset


class AppointmentChangedError(BusinessRuleError):
    """Otra recepción movió la cita de día mientras se gestionaba: no es una elección inválida
    sino una carrera, así que la vista la traduce a ``409`` con ``code: "appointment_changed"``
    para que el cliente recargue la cita y reintente."""


def _check_assignable_veterinarian(user: User) -> None:
    """Solo se asigna a una cita una cuenta activa con rol de veterinario (FR_32, FR_36). Los
    serializers ya filtran así; esto protege a quien llame al servicio directamente."""
    if not user.is_active or not user.roles.filter(role_name=RoleName.VETERINARIAN).exists():
        raise BusinessRuleError("Solo se puede asignar a la cita un veterinario activo.")


def _check_pet_active(appointment: Appointment) -> None:
    """Como al solicitarla (T25), solo se confirma o reprograma la cita de una mascota activa;
    la de una mascota inactiva o fallecida solo se puede cancelar."""
    if appointment.pet.status != PetStatus.ACTIVE:
        raise BusinessRuleError("Esa mascota ya no está activa: su cita solo se puede cancelar.")


def _lock_appointment(appointment_id, extra_days=()) -> Appointment:
    """Bloquea la fila de la cita (``select_for_update``) junto con ``lock_agenda`` del día (o
    días) que ocupa, tomados en orden de fecha para no interbloquearse.

    El día se lee sin bloqueo para saber qué bloquear; si la cita cambió de día entre esa
    lectura y el bloqueo de fila (otro recepcionista la reprogramó y confirmó), se rechaza con
    ``AppointmentChangedError`` pidiendo reintentar: volver a tomar los bloqueos de día dentro
    de la misma transacción los tomaría en otro orden y podría producir interbloqueo
    (deadlock). Un cambio dentro del mismo día no necesita esta comprobación: el bloqueo de ese
    día ya lo cubre, y las validaciones posteriores leen la fila ya bloqueada."""
    day = timezone.localtime(
        Appointment.objects.values_list("scheduled_start", flat=True).get(pk=appointment_id)
    ).date()
    locked_days = {day, *extra_days}
    for locked_day in sorted(locked_days):
        lock_agenda(locked_day)
    appointment = Appointment.objects.select_for_update().get(pk=appointment_id)
    if timezone.localtime(appointment.scheduled_start).date() not in locked_days:
        raise AppointmentChangedError(
            "La cita cambió de franja mientras la gestionabas; inténtalo de nuevo."
        )
    return appointment


def _check_pet_free(appointment: Appointment, start: datetime, end: datetime) -> None:
    """La mascota de la cita no puede tener otra cita (salvo cancelada) que se solape."""
    if (
        Appointment.objects.filter(
            pet_id=appointment.pet_id, scheduled_start__lt=end, scheduled_end__gt=start
        )
        .exclude(status=AppointmentStatus.CANCELLED)
        .exclude(pk=appointment.pk)
        .exists()
    ):
        raise BusinessRuleError("Esa mascota ya tiene otra cita en ese horario.")


def _validate_slot_for(
    appointment: Appointment, start: datetime, end: datetime, veterinarian
) -> None:
    """La franja [start, end) debe estar ofrecida para ``veterinarian`` — o para cualquier
    veterinario si es None — con la propia cita excluida del cálculo (BR_18, BR_19)."""
    if veterinarian is not None:
        offered = is_slot_available(veterinarian, start, end, exclude_appointment=appointment)
    else:
        offered = any(
            slot.start == start
            for slot in available_slots(
                day=timezone.localtime(start).date(),
                slot_duration=end - start,
                exclude_appointment=appointment,
            )
        )
    if not offered:
        raise BusinessRuleError("Esa franja ya no está disponible; elige otra.")


def _validate_room(appointment: Appointment, room, start: datetime, end: datetime) -> None:
    """El consultorio debe estar libre durante toda la franja (BR_17): sin citas — salvo la
    propia — y no en mantenimiento (``free_rooms``)."""
    if room is not None and room not in free_rooms(start, end, exclude_appointment=appointment):
        raise BusinessRuleError("Ese consultorio no está disponible en esa franja.")


@transaction.atomic
def confirm_appointment(*, appointment_id, veterinarian: User, room: Room) -> Appointment:
    """FR_32, FR_36, BR_17: la recepción confirma una solicitud pendiente asignándole
    veterinario y consultorio (US_RECEPTIONIST_02); la cita pasa a CONFIRMED y el listado de
    franjas se actualiza (FR_35, BR_20).

    ``(veterinarian, scheduled_start)`` debe ser una franja ofrecida por ``available_slots``
    para el tipo de servicio de la cita, con la propia cita excluida del cálculo
    (``exclude_appointment``) para que no se bloquee a sí misma, y el consultorio debe
    estar libre durante toda la franja (``free_rooms``: sin citas y no en mantenimiento).
    Se toman ``lock_agenda`` del día y ``select_for_update`` de la fila (``_lock_appointment``);
    la restricción de exclusión de la base (BR_17) es la red de seguridad."""
    _check_assignable_veterinarian(veterinarian)
    appointment = _lock_appointment(appointment_id)
    if appointment.status != AppointmentStatus.PENDING:
        raise BusinessRuleError("Solo se pueden confirmar solicitudes pendientes.")
    _check_pet_active(appointment)
    start, end = appointment.scheduled_start, appointment.scheduled_end
    _check_pet_free(appointment, start, end)
    _validate_slot_for(appointment, start, end, veterinarian)
    _validate_room(appointment, room, start, end)
    appointment.veterinarian = veterinarian
    appointment.room = room
    appointment.status = AppointmentStatus.CONFIRMED
    try:
        with transaction.atomic():
            appointment.save(update_fields=["veterinarian", "room", "status"])
    except IntegrityError as exc:
        raise BusinessRuleError("Esa franja ya quedó reservada; elige otra.") from exc
    return appointment


@transaction.atomic
def assign_appointment(
    *, appointment_id, veterinarian: User | None = None, room: Room | None = None
) -> Appointment:
    """FR_36, BR_17: la recepción asigna o reasigna veterinario y/o consultorio de una cita
    pendiente o confirmada sin cambiar su franja (p. ej. cuando un consultorio entra en
    mantenimiento o un veterinario toma una ausencia). El estado no cambia. Para mover la cita
    y reasignar a la vez está ``reschedule`` con ``veterinarian`` / ``room``.

    Solo se revalida lo que cambia: si cambia el veterinario, la franja actual debe estar
    ofrecida para él (``_validate_slot_for``); si cambia el consultorio, este debe estar libre
    durante toda la franja (``_validate_room``). Lo que no cambia no se revalida: el consultorio
    que ya tiene la cita sigue siendo suyo (la restricción de exclusión impide la doble reserva)
    y el veterinario que ya tenía quedó validado al asignarlo — que su horario se edite después
    no debe impedir, p. ej., cambiar solo el consultorio. Limitación deliberada: al cambiar de
    veterinario la franja debe caer en su rejilla fija (un bloque que empieza a las 8:15 no
    ofrece las 10:00 con duración de 30 min).

    Asignar solo el veterinario a una solicitud pendiente la deja PENDING con veterinario y sin
    consultorio: es un estado intermedio previsto — ``available_slots`` le reserva solo el
    consultorio que le falta y ``confirm`` después asigna ambos y pasa a CONFIRMED.

    Bloqueos: ``_lock_appointment``; la restricción de exclusión (BR_17) es la red de
    seguridad."""
    if veterinarian is None and room is None:
        raise BusinessRuleError("Indica el veterinario o el consultorio a asignar.")
    if veterinarian is not None:
        _check_assignable_veterinarian(veterinarian)
    appointment = _lock_appointment(appointment_id)
    if appointment.status not in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED):
        raise BusinessRuleError("Solo se pueden reasignar citas pendientes o confirmadas.")
    start, end = appointment.scheduled_start, appointment.scheduled_end
    if veterinarian is not None:
        _validate_slot_for(appointment, start, end, veterinarian)
    if room is not None:
        _validate_room(appointment, room, start, end)
    update_fields = []
    if veterinarian is not None:
        appointment.veterinarian = veterinarian
        update_fields.append("veterinarian")
    if room is not None:
        appointment.room = room
        update_fields.append("room")
    try:
        with transaction.atomic():
            appointment.save(update_fields=update_fields)
    except IntegrityError as exc:
        raise BusinessRuleError("Esa franja ya quedó reservada; elige otra.") from exc
    return appointment


@transaction.atomic
def reschedule_appointment(
    *,
    appointment_id,
    scheduled_start: datetime,
    veterinarian: User | None = None,
    room: Room | None = None,
) -> Appointment:
    """FR_33, FR_36, BR_17, BR_20: la recepción reprograma una cita pendiente o confirmada a
    una nueva franja (obligatoria) y, si los envía, le cambia veterinario y/o consultorio en la
    misma operación. El fin se recalcula con la duración del tipo de servicio; mascota y estado
    se conservan, y lo que no se envía también (para cambiar solo veterinario o consultorio sin
    mover la franja está ``assign``).

    Mover y reasignar a la vez evita un callejón sin salida de hacerlo en dos llamadas: si el
    consultorio actual está ocupado en la nueva franja y el nuevo lo está en la actual, ni
    ``reschedule`` sola ni ``assign`` sola pasan, aunque «nueva franja + nuevo consultorio» sí
    es válida (igual con el veterinario).

    Como cambia la franja se revalida todo lo que depende de ella contra el veterinario y el
    consultorio resultantes, con la propia cita excluida del cálculo: la mascota debe seguir
    activa y sin otra cita solapada, la nueva franja debe estar ofrecida para el veterinario
    resultante (o para cualquiera si la cita no tiene) y el consultorio resultante debe estar
    libre en ella (``_validate_slot_for`` / ``_validate_room``). Bloqueos: ``_lock_appointment``
    con el día actual y el nuevo; la restricción de exclusión (BR_17) es la red de seguridad."""
    if veterinarian is not None:
        _check_assignable_veterinarian(veterinarian)
    new_day = timezone.localtime(scheduled_start).date()
    appointment = _lock_appointment(appointment_id, extra_days={new_day})
    if appointment.status not in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED):
        raise BusinessRuleError("Solo se pueden reprogramar citas pendientes o confirmadas.")
    _check_pet_active(appointment)
    start = scheduled_start
    end = scheduled_start + slot_duration_for(appointment.service_type)
    target_vet = veterinarian if veterinarian is not None else appointment.veterinarian
    target_room = room if room is not None else appointment.room
    _check_pet_free(appointment, start, end)
    _validate_slot_for(appointment, start, end, target_vet)
    _validate_room(appointment, target_room, start, end)
    appointment.scheduled_start = start
    appointment.scheduled_end = end
    appointment.veterinarian = target_vet
    appointment.room = target_room
    try:
        with transaction.atomic():
            appointment.save(
                update_fields=["scheduled_start", "scheduled_end", "veterinarian", "room"]
            )
    except IntegrityError as exc:
        raise BusinessRuleError("Esa franja ya quedó reservada; elige otra.") from exc
    return appointment


@transaction.atomic
def cancel_appointment(*, appointment_id) -> Appointment:
    """FR_34, BR_20: la recepción cancela una cita pendiente o confirmada; la franja queda
    libre en el listado de franjas disponibles, que se actualiza al momento (FR_35) — las
    canceladas no cuentan. Una cita ya cancelada, completada o con inasistencia no se puede
    cancelar de nuevo."""
    appointment = _lock_appointment(appointment_id)
    if appointment.status == AppointmentStatus.CANCELLED:
        raise BusinessRuleError("Esa cita ya está cancelada.")
    if appointment.status in (AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW):
        raise BusinessRuleError("Esa cita ya se realizó; no se puede cancelar.")
    appointment.status = AppointmentStatus.CANCELLED
    appointment.save(update_fields=["status"])
    return appointment


# --- Autogestión del propietario (T43, FR_39–FR_41, BR_19, US_OWNER_04) ---------------------


def notify_reception_owner_change(
    appointment: Appointment, change: str, previous_start: datetime | None = None
) -> None:
    """Avisa a la recepción que el propietario canceló o reprogramó su cita. Mismas reglas de
    privacidad y de tolerancia a fallos que ``notify_reception_new_request``."""
    recipients = list(
        User.objects.filter(roles__role_name=RoleName.RECEPTIONIST, is_active=True)
        .distinct()
        .values_list("email", flat=True)
    )
    if not recipients:
        return
    owner = appointment.owner
    start = timezone.localtime(appointment.scheduled_start)
    lines = [
        f"El propietario {change} su cita:\n",
        f"Propietario: {owner.first_name} {owner.last_name}",
        f"Mascota: {appointment.pet.name}",
        f"Servicio: {appointment.get_service_type_display()}",
    ]
    if previous_start is not None:
        lines.append(f"Franja anterior: {timezone.localtime(previous_start):%Y-%m-%d %H:%M}")
        lines.append(f"Nueva franja: {start:%Y-%m-%d %H:%M} (pendiente de confirmar)")
    else:
        lines.append(f"Franja liberada: {start:%Y-%m-%d %H:%M}")
    try:
        EmailMessage(
            subject=f"Cita {change} por el propietario · {appointment.pet.name}",
            body="\n".join(lines) + "\n",
            from_email=None,
            to=[settings.DEFAULT_FROM_EMAIL],
            bcc=recipients,
        ).send()
    except Exception:
        logger.exception("No se pudo avisar a la recepción el cambio de la cita %s", appointment.pk)


def _check_owner_can_change(owner_user: User, appointment: Appointment) -> None:
    """El propietario solo cambia sus propias citas pendientes o confirmadas que aún no
    empiezan (FR_40, FR_41)."""
    owner = getattr(owner_user, "owner_profile", None)
    if owner is None or appointment.owner_id != owner.pk:
        raise BusinessRuleError("Esa cita no es tuya.")
    if appointment.status not in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED):
        raise BusinessRuleError("Solo puedes cambiar citas pendientes o confirmadas.")
    if appointment.scheduled_start <= timezone.now():
        raise BusinessRuleError(
            "Esa cita ya empezó o pasó; comunícate con la clínica para cualquier cambio."
        )


@transaction.atomic
def owner_cancel_appointment(*, owner_user: User, appointment_id) -> Appointment:
    """FR_41, BR_20: el propietario cancela su cita antes de que empiece; la franja vuelve a
    ofrecerse y la recepción recibe un aviso."""
    appointment = _lock_appointment(appointment_id)
    _check_owner_can_change(owner_user, appointment)
    appointment.status = AppointmentStatus.CANCELLED
    appointment.save(update_fields=["status"])
    transaction.on_commit(lambda: notify_reception_owner_change(appointment, "canceló"))
    return appointment


@transaction.atomic
def owner_reschedule_appointment(
    *, owner_user: User, appointment_id, scheduled_start: datetime
) -> Appointment:
    """FR_40, BR_19: el propietario mueve su cita a otra franja ofrecida para su tipo de
    servicio, de cualquier veterinario, con la propia cita excluida del cálculo. Como en la
    solicitud en línea (FR_30), el propietario no elige veterinario ni consultorio: la cita
    vuelve a quedar pendiente, sin ellos, para que la recepción la confirme de nuevo (BR_16), y
    se le avisa. Bloqueos: ``_lock_appointment`` con el día actual y el nuevo."""
    new_day = timezone.localtime(scheduled_start).date()
    appointment = _lock_appointment(appointment_id, extra_days={new_day})
    _check_owner_can_change(owner_user, appointment)
    _check_pet_active(appointment)
    if scheduled_start == appointment.scheduled_start:
        raise BusinessRuleError("Elige una franja distinta a la actual.")
    previous_start = appointment.scheduled_start
    end = scheduled_start + slot_duration_for(appointment.service_type)
    _check_pet_free(appointment, scheduled_start, end)
    _validate_slot_for(appointment, scheduled_start, end, None)
    appointment.scheduled_start = scheduled_start
    appointment.scheduled_end = end
    appointment.veterinarian = None
    appointment.room = None
    appointment.status = AppointmentStatus.PENDING
    try:
        with transaction.atomic():
            appointment.save(
                update_fields=[
                    "scheduled_start",
                    "scheduled_end",
                    "veterinarian",
                    "room",
                    "status",
                ]
            )
    except IntegrityError as exc:
        raise BusinessRuleError("Esa franja ya quedó reservada; elige otra.") from exc
    transaction.on_commit(
        lambda: notify_reception_owner_change(appointment, "reprogramó", previous_start)
    )
    return appointment


# --- Agenda del veterinario (T33): atender y registrar inasistencia ------------------------

# Lo que ve el veterinario en su agenda: las citas confirmadas y las ya cerradas del día.
VET_AGENDA_STATUSES = (
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.COMPLETED,
    AppointmentStatus.NO_SHOW,
)


def vet_agenda(veterinarian: User, day: date) -> QuerySet[Appointment]:
    """Citas del veterinario ese día, por hora."""
    return appointment_queryset(day=day).filter(
        veterinarian=veterinarian, status__in=VET_AGENDA_STATUSES
    )


def _check_can_close(appointment: Appointment, now: datetime) -> None:
    if appointment.status != AppointmentStatus.CONFIRMED:
        raise BusinessRuleError(
            f"La cita está {appointment.get_status_display().lower()}: solo se cierra una "
            "confirmada."
        )


@transaction.atomic
def complete_appointment(*, appointment_id, now: datetime | None = None) -> Appointment:
    """El veterinario atendió la cita: queda completada. No se puede antes del día de la cita."""
    now = now or timezone.now()
    appointment = _lock_appointment(appointment_id)
    _check_can_close(appointment, now)
    if timezone.localtime(appointment.scheduled_start).date() > timezone.localtime(now).date():
        raise BusinessRuleError("La cita es de otro día: se atiende el día que está agendada.")
    appointment.status = AppointmentStatus.COMPLETED
    appointment.save(update_fields=["status"])
    return appointment


@transaction.atomic
def mark_no_show(*, appointment_id, now: datetime | None = None) -> Appointment:
    """La mascota no llegó: solo cuando la hora de la cita ya pasó."""
    now = now or timezone.now()
    appointment = _lock_appointment(appointment_id)
    _check_can_close(appointment, now)
    if appointment.scheduled_start > now:
        raise BusinessRuleError(
            "La cita aún no empieza: espera a su hora para marcar inasistencia."
        )
    appointment.status = AppointmentStatus.NO_SHOW
    appointment.save(update_fields=["status"])
    return appointment
