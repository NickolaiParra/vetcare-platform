"""Lógica de negocio del módulo Hospitalización. Las vistas llaman a estas funciones."""

from datetime import datetime

from django.db import IntegrityError, transaction
from django.db.models import Prefetch, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import BusinessRuleError
from apps.clients.models import Pet, PetStatus

from .models import (
    Cage,
    CageStatus,
    HealthStatus,
    Hospitalization,
    RoundObservation,
    StatusChange,
)


def hospitalization_queryset() -> QuerySet[Hospitalization]:
    return Hospitalization.objects.select_related(
        "pet__species", "pet__owner", "cage", "admitted_by"
    )


def active_hospitalizations() -> QuerySet[Hospitalization]:
    return hospitalization_queryset().filter(discharge_date__isnull=True)


# --- Mapa de ocupación (FR_42, FR_43) ---------------------------------------------------


def occupancy_map() -> QuerySet[Cage]:
    """Jaulas con su paciente internado, si lo hay, en 2 consultas.

    Cada jaula trae ``active_hospitalizations``: una lista con cero o un elemento.
    """
    return Cage.objects.prefetch_related(
        Prefetch(
            "hospitalizations",
            queryset=active_hospitalizations(),
            to_attr="active_hospitalizations",
        )
    )


# --- Ingreso (FR_44, FR_45, BR_23, BR_24) -----------------------------------------------


@transaction.atomic
def admit(
    *,
    pet: Pet,
    cage: Cage,
    initial_status: str,
    veterinarian: User,
    admission_reason: str = "",
    admission_date: datetime | None = None,
) -> Hospitalization:
    """Interna a la mascota en una jaula libre con su estado inicial y ocupa la jaula.

    La jaula se bloquea mientras dura la transacción, así dos ingresos simultáneos a la misma
    jaula no pueden ganar los dos (BR_23). El estado inicial queda en la bitácora de cambios
    de estado, sin estado previo (BR_24).
    """
    if initial_status not in HealthStatus.values:
        raise BusinessRuleError("El estado inicial no es válido.")
    cage = Cage.objects.select_for_update().get(pk=cage.pk)
    if cage.occupancy_status == CageStatus.OUT_OF_SERVICE:
        raise BusinessRuleError(f"La jaula {cage.cage_code} está fuera de servicio.")
    if cage.occupancy_status != CageStatus.FREE:
        raise BusinessRuleError(f"La jaula {cage.cage_code} ya está ocupada. Escoge una libre.")
    if pet.status != PetStatus.ACTIVE:
        raise BusinessRuleError(f"{pet.name} no está activa y no se puede internar.")
    if Hospitalization.objects.filter(pet=pet, discharge_date__isnull=True).exists():
        raise BusinessRuleError(f"{pet.name} ya está hospitalizada.")

    admitted_at = admission_date or timezone.now()
    try:
        with transaction.atomic():
            hospitalization = Hospitalization.objects.create(
                pet=pet,
                cage=cage,
                admitted_by=veterinarian,
                admission_date=admitted_at,
                admission_reason=admission_reason,
                current_status=initial_status,
            )
    except IntegrityError as exc:  # Otro ingreso de la misma mascota ganó la carrera.
        raise BusinessRuleError(f"{pet.name} ya está hospitalizada.") from exc
    StatusChange.objects.create(
        hospitalization=hospitalization,
        changed_by=veterinarian,
        previous_status="",
        new_status=initial_status,
        changed_at=admitted_at,
    )
    cage.occupancy_status = CageStatus.OCCUPIED
    cage.save(update_fields=["occupancy_status"])
    return hospitalization


# --- Alta (FR_46, FR_47, BR_26) ---------------------------------------------------------


@transaction.atomic
def discharge(
    hospitalization: Hospitalization,
    *,
    discharge_summary: str,
    discharge_date: datetime | None = None,
) -> Hospitalization:
    """Registra la fecha y el resumen del alta y libera la jaula (BR_26)."""
    hospitalization = Hospitalization.objects.select_for_update().get(pk=hospitalization.pk)
    if not hospitalization.is_active:
        raise BusinessRuleError(f"{hospitalization.pet.name} ya fue dada de alta.")
    if not discharge_summary.strip():
        raise BusinessRuleError("El alta necesita un resumen.")
    discharged_at = discharge_date or timezone.now()
    if discharged_at < hospitalization.admission_date:
        raise BusinessRuleError("La fecha del alta no puede ser anterior a la del ingreso.")

    hospitalization.discharge_date = discharged_at
    hospitalization.discharge_summary = discharge_summary.strip()
    hospitalization.save(update_fields=["discharge_date", "discharge_summary"])
    Cage.objects.filter(pk=hospitalization.cage_id).update(occupancy_status=CageStatus.FREE)
    return hospitalization


# --- Rondas y cambios de estado (FR_45, FR_46, BR_24) -----------------------------------


def _active_for_update(hospitalization: Hospitalization) -> Hospitalization:
    hospitalization = (
        Hospitalization.objects.select_for_update().select_related("pet").get(pk=hospitalization.pk)
    )
    if not hospitalization.is_active:
        raise BusinessRuleError(
            f"{hospitalization.pet.name} ya fue dada de alta: no se anotan rondas ni estados."
        )
    return hospitalization


@transaction.atomic
def record_round(hospitalization: Hospitalization, *, staff: User, notes: str) -> RoundObservation:
    """Anota lo que se observó en la ronda, con quién y cuándo."""
    hospitalization = _active_for_update(hospitalization)
    if not notes.strip():
        raise BusinessRuleError("Escribe lo que observaste en la ronda.")
    return RoundObservation.objects.create(
        hospitalization=hospitalization, staff_user=staff, notes=notes.strip()
    )


@transaction.atomic
def change_status(
    hospitalization: Hospitalization, *, veterinarian: User, new_status: str
) -> StatusChange:
    """Cambia el estado del paciente y deja el cambio en la bitácora con el estado anterior
    (BR_24). El mapa de ocupación toma el color del estado nuevo."""
    if new_status not in HealthStatus.values:
        raise BusinessRuleError("El estado no es válido.")
    hospitalization = _active_for_update(hospitalization)
    previous = hospitalization.current_status
    if previous == new_status:
        raise BusinessRuleError("El paciente ya tiene ese estado.")
    hospitalization.current_status = new_status
    hospitalization.save(update_fields=["current_status"])
    return StatusChange.objects.create(
        hospitalization=hospitalization,
        changed_by=veterinarian,
        previous_status=previous,
        new_status=new_status,
    )


def timeline(hospitalization: Hospitalization) -> list[dict]:
    """Rondas y cambios de estado de la internación, del más reciente al más antiguo."""
    events = [
        {
            "kind": "ROUND",
            "at": item.observed_at,
            "by": item.staff_user,
            "notes": item.notes,
            "previous_status": None,
            "new_status": None,
        }
        for item in hospitalization.round_observations.select_related("staff_user")
    ] + [
        {
            "kind": "STATUS",
            "at": item.changed_at,
            "by": item.changed_by,
            "notes": "",
            "previous_status": item.previous_status or None,
            "new_status": item.new_status,
        }
        for item in hospitalization.status_changes.select_related("changed_by")
    ]
    return sorted(events, key=lambda event: event["at"], reverse=True)
