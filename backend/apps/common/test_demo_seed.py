"""Pruebas del comando de datos de demostración (T13)."""

from io import StringIO

import pytest
from django.core.management import call_command

from apps.accounts import services as accounts
from apps.accounts.models import RoleName, User
from apps.clients.models import Owner, Pet
from apps.clinical.models import ConsultationRecord, Vaccination
from apps.hospitalization.models import Cage, CageStatus, Hospitalization
from apps.inventory.models import InventoryBatch, StockAlert, StockAlertType
from apps.scheduling.models import Appointment, AppointmentStatus

pytestmark = pytest.mark.django_db


def seed(*args):
    out = StringIO()
    call_command("seed_demo", *args, stdout=out)
    return out.getvalue()


def test_crea_datos_de_cada_modulo():
    output = seed("--password", "Demo-clave-123")

    assert "Datos de demostración creados" in output
    assert Owner.objects.count() == 8
    assert Pet.objects.count() == 12
    assert {a.status for a in Appointment.objects.all()} == set(AppointmentStatus.values)
    assert ConsultationRecord.objects.filter(version=2).count() == 1
    assert Vaccination.objects.count() == 6
    assert Hospitalization.objects.filter(discharge_date__isnull=True).count() == 3
    assert Cage.objects.filter(occupancy_status=CageStatus.OCCUPIED).count() == 3
    alerts = set(StockAlert.objects.values_list("alert_type", flat=True))
    assert {StockAlertType.LOW_STOCK, StockAlertType.EXPIRATION} <= alerts
    # Un ítem con las dos alertas a la vez: stock bajo y un lote por vencer.
    both = StockAlert.objects.filter(item__sku="MED-MTZ", resolved_at__isnull=True)
    assert set(both.values_list("alert_type", flat=True)) == set(StockAlertType.values)


def test_las_cuentas_nuevas_usan_la_contrasena_y_el_portal_ve_su_ficha():
    seed("--password", "Demo-clave-123")

    for email in ("admin@vetcare.local", "asistente@vetcare.local", "propietario@vetcare.local"):
        assert User.objects.get(email=email).check_password("Demo-clave-123")
    portal = User.objects.get(email="propietario@vetcare.local")
    assert portal.owner_profile.pets.count() == 2


def test_no_cambia_cuentas_que_ya_existen():
    vet = accounts.create_user(
        email="veterinario@vetcare.local",
        password="Mi-clave-propia-1",
        first_name="Ya",
        last_name="Existía",
        roles=[RoleName.VETERINARIAN],
    )

    seed("--password", "Demo-clave-123")

    vet.refresh_from_db()
    assert vet.check_password("Mi-clave-propia-1")
    assert vet.first_name == "Ya"


def test_correrlo_dos_veces_no_duplica():
    seed("--password", "Demo-clave-123")

    output = seed()

    assert "ya existen" in output
    assert Owner.objects.count() == 8
    assert InventoryBatch.objects.count() == 11


def test_reset_borra_solo_lo_de_la_demo_y_lo_vuelve_a_crear():
    seed("--password", "Demo-clave-123")
    Owner.objects.create(national_id="999", first_name="Otra", last_name="Persona")

    seed("--reset")

    assert Owner.objects.filter(national_id="999").exists()
    assert Owner.objects.count() == 9
    assert Hospitalization.objects.filter(discharge_date__isnull=True).count() == 3
    assert Cage.objects.filter(occupancy_status=CageStatus.OCCUPIED).count() == 3
