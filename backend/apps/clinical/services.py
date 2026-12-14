"""Lógica de negocio del módulo Historia clínica. Las vistas llaman a estas funciones."""

from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Prefetch, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import BusinessRuleError
from apps.clients.models import Pet
from apps.hospitalization.models import Hospitalization
from apps.inventory.models import ConsumptionOrigin, InventoryBatch, InventoryItemType, Vaccine
from apps.inventory.services import InventoryBusinessRuleError, InventoryService

from .models import AuditAction, AuditLog, ConsultationRecord, Prescription, Vaccination

# Campos clínicos que se escriben en una consulta y se copian al corregirla.
CLINICAL_FIELDS = (
    "consultation_date",
    "reason_for_visit",
    "weight",
    "temperature",
    "heart_rate",
    "respiratory_rate",
    "diagnosis",
    "treatment",
    "evolution_notes",
    "surgical_history",
    "species_details",
)


def consultation_queryset() -> QuerySet[ConsultationRecord]:
    return ConsultationRecord.objects.select_related(
        "pet__species", "pet__owner", "veterinarian", "previous_version"
    )


# --- Bitácora de auditoría (NFR_20, BR_12) ----------------------------------------------


def log_access(user: User, records, action: str) -> None:
    """Deja en ``audit_log`` quién hizo qué sobre cada versión de la historia, y cuándo.

    Las vistas registran ``VIEW``; abrir y corregir registran ``CREATE`` y ``CORRECT`` en la
    misma transacción que guarda la consulta, así no queda una sin la otra.
    """
    AuditLog.objects.bulk_create(
        AuditLog(user=user, consultation_record=record, action=action) for record in records
    )


# --- Abrir una consulta (FR_19, FR_20) --------------------------------------------------


@transaction.atomic
def open_consultation(
    *, pet: Pet, veterinarian: User, prescriptions=(), **data
) -> ConsultationRecord:
    """Guarda la consulta del veterinario como versión 1 y lo registra en la bitácora (BR_12).

    ``species_details`` ya debe venir validado contra la especie de la mascota (BR_10).
    ``prescriptions`` son los medicamentos recetados: cada uno descuenta del inventario lo que
    se entrega, en la misma transacción. Si un medicamento no alcanza, no se guarda nada
    (FR_28, FR_29, BR_15).
    """
    unknown = set(data) - set(CLINICAL_FIELDS)
    if unknown:
        raise ValueError(f"Campos desconocidos: {', '.join(sorted(unknown))}")
    record = ConsultationRecord.objects.create(
        pet=pet, veterinarian=veterinarian, version=1, **data
    )
    for line, entry in enumerate(prescriptions, start=1):
        prescribe(record, line=line, prescribed_by=veterinarian, **entry)
    log_access(veterinarian, [record], AuditAction.CREATE)
    return record


def prescribe(
    record: ConsultationRecord, *, line: int, prescribed_by: User, item, quantity: int, **text
) -> Prescription:
    """Agrega un medicamento a la receta y descuenta lo entregado, empezando por el lote que
    vence primero y sin tocar los vencidos."""
    if item.item_type != InventoryItemType.MEDICINE or not item.is_active:
        raise BusinessRuleError(f"{item.name} no es un medicamento activo del inventario.")
    prescription = Prescription.objects.create(
        consultation=record, item=item, line=line, quantity=quantity, **text
    )
    try:
        InventoryService.deduct(
            item,
            quantity,
            ConsumptionOrigin.PRESCRIPTION,
            prescribed_by,
            reference=f"Consulta {record.id}",
        )
    except InventoryBusinessRuleError as exc:
        raise BusinessRuleError(str(exc)) from exc
    return prescription


def attach_prescriptions(records) -> None:
    """Deja en cada consulta ``prescription_list``: la receta de su versión 1, que es donde se
    registró. Una consulta por mascota para recorrer las versiones y otra para las recetas."""
    records = list(records)
    if not records:
        return
    chains = dict(
        ConsultationRecord.objects.filter(pet_id__in={r.pet_id for r in records}).values_list(
            "id", "previous_version_id"
        )
    )

    def first_of(record_id):
        while chains.get(record_id):
            record_id = chains[record_id]
        return record_id

    first = {r.pk: first_of(r.pk) for r in records}
    by_first: dict = {}
    for prescription in Prescription.objects.filter(
        consultation_id__in=set(first.values())
    ).select_related("item"):
        by_first.setdefault(prescription.consultation_id, []).append(prescription)
    for record in records:
        record.prescription_list = by_first.get(first[record.pk], [])


def prescriptions_of(record: ConsultationRecord) -> list[Prescription]:
    if not hasattr(record, "prescription_list"):
        attach_prescriptions([record])
    return record.prescription_list


# --- Corregir una consulta (BR_11, NFR_21, NFR_22) --------------------------------------


@transaction.atomic
def correct_consultation(
    record: ConsultationRecord, *, veterinarian: User, **changes
) -> ConsultationRecord:
    """Crea la versión siguiente de una consulta. La anterior queda intacta.

    Lo que no venga en ``changes`` se copia de la versión que se corrige. La nueva versión
    queda firmada por el veterinario que corrige y la corrección queda en la bitácora
    (BR_12). Solo se corrige la última versión.
    """
    unknown = set(changes) - set(CLINICAL_FIELDS)
    if unknown:
        raise ValueError(f"Campos desconocidos: {', '.join(sorted(unknown))}")
    record = ConsultationRecord.objects.select_for_update().get(pk=record.pk)
    _check_is_latest(record)
    data = {field: getattr(record, field) for field in CLINICAL_FIELDS}
    data.update(changes)
    try:
        with transaction.atomic():
            new = ConsultationRecord.objects.create(
                pet=record.pet,
                veterinarian=veterinarian,
                version=record.version + 1,
                previous_version=record,
                **data,
            )
    except IntegrityError as exc:  # Otra corrección de la misma versión ganó la carrera.
        raise BusinessRuleError(_already_corrected_message(record)) from exc
    log_access(veterinarian, [new], AuditAction.CORRECT)
    return new


