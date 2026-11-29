"""Campos de la ficha clínica que dependen de la especie del paciente (FR_19, BR_10).

Cada grupo de consulta (perro, gato, exótico) tiene sus campos propios, que se guardan en
``consultation_record.species_details``. Los rangos normales de signos vitales cambian por
especie (US_VET_01) y sirven de referencia en el formulario: un valor fuera de rango se
registra igual y se marca, porque un paciente con fiebre es justamente lo que hay que anotar.
Solo se rechazan valores imposibles (``VITAL_LIMITS``), que son errores de digitación.

Los rangos son valores de referencia generales y la clínica puede ajustarlos aquí.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from apps.clients.models import Species, SpeciesGroup

# --- Definición de campos --------------------------------------------------------------


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str  # "integer", "decimal", "choice" o "text"
    choices: tuple[tuple[str, str], ...] = ()
    min: Decimal | None = None
    max: Decimal | None = None
    unit: str = ""

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "kind": self.kind,
            "choices": [{"value": value, "label": label} for value, label in self.choices],
            "min": self.min,
            "max": self.max,
            "unit": self.unit,
        }


HYDRATION = (
    ("NORMAL", "Normal"),
    ("MILD", "Deshidratación leve"),
    ("MODERATE", "Deshidratación moderada"),
    ("SEVERE", "Deshidratación severa"),
)
MUCOUS_MEMBRANES = (
    ("PINK", "Rosadas"),
    ("PALE", "Pálidas"),
    ("ICTERIC", "Ictéricas"),
    ("CYANOTIC", "Cianóticas"),
    ("CONGESTED", "Congestivas"),
)

_DOMESTIC = (
    Field("body_condition_score", "Condición corporal (1-9)", "integer", min=1, max=9),
    Field("hydration", "Hidratación", "choice", choices=HYDRATION),
    Field("mucous_membranes", "Mucosas", "choice", choices=MUCOUS_MEMBRANES),
    Field(
        "capillary_refill_seconds",
        "Llenado capilar",
        "decimal",
        min=Decimal("0"),
        max=Decimal("10"),
        unit="s",
    ),
)

FIELDS: dict[str, tuple[Field, ...]] = {
    SpeciesGroup.DOG: _DOMESTIC,
    SpeciesGroup.CAT: (
        *_DOMESTIC,
        Field(
            "retroviral_status",
            "FIV/FeLV",
            "choice",
            choices=(("NEGATIVE", "Negativo"), ("POSITIVE", "Positivo"), ("UNKNOWN", "Sin prueba")),
        ),
    ),
    SpeciesGroup.EXOTIC: (
        Field("body_condition_score", "Condición corporal (1-5)", "integer", min=1, max=5),
        Field("diet", "Dieta", "text"),
        Field("housing", "Alojamiento (jaula, terrario, libre…)", "text"),
        Field(
            "habitat_temperature",
            "Temperatura del hábitat",
            "decimal",
            min=Decimal("0"),
            max=Decimal("50"),
            unit="°C",
        ),
    ),
}

# --- Signos vitales --------------------------------------------------------------------

VITALS = ("temperature", "heart_rate", "respiratory_rate")
VITAL_UNITS = {"temperature": "°C", "heart_rate": "lpm", "respiratory_rate": "rpm"}

# Límites físicos: fuera de ellos el valor es un error de digitación y se rechaza.
VITAL_LIMITS = {
    "temperature": (Decimal("15"), Decimal("46")),
    "heart_rate": (1, 1000),
    "respiratory_rate": (1, 300),
}


# Rangos normales por especie (nombre sembrado en clients/0002_seed_species). Una especie que
# no aparece usa los de su grupo; los exóticos sin rango propio no tienen referencia.
def _ranges(temperature: tuple[str, str], heart_rate: tuple, respiratory_rate: tuple) -> dict:
    low, high = temperature
    return {
        "temperature": (Decimal(low), Decimal(high)),
        "heart_rate": heart_rate,
        "respiratory_rate": respiratory_rate,
    }


NORMAL_RANGES: dict[str, dict[str, tuple]] = {
    "Perro": _ranges(("37.5", "39.2"), (60, 140), (10, 30)),
    "Gato": _ranges(("37.8", "39.2"), (140, 220), (20, 30)),
    "Ave": _ranges(("40.0", "42.0"), (120, 400), (15, 45)),
    "Conejo": _ranges(("38.5", "40.0"), (130, 325), (30, 60)),
    "Hámster": _ranges(("36.0", "38.0"), (250, 500), (35, 135)),
    # Los reptiles regulan su temperatura con el ambiente: no hay un rango fijo.
    "Reptil": {},
}
GROUP_RANGES: dict[str, dict[str, tuple]] = {
    SpeciesGroup.DOG: NORMAL_RANGES["Perro"],
    SpeciesGroup.CAT: NORMAL_RANGES["Gato"],
    SpeciesGroup.EXOTIC: {},
}


def normal_ranges(species: Species) -> dict[str, tuple]:
    if species.species_name in NORMAL_RANGES:
        return NORMAL_RANGES[species.species_name]
    return GROUP_RANGES.get(species.consultation_group, {})


def form_for(species: Species) -> dict:
    """Lo que el formulario de la consulta debe mostrar para esta especie."""
    ranges = normal_ranges(species)
    return {
        "species": species.species_name,
        "consultation_group": species.consultation_group,
        "species_fields": [field.as_dict() for field in FIELDS.get(species.consultation_group, ())],
        "vital_signs": [
            {
                "key": key,
                "unit": VITAL_UNITS[key],
                "normal_min": ranges.get(key, (None, None))[0],
                "normal_max": ranges.get(key, (None, None))[1],
            }
            for key in VITALS
        ],
    }


def out_of_range(species: Species, values: dict) -> dict[str, str]:
    """Signos vitales fuera del rango normal: ``{"temperature": "HIGH", ...}``."""
    flags = {}
    for key, (low, high) in normal_ranges(species).items():
        value = values.get(key)
        if value is None:
            continue
        if value < low:
            flags[key] = "LOW"
        elif value > high:
            flags[key] = "HIGH"
    return flags


# --- Validación de species_details ----------------------------------------------------


def clean_species_details(species: Species, details: dict) -> dict:
    """Valida ``species_details`` contra los campos de la especie y devuelve los valores limpios.

    Lanza ``ValueError`` con un diccionario ``{campo: mensaje}`` si algo no es válido.
    """
    if not isinstance(details, dict):
        raise ValueError({"species_details": "Debe ser un objeto con los campos de la especie."})
    fields = {field.key: field for field in FIELDS.get(species.consultation_group, ())}
    errors: dict[str, str] = {}
    cleaned: dict = {}
    for key, raw in details.items():
        field = fields.get(key)
        if field is None:
            errors[key] = f"No es un campo de la ficha de {species.species_name}."
            continue
        if raw is None or raw == "":
            continue
        try:
            cleaned[key] = _clean_value(field, raw)
        except ValueError as exc:
            errors[key] = str(exc)
    if errors:
        raise ValueError(errors)
    return cleaned


def _clean_value(field: Field, raw):
    if field.kind == "text":
        if not isinstance(raw, str):
            raise ValueError("Debe ser texto.")
        return raw.strip()
    if field.kind == "choice":
        valid = {value for value, _ in field.choices}
        if raw not in valid:
            raise ValueError(f"Opción no válida. Opciones: {', '.join(sorted(valid))}.")
        return raw
    if isinstance(raw, bool):
        raise ValueError("Debe ser un número.")
    try:
        number = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError("Debe ser un número.") from exc
    if field.kind == "integer" and number != number.to_integral_value():
        raise ValueError("Debe ser un número entero.")
    if field.min is not None and number < field.min:
        raise ValueError(f"Debe ser al menos {field.min}{field.unit and ' ' + field.unit}.")
    if field.max is not None and number > field.max:
        raise ValueError(f"Debe ser como máximo {field.max}{field.unit and ' ' + field.unit}.")
    # Se guarda en JSON: entero o texto decimal exacto.
    return int(number) if field.kind == "integer" else str(number)
