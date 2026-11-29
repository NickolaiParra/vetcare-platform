"""Lógica de negocio del módulo Historia clínica. Las vistas llaman a estas funciones."""

from django.db import IntegrityError, transaction
from django.db.models import QuerySet

from apps.accounts.models import User
from apps.accounts.services import BusinessRuleError
from apps.clients.models import Pet

from .models import ConsultationRecord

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


# --- Abrir una consulta (FR_19, FR_20) --------------------------------------------------


def open_consultation(*, pet: Pet, veterinarian: User, **data) -> ConsultationRecord:
    """Guarda la consulta del veterinario como versión 1.

    ``species_details`` ya debe venir validado contra la especie de la mascota (BR_10).
    """
    unknown = set(data) - set(CLINICAL_FIELDS)
    if unknown:
        raise ValueError(f"Campos desconocidos: {', '.join(sorted(unknown))}")
    return ConsultationRecord.objects.create(pet=pet, veterinarian=veterinarian, version=1, **data)


# --- Corregir una consulta (BR_11, NFR_21, NFR_22) --------------------------------------


@transaction.atomic
def correct_consultation(
    record: ConsultationRecord, *, veterinarian: User, **changes
) -> ConsultationRecord:
    """Crea la versión siguiente de una consulta. La anterior queda intacta.

    Lo que no venga en ``changes`` se copia de la versión que se corrige. La nueva versión
    queda firmada por el veterinario que corrige. Solo se corrige la última versión.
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
            return ConsultationRecord.objects.create(
                pet=record.pet,
                veterinarian=veterinarian,
                version=record.version + 1,
                previous_version=record,
                **data,
            )
    except IntegrityError as exc:  # Otra corrección de la misma versión ganó la carrera.
        raise BusinessRuleError(_already_corrected_message(record)) from exc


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
