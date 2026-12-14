"""Datos de demostración (T13): llenan una base vacía con datos realistas para la demo.

Se usan con ``python manage.py seed_demo``. Las fechas son relativas a hoy, así la demo siempre
se ve al día: citas de la semana, consultas pasadas, lotes por vencer y pacientes internados.

Lo clínico y el inventario se crean con los servicios de cada módulo, así se cumplen las mismas
reglas que en la app (versiones de consultas, descuento de dosis, alertas de stock). Las citas se
crean directo en el modelo porque las pasadas no pasarían por el flujo de solicitud; igual
respetan la restricción de la base contra la doble reserva (BR_17).

Todo lo que crea se reconoce por las cédulas de ``OWNERS``, los proveedores de ``SUPPLIERS`` y
el prefijo ``DEMO-`` de las recepciones, y ``reset_demo_data`` borra solo eso.
"""

import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounts import services as accounts
from apps.accounts.models import RoleName, User
from apps.clients import services as clients
from apps.clients.models import Owner, Pet, PetStatus, Species
from apps.clinical import services as clinical
from apps.clinical.models import AuditLog, ConsultationRecord, Prescription, Vaccination
from apps.hospitalization import services as hospitalization
from apps.hospitalization.models import (
    Cage,
    CageStatus,
    HealthStatus,
    Hospitalization,
    RoundObservation,
    StatusChange,
)
from apps.inventory import services as inventory
from apps.inventory.models import (
    ConsumptionOrigin,
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    PurchaseReceipt,
    StockAlert,
    StockConsumption,
    Supplier,
    Vaccine,
)
from apps.inventory.services import InventoryService
from apps.scheduling.models import (
    Appointment,
    AppointmentStatus,
    Room,
    ServiceType,
    VeterinarianSchedule,
)
from apps.scheduling.services import slot_duration_for

# --- Personal ---------------------------------------------------------------------------

# (correo, nombre, apellido, roles). Si la cuenta ya existe se usa tal cual, sin tocar su
# contraseña ni sus roles.
STAFF = [
    ("admin@vetcare.local", "Andrea", "Morales", [RoleName.ADMINISTRATOR]),
    ("veterinario@vetcare.local", "Julián", "Restrepo", [RoleName.VETERINARIAN]),
    ("veterinaria2@vetcare.local", "Camila", "Ortiz", [RoleName.VETERINARIAN]),
    ("recepcion@vetcare.local", "Diana", "Suárez", [RoleName.RECEPTIONIST]),
    ("asistente@vetcare.local", "Mateo", "Rincón", [RoleName.ASSISTANT]),
]
PORTAL_EMAIL = "propietario@vetcare.local"

# --- Propietarios y mascotas ------------------------------------------------------------

