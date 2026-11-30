"""Lógica de negocio del módulo Clientes y pacientes. Las vistas llaman a estas funciones."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, QuerySet

from apps.accounts.models import User
from apps.accounts.services import BusinessRuleError

from .models import ContactChannel, Owner, Pet, Species

# --- Registro de propietarios (FR_16, BR_09) -------------------------------------------


def _check_contact_channel(channel: str, *, email: str, phone: str) -> None:
    """El canal preferido se usa para todos los mensajes automáticos (BR_09)."""
    if channel == ContactChannel.EMAIL and not email:
        raise BusinessRuleError("Para avisar por correo electrónico hace falta el correo.")
    if channel in (ContactChannel.SMS, ContactChannel.WHATSAPP) and not phone:
        raise BusinessRuleError("Para avisar por SMS o WhatsApp hace falta el teléfono.")


def _check_email_available(email: str) -> None:
    """Un correo identifica a una sola persona: no puede repetirse entre propietarios ni cuentas.

    Si se repitiera, la invitación al portal no sabría a qué ficha pertenece la cuenta.
    """
    other = Owner.objects.filter(email__iexact=email).first()
    if other is not None:
        raise BusinessRuleError(
            f"Ya hay un propietario con ese correo (cédula {other.national_id}). "
            "Búscalo en lugar de registrarlo de nuevo."
        )
    if User.objects.filter(email__iexact=email).exists():
        raise BusinessRuleError("Ese correo ya pertenece a una cuenta de VetCare. Usa otro correo.")


@transaction.atomic
def register_owner(
    *,
    national_id: str,
    first_name: str,
    last_name: str,
    email: str = "",
    phone: str = "",
    address: str = "",
    preferred_contact_channel: str = ContactChannel.EMAIL,
    pets: Iterable[dict] = (),
) -> Owner:
    """Registra un propietario con su canal preferido y, si vienen, sus mascotas (FR_16, BR_08).

    Todo se guarda junto: si una mascota no es válida, no queda registrado nada.
    """
    national_id = national_id.strip()
    email = User.objects.normalize_email(email.strip()).lower() if email else ""
    phone = phone.strip()
    if Owner.objects.filter(national_id=national_id).exists():
        raise BusinessRuleError("Ya hay un propietario registrado con esa cédula.")
    if email:
        _check_email_available(email)
    _check_contact_channel(preferred_contact_channel, email=email, phone=phone)

    owner = Owner.objects.create(
        national_id=national_id,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        email=email,
        phone=phone,
        address=address.strip(),
        preferred_contact_channel=preferred_contact_channel,
    )
    for pet in pets:
        add_pet(owner, **pet)
    return owner


# --- Mascotas (FR_18, BR_08) ------------------------------------------------------------


def add_pet(
    owner: Owner,
    *,
    species: Species,
    name: str,
    breed: str = "",
    date_of_birth: date | None = None,
    gender: str = "",
    current_weight: Decimal | None = None,
    allergies: str = "",
) -> Pet:
    """Vincula una mascota nueva a un propietario. Un propietario puede tener varias (BR_08)."""
    return Pet.objects.create(
        owner=owner,
        species=species,
        name=name.strip(),
        breed=breed.strip(),
        date_of_birth=date_of_birth,
        gender=gender,
        current_weight=current_weight,
        allergies=allergies.strip(),
    )


def owner_detail_queryset():
    """Propietarios con sus mascotas y la especie de cada una, en una sola consulta."""
    return Owner.objects.select_related("user").prefetch_related("pets__species")


# --- Búsqueda (FR_25, NFR_08) -----------------------------------------------------------


def search_owners(query: str = "") -> QuerySet[Owner]:
    """Propietarios que coinciden con el nombre, apellido, cédula o nombre de una mascota.

    Cada palabra debe aparecer en alguno de esos campos, así "laura gómez" encuentra a Laura
    Gómez y "laura max" a la dueña de Max. No importan las tildes ni las mayúsculas: "gomez"
    encuentra a Gómez. Sin texto devuelve todos los propietarios.

    Los ids se juntan con UNION para que PostgreSQL use los índices de trigramas en las dos
    tablas; con OR + EXISTS recorre toda la tabla ``owner``.
    """
    queryset = owner_detail_queryset()
    for term in query.split():
        by_owner = Owner.objects.filter(
            Q(first_name__search=term) | Q(last_name__search=term) | Q(national_id__search=term)
        )
        by_pet = Pet.objects.filter(name__search=term)
        matching_ids = by_owner.order_by().values("pk").union(by_pet.order_by().values("owner_id"))
        queryset = queryset.filter(pk__in=matching_ids)
    return queryset
