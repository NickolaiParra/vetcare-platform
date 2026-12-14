# ruff: noqa: F811
"""Pruebas de las prescripciones con descuento de inventario (T40, US_VET_04, FR_28, FR_29,
BR_15) y del consumo manual de insumos."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import RoleName
from apps.clients.models import Pet
from apps.clinical.models import ConsultationRecord, Prescription
from apps.inventory.models import (
    ConsumptionOrigin,
    InventoryBatch,
    InventoryItem,
    InventoryItemType,
    StockAlert,
    StockAlertType,
    StockConsumption,
)

from .test_vaccinations import (  # noqa: F401  (fixtures)
    client_for,
    make_user,
    pet,
    receipt,
    supplier,
    vet,
    vet_user,
)

pytestmark = pytest.mark.django_db

CONSULTATIONS = "/api/clinical/consultations/"
STOCK = "/api/inventory/stock/"
CONSUMPTIONS = "/api/inventory/consumptions/"


def item_of(supplier, name, item_type=InventoryItemType.MEDICINE, threshold=0, active=True):
    return InventoryItem.objects.create(
        name=name,
        item_type=item_type,
        supplier=supplier,
        minimum_threshold=threshold,
        is_active=active,
    )


def lot(item, receipt, number, days_to_expire, quantity):
    return InventoryBatch.objects.create(
        item=item,
        purchase_receipt=receipt,
        lot_number=number,
        expiration_date=timezone.localdate() + timedelta(days=days_to_expire),
        quantity_received=quantity,
        quantity_remaining=quantity,
    )


def line(item, quantity=2, **extra):
    return {
        "item": str(item.pk),
        "quantity": quantity,
        "dose": "1 tableta",
        "frequency": "Cada 12 horas",
        "duration": "5 días",
        **extra,
    }


def open_with(client, pet, *lines):
    return client.post(
        CONSULTATIONS,
        {"pet": str(pet.pk), "reason_for_visit": "Vómito", "prescriptions": list(lines)},
        format="json",
    )


@pytest.fixture
def amoxicilina(supplier, receipt):
    item = item_of(supplier, "Amoxicilina 250 mg", threshold=5)
    lot(item, receipt, "AMX-VENCIDO", -1, 10)
    lot(item, receipt, "AMX-PRONTO", 20, 3)
    lot(item, receipt, "AMX-LUEGO", 200, 10)
    return item


def remaining(item):
    return dict(item.batches.values_list("lot_number", "quantity_remaining"))


# --- Receta en la consulta -----------------------------------------------------------------


def test_la_receta_descuenta_por_vencimiento_sin_vencidos(vet, vet_user, pet, amoxicilina):
    response = open_with(vet, pet, line(amoxicilina, quantity=5, instructions="Con comida"))

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["prescriptions"] == [
        {
            "id": body["prescriptions"][0]["id"],
            "item": str(amoxicilina.pk),
            "medicine": "Amoxicilina 250 mg",
            "quantity": 5,
            "dose": "1 tableta",
            "frequency": "Cada 12 horas",
            "duration": "5 días",
            "instructions": "Con comida",
        }
    ]
    assert remaining(amoxicilina) == {"AMX-VENCIDO": 10, "AMX-PRONTO": 0, "AMX-LUEGO": 8}
    consumptions = StockConsumption.objects.filter(item=amoxicilina)
    assert {c.origin for c in consumptions} == {ConsumptionOrigin.PRESCRIPTION}
    assert {c.consumed_by for c in consumptions} == {vet_user}
    assert {c.reference for c in consumptions} == {f"Consulta {body['id']}"}


def test_si_un_medicamento_no_alcanza_no_se_guarda_nada(vet, pet, supplier, receipt, amoxicilina):
    meloxicam = item_of(supplier, "Meloxicam")
    lot(meloxicam, receipt, "MLX-1", 100, 2)

    response = open_with(vet, pet, line(amoxicilina, 3), line(meloxicam, 5))

    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert "Meloxicam" in response.json()["detail"]
    assert "disponible 2" in response.json()["detail"]
    # Ni la consulta, ni la receta, ni el descuento del primer medicamento.
    assert not ConsultationRecord.objects.exists()
    assert not Prescription.objects.exists()
    assert remaining(amoxicilina)["AMX-PRONTO"] == 3
    assert not StockConsumption.objects.exists()


def test_las_unidades_vencidas_no_alcanzan_para_recetar(vet, pet, amoxicilina):
    # 13 usables (3 + 10); las 10 vencidas no cuentan.
    response = open_with(vet, pet, line(amoxicilina, 14))
    assert response.status_code == 400
    assert "disponible 13" in response.json()["detail"]


@pytest.mark.parametrize(
    "case",
    ["vacuna", "insumo", "inactivo", "repetido", "cantidad"],
)
def test_validaciones_de_la_receta(case, vet, pet, supplier, receipt, amoxicilina):
    lines = {
        "vacuna": [line(item_of(supplier, "Antirrábica", InventoryItemType.VACCINE))],
        "insumo": [line(item_of(supplier, "Gasa", InventoryItemType.SUPPLY))],
        "inactivo": [line(item_of(supplier, "Viejo", active=False))],
        "repetido": [line(amoxicilina, 1), line(amoxicilina, 1)],
        "cantidad": [line(amoxicilina, 0)],
    }[case]
    response = open_with(vet, pet, *lines)
    assert response.status_code == 400
    assert "prescriptions" in response.json()
    assert not ConsultationRecord.objects.exists()


def test_la_receta_baja_el_stock_y_abre_la_alerta(vet, pet, amoxicilina):
    open_with(vet, pet, line(amoxicilina, 10))
    assert StockAlert.objects.filter(
        item=amoxicilina, alert_type=StockAlertType.LOW_STOCK, resolved_at__isnull=True
    ).exists()


def test_la_correccion_hereda_la_receta_y_no_la_cambia(vet, pet, amoxicilina):
    created = open_with(vet, pet, line(amoxicilina, 2)).json()

    response = vet.post(
        f"{CONSULTATIONS}{created['id']}/correct/",
        {"diagnosis": "Gastritis", "prescriptions": [line(amoxicilina, 9)]},
        format="json",
    )

    assert response.status_code == 201
    corrected = response.json()
    assert corrected["version"] == 2
    assert [p["quantity"] for p in corrected["prescriptions"]] == [2]
    assert Prescription.objects.count() == 1
    assert remaining(amoxicilina)["AMX-PRONTO"] == 1
    # En el historial aparece la versión 2 con la receta de la consulta.
    history = vet.get(f"/api/clinical/pets/{pet.pk}/history/").json()
    assert [c["version"] for c in history["consultations"]] == [2]
    assert [p["medicine"] for p in history["consultations"][0]["prescriptions"]] == [
        "Amoxicilina 250 mg"
    ]


def test_el_propietario_ve_la_receta_en_su_portal(vet, pet, amoxicilina):
    from apps.accounts import services as accounts

    open_with(vet, pet, line(amoxicilina, 2))
    owner = accounts.register_owner(
        email="laura@vetcare.co",
        password="Clave-segura-123",
        first_name="Laura",
        last_name="Gómez",
        national_id="1099",
        accept_terms=True,
    )
    Pet.objects.filter(pk=pet.pk).update(owner=owner.user.owner_profile)

    body = client_for(owner.user).get(f"/api/clinical/my-pets/{pet.pk}/summary/").json()

    [prescription] = body["consultations"][0]["prescriptions"]
    assert prescription["medicine"] == "Amoxicilina 250 mg"
    assert prescription["dose"] == "1 tableta"


def test_el_asistente_no_receta(pet, amoxicilina):
    assistant = client_for(make_user(RoleName.ASSISTANT))
    assert open_with(assistant, pet, line(amoxicilina, 1)).status_code == 403


# --- Stock para recetar y consumo manual ------------------------------------------------------


def test_stock_muestra_solo_unidades_usables(vet, supplier, receipt, amoxicilina):
    gasa = item_of(supplier, "Gasa", InventoryItemType.SUPPLY)
    lot(gasa, receipt, "GAS-1", 300, 40)
    item_of(supplier, "Antirrábica", InventoryItemType.VACCINE)

    medicines = vet.get(STOCK, {"item_type": "MEDICINE"}).json()
    both = vet.get(STOCK).json()

    assert [(i["name"], i["available"]) for i in medicines] == [("Amoxicilina 250 mg", 13)]
    assert [i["name"] for i in both] == ["Amoxicilina 250 mg", "Gasa"]


@pytest.mark.parametrize("role", [RoleName.VETERINARIAN, RoleName.ASSISTANT])
def test_veterinario_y_asistente_registran_consumo(role, supplier, receipt):
    user = make_user(role, email="consumo@vetcare.co")
    client = client_for(user)
    gasa = item_of(supplier, "Gasa", InventoryItemType.SUPPLY)
    lot(gasa, receipt, "GAS-VIEJO", -3, 5)
    lot(gasa, receipt, "GAS-1", 30, 2)
    lot(gasa, receipt, "GAS-2", 90, 10)

    response = client.post(
        CONSUMPTIONS, {"item": str(gasa.pk), "quantity": 4, "notes": "Curación de Max"}
    )

    assert response.status_code == 201, response.json()
    assert sorted((r["lot_number"], r["quantity"]) for r in response.json()) == [
        ("GAS-1", 2),
        ("GAS-2", 2),
    ]
    assert remaining(gasa) == {"GAS-VIEJO": 5, "GAS-1": 0, "GAS-2": 8}
    listed = client.get(CONSUMPTIONS).json()
    assert {r["notes"] for r in listed} == {"Curación de Max"}
    assert {r["consumed_by"] for r in listed} == {"Nombre Apellido"}


def test_consumo_manual_rechaza_vacunas_y_falta_de_stock(vet, supplier, receipt):
    vacuna = item_of(supplier, "Antirrábica", InventoryItemType.VACCINE)
    lot(vacuna, receipt, "RAB-1", 100, 10)
    gasa = item_of(supplier, "Gasa", InventoryItemType.SUPPLY)
    lot(gasa, receipt, "GAS-1", 100, 1)

    assert vet.post(CONSUMPTIONS, {"item": str(vacuna.pk), "quantity": 1}).status_code == 400
    response = vet.post(CONSUMPTIONS, {"item": str(gasa.pk), "quantity": 2})
    assert response.status_code == 400
    assert "disponible 1" in response.json()["detail"]


@pytest.mark.parametrize("role", [RoleName.RECEPTIONIST, RoleName.OWNER])
def test_otros_roles_no_usan_stock_ni_consumos(role):
    client = client_for(make_user(role))
    assert client.get(STOCK).status_code == 403
    assert client.get(CONSUMPTIONS).status_code == 403