# Cédula, nombre, apellido, correo, teléfono, dirección y mascotas:
# (nombre, especie, raza, nacimiento (años atrás), sexo, peso, alergias, estado).
OWNERS = [
    (
        "1010101001",
        "Laura",
        "Gómez",
        "laura.gomez@correo.co",
        "3001112233",
        "Calle 45 # 12-30, Bogotá",
        [
            ("Max", "Perro", "Labrador", 5, "Macho", "28.40", "Penicilina", PetStatus.ACTIVE),
            ("Luna", "Gato", "Criolla", 3, "Hembra", "4.10", "", PetStatus.ACTIVE),
        ],
    ),
    (
        "1010101002",
        "Andrés",
        "Pérez",
        "andres.perez@correo.co",
        "3012223344",
        "Carrera 7 # 80-15, Bogotá",
        [("Rocky", "Perro", "Bulldog francés", 2, "Macho", "11.20", "", PetStatus.ACTIVE)],
    ),
    (
        "1010101003",
        "Valentina",
        "Rodríguez",
        "valen.rodriguez@correo.co",
        "3023334455",
        "Calle 100 # 19-61, Bogotá",
        [
            ("Kiwi", "Ave", "Periquito australiano", 1, "Hembra", "0.04", "", PetStatus.ACTIVE),
            ("Coco", "Conejo", "Cabeza de león", 2, "Macho", "1.60", "", PetStatus.ACTIVE),
        ],
    ),
    (
        "1010101004",
        "Santiago",
        "Martínez",
        "santiago.martinez@correo.co",
        "3034445566",
        "Avenida Boyacá # 64-20, Bogotá",
        [("Thor", "Perro", "Pastor alemán", 7, "Macho", "34.80", "Pollo", PetStatus.ACTIVE)],
    ),
    (
        "1010101005",
        "Mariana",
        "López",
        "mariana.lopez@correo.co",
        "3045556677",
        "Calle 26 # 68-35, Bogotá",
        [
            ("Mía", "Gato", "Siamés", 6, "Hembra", "3.70", "", PetStatus.ACTIVE),
            ("Simba", "Gato", "Persa", 12, "Macho", "5.20", "", PetStatus.DECEASED),
        ],
    ),
    (
        "1010101006",
        "Felipe",
        "Castro",
        "felipe.castro@correo.co",
        "3056667788",
        "Carrera 15 # 93-47, Bogotá",
        [("Nala", "Perro", "Golden retriever", 4, "Hembra", "27.10", "", PetStatus.ACTIVE)],
    ),
    (
        "1010101007",
        "Daniela",
        "Herrera",
        "daniela.herrera@correo.co",
        "3067778899",
        "Calle 53 # 24-10, Bogotá",
        [("Pancho", "Reptil", "Tortuga morrocoy", 9, "Macho", "2.30", "", PetStatus.ACTIVE)],
    ),
    (
        "1010101008",
        "Sebastián",
        "Vargas",
        "sebastian.vargas@correo.co",
        "3078889900",
        "Transversal 60 # 115-58, Bogotá",
        [
            ("Toby", "Perro", "Beagle", 3, "Macho", "13.60", "", PetStatus.ACTIVE),
            ("Bolita", "Hámster", "Sirio", 1, "Hembra", "0.15", "", PetStatus.ACTIVE),
        ],
    ),
]
# Esta propietaria queda vinculada a la cuenta del portal.
PORTAL_OWNER_ID = "1010101001"

# --- Inventario -------------------------------------------------------------------------

SUPPLIERS = [
    ("Distribuciones VetPharma S.A.S.", "Carolina Ruiz", "ventas@vetpharma.co", "6014567890"),
    ("Insumos Médicos Andinos", "Jorge Patiño", "pedidos@insumosandinos.co", "6017654321"),
]

# (proveedor, nombre, tipo, sku, mínimo, datos de vacuna o None).
ITEMS = [
    (
        0,
        "Vacuna antirrábica",
        InventoryItemType.VACCINE,
        "VAC-RAB",
        10,
        {"revaccination_interval_days": 365, "target_disease": "Rabia"},
    ),
    (
        0,
        "Vacuna polivalente canina (DHPPi)",
        InventoryItemType.VACCINE,
        "VAC-DHP",
        10,
        {"revaccination_interval_days": 365, "target_disease": "Moquillo y parvovirus"},
    ),
    (
        0,
        "Vacuna triple felina",
        InventoryItemType.VACCINE,
        "VAC-TF",
        5,
        {"revaccination_interval_days": 365, "target_disease": "Panleucopenia y rinotraqueítis"},
    ),
    (0, "Amoxicilina 250 mg (tabletas)", InventoryItemType.MEDICINE, "MED-AMX", 30, None),
    (0, "Meloxicam 1.5 mg/ml (frasco)", InventoryItemType.MEDICINE, "MED-MLX", 5, None),
    (0, "Metronidazol 250 mg (tabletas)", InventoryItemType.MEDICINE, "MED-MTZ", 20, None),
    (1, "Jeringa desechable 3 ml", InventoryItemType.SUPPLY, "SUP-JER3", 50, None),
    (1, "Gasa estéril 10x10", InventoryItemType.SUPPLY, "SUP-GAS", 40, None),
    (1, "Venda elástica 5 cm", InventoryItemType.SUPPLY, "SUP-VEN", 15, None),
]