def _check_is_latest(record: ConsultationRecord) -> None:
    if ConsultationRecord.objects.filter(previous_version=record).exists():
        raise BusinessRuleError(_already_corrected_message(record))


def _already_corrected_message(record: ConsultationRecord) -> str:
    return (
        f"La versión {record.version} ya fue corregida. "
        "Abre la última versión de la consulta y corrige esa."
    )


# --- Versiones de una consulta ----------------------------------------------------------


def versions_of(record: ConsultationRecord) -> list[ConsultationRecord]:
    """Todas las versiones de la consulta a la que pertenece ``record``, de la 1 a la última."""
    first = record
    while first.previous_version_id:
        first = consultation_queryset().get(pk=first.previous_version_id)
    chain = [first]
    while True:
        following = consultation_queryset().filter(previous_version=chain[-1]).first()
        if following is None:
            return chain
        chain.append(following)


def is_latest(record: ConsultationRecord) -> bool:
    return not ConsultationRecord.objects.filter(previous_version=record).exists()


# --- Historial del paciente (FR_24) -----------------------------------------------------


def patient_history(pet: Pet) -> QuerySet[ConsultationRecord]:
    """Consultas del paciente en su última versión, de la más reciente a la más antigua.

    Las versiones corregidas se ven desde el detalle de cada consulta.
    """
    return consultation_queryset().filter(pet=pet, next_version__isnull=True)


# --- Vacunas (FR_26, FR_27, BR_14, US_VET_03) -------------------------------------------


def available_vaccines(today: date | None = None) -> QuerySet[Vaccine]:
    """Vacunas activas con los lotes que se pueden aplicar: con dosis y sin vencer."""
    today = today or timezone.localdate()
    usable = InventoryBatch.objects.filter(
        quantity_remaining__gt=0, expiration_date__gte=today
    ).order_by("expiration_date", "lot_number")
    return (
        Vaccine.objects.filter(item__is_active=True)
        .select_related("item")
        .prefetch_related(Prefetch("item__batches", queryset=usable, to_attr="usable_batches"))
    )


def next_due_date(vaccine: Vaccine, administered_date: date) -> date | None:
    """Fecha de la próxima dosis: la aplicación más el intervalo de la vacuna (FR_27)."""
    if vaccine.revaccination_interval_days is None:
        return None
    return administered_date + timedelta(days=vaccine.revaccination_interval_days)


@transaction.atomic
def register_vaccination(
    *,
    pet: Pet,
    batch: InventoryBatch,
    administered_by: User,
    administered_date: date | None = None,
    notes: str = "",
) -> Vaccination:
    """Registra la vacuna aplicada, calcula la próxima dosis y descuenta una dosis del lote.

    Todo se guarda junto: si el lote está vencido o sin dosis, no queda registrada (BR_14).
    """
    administered_date = administered_date or timezone.localdate()
    if administered_date > timezone.localdate():
        raise BusinessRuleError("La fecha de aplicación no puede ser futura.")
    vaccine = Vaccine.objects.select_related("item").filter(item_id=batch.item_id).first()
    if vaccine is None:
        raise BusinessRuleError(
            "Ese lote no es de una vacuna configurada. Revisa sus datos en inventario."
        )

    vaccination = Vaccination.objects.create(
        pet=pet,
        vaccine=vaccine,
        batch=batch,
        administered_by=administered_by,
        administered_date=administered_date,
        next_due_date=next_due_date(vaccine, administered_date),
        notes=notes.strip(),
    )
    try:
        InventoryService.deduct_from_batch(
            batch,
            1,
            ConsumptionOrigin.VACCINATION,
            administered_by,
            reference=f"Vacunación {vaccination.id}",
            used_on=administered_date,
        )
    except InventoryBusinessRuleError as exc:
        raise BusinessRuleError(str(exc)) from exc
    return vaccination


def vaccinations_of(pet: Pet) -> QuerySet[Vaccination]:
    """Historial de vacunas del paciente, la más reciente primero (FR_24)."""
    return Vaccination.objects.filter(pet=pet).select_related(
        "vaccine__item", "batch", "administered_by"
    )


# --- Resumen médico para el portal del propietario (US_OWNER_02) --------------------------


def owner_pet(owner_user: User, pet_id) -> Pet | None:
    """La mascota ``pet_id`` si es del propietario de esta cuenta; ``None`` si no existe o es de
    otro (para no revelar qué mascotas existen, ambos casos responden igual)."""
    return (
        Pet.objects.select_related("species", "owner")
        .filter(pk=pet_id, owner__user=owner_user)
        .first()
    )


def active_hospitalization(pet: Pet):
    """Hospitalización en curso de la mascota (sin alta), o ``None``."""
    return (
        Hospitalization.objects.select_related("cage")
        .filter(pet=pet, discharge_date__isnull=True)
        .first()
    )