# (sku, lote, días hasta vencer, cantidad). Hay un lote por vencer (parvovirus), uno vencido
# (meloxicam) y un ítem con stock bajo que además vence pronto (metronidazol), para que se
# vean las alertas, incluidas las dos a la vez.
BATCHES = [
    ("VAC-RAB", "RAB-2026-11", 300, 40),
    ("VAC-DHP", "DHP-2026-09", 20, 12),
    ("VAC-DHP", "DHP-2026-12", 330, 30),
    ("VAC-TF", "TF-2026-10", 250, 20),
    ("MED-AMX", "AMX-0925", 400, 200),
    ("MED-MLX", "MLX-0724", -5, 3),
    ("MED-MLX", "MLX-1125", 500, 10),
    ("MED-MTZ", "MTZ-0826", 15, 8),
    ("SUP-JER3", "JER-4411", 900, 300),
    ("SUP-GAS", "GAS-2201", 700, 150),
    ("SUP-VEN", "VEN-1180", 800, 40),
]

ROOMS = [
    ("Consultorio 1", "Primer piso"),
    ("Consultorio 2", "Primer piso"),
    ("Sala de vacunación", "Segundo piso"),
]


@dataclass
class SeedResult:
    created: bool
    password: str | None = None
    counts: dict = field(default_factory=dict)


def demo_exists() -> bool:
    return Owner.objects.filter(national_id=PORTAL_OWNER_ID).exists()


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def _working_days(start: date, count: int, step: int = 1) -> list[date]:
    """``count`` días de lunes a sábado desde ``start`` (hacia adelante o atrás según ``step``)."""
    days, day = [], start
    while len(days) < count:
        if day.weekday() < 6:
            days.append(day)
        day += timedelta(days=step)
    return days


# --- Creación ---------------------------------------------------------------------------


@transaction.atomic
def seed_demo_data(password: str | None = None) -> SeedResult:
    """Crea los datos de demostración. Si ya están, no hace nada."""
    if demo_exists():
        return SeedResult(created=False)
    password = password or secrets.token_urlsafe(9)
    staff, used_password = _seed_staff(password)
    owners = _seed_owners(password)
    rooms = _seed_rooms()
    _seed_schedules([staff["veterinario@vetcare.local"], staff["veterinaria2@vetcare.local"]])
    items = _seed_inventory(staff["admin@vetcare.local"])
    pets = {pet.name: pet for owner in owners for pet in owner.pets.all()}
    _seed_clinical(pets, staff, items)
    _seed_appointments(owners, staff, rooms)
    _seed_hospitalizations(pets, staff)
    inventory.generate_expiration_alerts()
    return SeedResult(
        created=True,
        password=password if used_password else None,
        counts={
            "propietarios": len(owners),
            "mascotas": len(pets),
            "citas": Appointment.objects.filter(owner__in=owners).count(),
            "consultas": ConsultationRecord.objects.filter(pet__owner__in=owners).count(),
            "vacunas aplicadas": Vaccination.objects.filter(pet__owner__in=owners).count(),
            "ítems de inventario": len(items),
            "hospitalizados": Hospitalization.objects.filter(
                pet__owner__in=owners, discharge_date__isnull=True
            ).count(),
        },
    )


def _seed_staff(password: str) -> tuple[dict[str, User], bool]:
    """Cuentas del personal. Devuelve si alguna se creó con ``password``."""
    staff, created_any = {}, False
    for email, first, last, roles in STAFF:
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = accounts.create_user(
                email=email, password=password, first_name=first, last_name=last, roles=roles
            )
            created_any = True
        staff[email] = user
    return staff, created_any


def _seed_owners(password: str) -> list[Owner]:
    today = timezone.localdate()
    species = {s.species_name: s for s in Species.objects.all()}
    owners = []
    for national_id, first, last, email, phone, address, pets in OWNERS:
        owner = clients.register_owner(
            national_id=national_id,
            first_name=first,
            last_name=last,
            email=email,
            phone=phone,
            address=address,
        )
        for name, species_name, breed, years, gender, weight, allergies, status in pets:
            Pet.objects.create(
                owner=owner,
                species=species[species_name],
                name=name,
                breed=breed,
                date_of_birth=today.replace(year=today.year - years, day=1),
                gender=gender,
                current_weight=Decimal(weight),
                allergies=allergies,
                status=status,
            )
        owners.append(owner)

    # La propietaria del portal: se vincula a la cuenta existente si no tiene ficha, o se crea.
    portal_owner = next(o for o in owners if o.national_id == PORTAL_OWNER_ID)
    user = User.objects.filter(email__iexact=PORTAL_EMAIL).first()
    if user is None:
        user = accounts.create_user(
            email=PORTAL_EMAIL,
            password=password,
            first_name=portal_owner.first_name,
            last_name=portal_owner.last_name,
            roles=[RoleName.OWNER],
            terms_accepted_at=timezone.now(),
        )
    if not Owner.objects.filter(user=user).exists():
        portal_owner.user = user
        portal_owner.save(update_fields=["user"])
    return owners


def _seed_rooms() -> list[Room]:
    rooms = []
    for name, location in ROOMS:
        room, _ = Room.objects.get_or_create(room_number_name=name, defaults={"location": location})
        rooms.append(room)
    return rooms


def _seed_schedules(vets: list[User]) -> None:
    """Lunes a sábado, 8:00–12:00 y 14:00–18:00, solo para quien no tenga horario aún."""
    for vet in vets:
        if vet.schedules.exists():
            continue
        VeterinarianSchedule.objects.bulk_create(
            VeterinarianSchedule(
                veterinarian=vet, day_of_week=day, start_time=time(start), end_time=time(end)
            )
            for day in range(6)
            for start, end in ((8, 12), (14, 18))
        )


def _seed_inventory(admin: User) -> dict[str, InventoryItem]:
    suppliers = [
        inventory.create_supplier(name=name, contact_name=contact, email=email, phone=phone)
        for name, contact, email, phone in SUPPLIERS
    ]
    items = {}
    for supplier_index, name, item_type, sku, minimum, vaccine in ITEMS:
        data = {
            "name": name,
            "item_type": item_type,
            "sku": sku,
            "minimum_threshold": minimum,
            "supplier": suppliers[supplier_index],
        }
        if vaccine:
            data["vaccine"] = vaccine
        items[sku] = inventory.create_inventory_item(**data)

    today = timezone.localdate()
    for index, supplier in enumerate(suppliers):
        lines = [
            {
                "item": items[sku],
                "lot_number": lot,
                "expiration_date": today + timedelta(days=days),
                "quantity_received": quantity,
            }
            for sku, lot, days, quantity in BATCHES
            if items[sku].supplier_id == supplier.pk
        ]
        inventory.create_purchase_receipt(
            supplier=supplier,
            receipt_number=f"DEMO-{index + 1:03d}",
            received_by=admin,
            items=lines,
            notes="Compra inicial de la demo.",
        )
    return items


def _seed_clinical(pets: dict[str, Pet], staff: dict[str, User], items) -> None:
    """Consultas pasadas (una corregida, con versión 2), vacunas aplicadas y consumo de insumos."""
    vet = staff["veterinario@vetcare.local"]
    vet2 = staff["veterinaria2@vetcare.local"]
    now = timezone.now()
    consultations = [
        (
            "Max",
            vet,
            40,
            "Control anual y vacunación",
            "28.10",
            "38.6",
            92,
            24,
            "Paciente sano",
            "Continuar dieta actual. Refuerzo de vacunas al día.",
        ),
        (
            "Max",
            vet2,
            6,
            "Vómito y diarrea desde hace dos días",
            "27.60",
            "39.4",
            110,
            30,
            "Gastroenteritis aguda",
            "Metronidazol 250 mg cada 12 h por 5 días y dieta blanda.",
        ),
        (
            "Luna",
            vet,
            25,
            "Estornudos y secreción nasal",
            "4.10",
            "38.9",
            180,
            32,
            "Rinotraqueítis leve",
            "Nebulizaciones y control en una semana.",
        ),
        (
            "Rocky",
            vet2,
            15,
            "Dificultad respiratoria al hacer ejercicio",
            "11.40",
            "38.8",
            120,
            36,
            "Síndrome braquicefálico leve",
            "Evitar ejercicio intenso en horas de calor.",
        ),
        (
            "Thor",
            vet,
            3,
            "Cojera del miembro posterior izquierdo",
            "35.00",
            "38.5",
            85,
            20,
            "Displasia de cadera",
            "Meloxicam 0.1 mg/kg cada 24 h y control radiográfico.",
        ),
        (
            "Nala",
            vet2,
            10,
            "Prurito y pérdida de pelo en orejas",
            "27.00",
            "38.7",
            95,
            22,
            "Otitis externa",
            "Limpieza ótica diaria y gotas óticas por 7 días.",
        ),
        (
            "Kiwi",
            vet,
            20,
            "Plumas erizadas y poco apetito",
            "0.04",
            "41.5",
            300,
            60,
            "Deficiencia nutricional",
            "Cambiar a dieta de pellets y suplemento vitamínico.",
        ),
        (
            "Toby",
            vet,
            8,
            "Control de peso",
            "14.20",
            "38.4",
            100,
            22,
            "Sobrepeso leve",
            "Reducir ración en 10 % y caminatas diarias.",
        ),
    ]
    # Recetas: descuentan del inventario lo entregado. El meloxicam salta su lote vencido.
    prescriptions = {
        ("Max", 6): [
            {
                "item": items["MED-MTZ"],
                "quantity": 4,
                "dose": "1 tableta (250 mg)",
                "frequency": "Cada 12 horas",
                "duration": "5 días",
                "instructions": "Darla con comida.",
            }
        ],
        ("Thor", 3): [
            {
                "item": items["MED-MLX"],
                "quantity": 1,
                "dose": "0.1 mg/kg (2.3 ml)",
                "frequency": "Cada 24 horas",
                "duration": "10 días",
            }
        ],
    }
    records = {}
    for name, doctor, days_ago, reason, weight, temp, hr, rr, diagnosis, treatment in consultations:
        records[(name, days_ago)] = clinical.open_consultation(
            prescriptions=prescriptions.get((name, days_ago), ()),
            pet=pets[name],
            veterinarian=doctor,
            consultation_date=now - timedelta(days=days_ago, hours=2),
            reason_for_visit=reason,
            weight=Decimal(weight),
            temperature=Decimal(temp),
            heart_rate=hr,
            respiratory_rate=rr,
            diagnosis=diagnosis,
            treatment=treatment,
        )
    # Una corrección: la versión 1 queda intacta y la 2 la reemplaza en el historial (BR_11).
    clinical.correct_consultation(
        records[("Thor", 3)],
        veterinarian=vet,
        treatment="Meloxicam 0.1 mg/kg cada 24 h por 10 días, control radiográfico y fisioterapia.",
        evolution_notes="Se agrega fisioterapia tras revisar las radiografías.",
    )

    today = timezone.localdate()
    batch = {
        b.lot_number: b
        for b in InventoryBatch.objects.filter(lot_number__in=[b[1] for b in BATCHES])
    }
    vaccinations = [
        ("Max", "RAB-2026-11", 40),
        ("Max", "DHP-2026-12", 40),
        ("Rocky", "DHP-2026-12", 15),
        ("Luna", "TF-2026-10", 25),
        ("Nala", "RAB-2026-11", 10),
        ("Toby", "DHP-2026-09", 8),
    ]
    for name, lot, days_ago in vaccinations:
        clinical.register_vaccination(
            pet=pets[name],
            batch=batch[lot],
            administered_by=vet,
            administered_date=today - timedelta(days=days_ago),
            notes="Sin reacciones.",
        )

    assistant = staff["asistente@vetcare.local"]
    for sku, quantity, note in (
        ("SUP-JER3", 12, "Vacunaciones de la semana"),
        ("SUP-GAS", 8, "Curaciones de la semana"),
        ("SUP-VEN", 2, "Vendaje de Thor"),
    ):
        InventoryService.deduct(
            items[sku], quantity, ConsumptionOrigin.SUPPLY, assistant, reference=note
        )


def _seed_appointments(owners: list[Owner], staff: dict[str, User], rooms: list[Room]) -> None:
    """Citas de la semana en todos los estados, sin doble reserva de veterinario ni consultorio."""
    vets = [staff["veterinario@vetcare.local"], staff["veterinaria2@vetcare.local"]]
    pets = [pet for owner in owners for pet in owner.pets.filter(status=PetStatus.ACTIVE)]
    today = timezone.localdate()
    past = _working_days(today - timedelta(days=1), 3, step=-1)
    upcoming = _working_days(today + timedelta(days=1), 5)

    reasons = {
        ServiceType.GENERAL_CONSULTATION: "Revisión general",
        ServiceType.VACCINATION: "Refuerzo de vacunas",
        ServiceType.FOLLOW_UP: "Control después del tratamiento",
    }
    services = list(ServiceType)
    plan = []  # (día, hora, minuto, estado, con asignación)
    for i, day in enumerate(past):
        plan += [
            (day, 9, 0, AppointmentStatus.COMPLETED, True),
            (day, 10, 30, AppointmentStatus.COMPLETED if i else AppointmentStatus.NO_SHOW, True),
            (day, 15, 0, AppointmentStatus.CANCELLED, True),
        ]
    if today.weekday() < 6:
        # Hoy: citas confirmadas de la mañana para «Mi agenda» del veterinario.
        plan += [
            (today, 9, 0, AppointmentStatus.CONFIRMED, True),
            (today, 11, 0, AppointmentStatus.CONFIRMED, True),
            (today, 11, 30, AppointmentStatus.CONFIRMED, True),
        ]
    for i, day in enumerate(upcoming):
        plan += [
            (day, 8, 30, AppointmentStatus.CONFIRMED, True),
            (day, 10, 0, AppointmentStatus.CONFIRMED, True),
            (day, 14, 30, AppointmentStatus.PENDING, False),
        ]
        if i < 2:
            plan.append((day, 16, 0, AppointmentStatus.PENDING, False))

    appointments = []
    for index, (day, hour, minute, status, assigned) in enumerate(plan):
        pet = pets[index % len(pets)]
        service = services[index % len(services)]
        start = _at(day, hour, minute)
        appointments.append(
            Appointment(
                pet=pet,
                owner_id=pet.owner_id,
                veterinarian=vets[index % 2] if assigned else None,
                room=rooms[index % 2] if assigned else None,
                service_type=service,
                scheduled_start=start,
                scheduled_end=start + slot_duration_for(service),
                status=status,
                initial_reason=reasons[service],
            )
        )
    # Hoy: una cita confirmada por veterinario, si queda tiempo en la jornada.
    now = timezone.now()
    for index, vet in enumerate(vets):
        start = _at(today, 17, 0 + 30 * index)
        if start > now and today.weekday() < 6:
            pet = pets[-(index + 1)]
            appointments.append(
                Appointment(
                    pet=pet,
                    owner_id=pet.owner_id,
                    veterinarian=vet,
                    room=rooms[index],
                    service_type=ServiceType.GENERAL_CONSULTATION,
                    scheduled_start=start,
                    scheduled_end=start + slot_duration_for(ServiceType.GENERAL_CONSULTATION),
                    status=AppointmentStatus.CONFIRMED,
                    initial_reason="Revisión general",
                )
            )
    for appointment in appointments:
        appointment.save()


def _seed_hospitalizations(pets: dict[str, Pet], staff: dict[str, User]) -> None:
    """Tres pacientes internados, uno en cada estado, en jaulas libres de su sala, con sus
    rondas y cambios de estado (T33)."""
    vet = staff["veterinario@vetcare.local"]
    assistant = staff["asistente@vetcare.local"]
    now = timezone.now()
    # (mascota, sala, estado al ingresar, motivo, horas desde el ingreso,
    #  [(horas atrás, estado nuevo)], [(horas atrás, quién, nota de ronda)])
    stays = [
        (
            "Thor",
            "P-",
            HealthStatus.CRITICAL,
            "Dolor agudo de cadera, manejo del dolor",
            30,
            [(18, HealthStatus.UNDER_OBSERVATION)],
            [
                (26, assistant, "Dolor 7/10 al moverse. Se aplicó analgesia según indicación."),
                (19, vet, "Responde al meloxicam; dolor 4/10. Pasa a observación."),
                (6, assistant, "Caminó unos pasos con apoyo. Comió la mitad de la ración."),
            ],
        ),
        (
            "Max",
            "P-",
            HealthStatus.CRITICAL,
            "Gastroenteritis con deshidratación moderada",
            20,
            [],
            [
                (16, assistant, "Dos vómitos en la noche. Fluidos a goteo constante."),
                (4, vet, "Sigue deshidratado (TLLC 3 s). Se mantiene en crítico."),
            ],
        ),
        (
            "Luna",
            "G-",
            HealthStatus.UNDER_OBSERVATION,
            "Rinotraqueítis, nebulizaciones cada 8 horas",
            44,
            [(20, HealthStatus.STABLE)],
            [
                (36, assistant, "Nebulización de la mañana sin problemas. Secreción nasal leve."),
                (21, vet, "Respira mejor y ya come sola. Pasa a estable."),
                (8, assistant, "Nebulización hecha. Temperatura 38.4 °C."),
            ],
        ),
    ]
    for name, prefix, status, reason, hours_ago, changes, rounds in stays:
        cage = (
            Cage.objects.filter(cage_code__startswith=prefix, occupancy_status=CageStatus.FREE)
            .order_by("cage_code")
            .first()
        )
        if cage is None:
            continue
        stay = hospitalization.admit(
            pet=pets[name],
            cage=cage,
            initial_status=status,
            veterinarian=vet,
            admission_reason=reason,
            admission_date=now - timedelta(hours=hours_ago),
        )
        for changed_hours_ago, new_status in changes:
            change = hospitalization.change_status(stay, veterinarian=vet, new_status=new_status)
            StatusChange.objects.filter(pk=change.pk).update(
                changed_at=now - timedelta(hours=changed_hours_ago)
            )
        RoundObservation.objects.bulk_create(
            RoundObservation(
                hospitalization=stay,
                staff_user=user,
                notes=notes,
                observed_at=now - timedelta(hours=observed_hours_ago),
            )
            for observed_hours_ago, user, notes in rounds
        )


# --- Borrado ----------------------------------------------------------------------------


@transaction.atomic
def reset_demo_data() -> int:
    """Borra lo que creó ``seed_demo_data``: los propietarios de ``OWNERS`` con todo lo suyo y
    el inventario de ``SUPPLIERS``. No toca cuentas del personal, horarios, consultorios ni
    jaulas. Devuelve cuántos propietarios borró."""
    owners = Owner.objects.filter(national_id__in=[o[0] for o in OWNERS])
    pets = Pet.objects.filter(owner__in=owners)
    stays = Hospitalization.objects.filter(pet__in=pets)
    active_cages = list(stays.filter(discharge_date__isnull=True).values_list("cage_id", flat=True))
    RoundObservation.objects.filter(hospitalization__in=stays).delete()
    StatusChange.objects.filter(hospitalization__in=stays).delete()
    stays.delete()
    Cage.objects.filter(pk__in=active_cages).update(occupancy_status=CageStatus.FREE)

    Appointment.objects.filter(pet__in=pets).delete()
    Vaccination.objects.filter(pet__in=pets).delete()
    records = ConsultationRecord.objects.filter(pet__in=pets)
    AuditLog.objects.filter(consultation_record__in=records).delete()
    Prescription.objects.filter(consultation__in=records).delete()
    # Primero las versiones más nuevas: cada una protege a la que corrige.
    for record in records.order_by("-version"):
        record.delete()

    suppliers = Supplier.objects.filter(name__in=[s[0] for s in SUPPLIERS])
    items = InventoryItem.objects.filter(supplier__in=suppliers)
    StockConsumption.objects.filter(item__in=items).delete()
    StockAlert.objects.filter(item__in=items).delete()
    InventoryBatch.objects.filter(item__in=items).delete()
    PurchaseReceipt.objects.filter(supplier__in=suppliers).delete()
    Vaccine.objects.filter(item__in=items).delete()
    items.delete()
    suppliers.delete()

    count = owners.count()
    pets.delete()
    owners.delete()
    return count
