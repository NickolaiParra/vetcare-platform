# ruff: noqa: F811
"""Pruebas de rondas y cambios de estado (T33, FR_45, FR_46, BR_24)."""

import pytest

from apps.accounts.models import RoleName
from apps.hospitalization.models import HealthStatus, RoundObservation, StatusChange

from .test_admission import (  # noqa: F401  (fixtures)
    CAGES,
    STAYS,
    admit,
    assistant,
    cage,
    client_for,
    make_user,
    owner,
    pet,
    vet,
    vet_user,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def stay(vet, pet, cage):
    return admit(vet, pet, cage, HealthStatus.CRITICAL).json()


def test_el_veterinario_cambia_el_estado_y_queda_en_la_bitacora(vet, vet_user, stay):
    response = vet.post(f"{STAYS}{stay['id']}/status/", {"new_status": "STABLE"})

    assert response.status_code == 200, response.json()
    assert response.json()["current_status"] == "STABLE"
    change = StatusChange.objects.filter(hospitalization_id=stay["id"]).order_by("-changed_at")[0]
    assert (change.previous_status, change.new_status) == ("CRITICAL", "STABLE")
    assert change.changed_by == vet_user
    # El mapa toma el color del estado nuevo.
    [occupied] = [c for c in vet.get(CAGES).json() if c["hospitalization"]]
    assert occupied["hospitalization"]["current_status"] == "STABLE"


def test_el_mismo_estado_o_uno_invalido_se_rechazan(vet, stay):
    same = vet.post(f"{STAYS}{stay['id']}/status/", {"new_status": "CRITICAL"})
    assert same.status_code == 400
    assert same.json()["code"] == "business_rule"
    assert vet.post(f"{STAYS}{stay['id']}/status/", {"new_status": "MUERTO"}).status_code == 400


def test_el_asistente_anota_rondas_pero_no_cambia_el_estado(assistant, stay):
    response = assistant.post(f"{STAYS}{stay['id']}/rounds/", {"notes": "  Comió bien.  "})

    assert response.status_code == 201, response.json()
    assert response.json()["kind"] == "ROUND"
    assert response.json()["notes"] == "Comió bien."
    assert response.json()["by"] == "Nombre Apellido"
    assert RoundObservation.objects.filter(hospitalization_id=stay["id"]).count() == 1
    denied = assistant.post(f"{STAYS}{stay['id']}/status/", {"new_status": "STABLE"})
    assert denied.status_code == 403


def test_la_ronda_necesita_texto(vet, stay):
    assert vet.post(f"{STAYS}{stay['id']}/rounds/", {"notes": "   "}).status_code == 400


def test_linea_de_tiempo_mezcla_rondas_y_estados(vet, stay):
    vet.post(f"{STAYS}{stay['id']}/rounds/", {"notes": "Sigue con fiebre."})
    vet.post(f"{STAYS}{stay['id']}/status/", {"new_status": "UNDER_OBSERVATION"})

    events = vet.get(f"{STAYS}{stay['id']}/timeline/").json()

    assert [(e["kind"], e["new_status"]) for e in events] == [
        ("STATUS", "UNDER_OBSERVATION"),
        ("ROUND", None),
        ("STATUS", "CRITICAL"),
    ]
    assert events[0]["previous_status"] == "CRITICAL"
    assert events[2]["previous_status"] is None


def test_despues_del_alta_no_hay_rondas_ni_cambios(vet, stay):
    vet.post(f"{STAYS}{stay['id']}/discharge/", {"discharge_summary": "Recuperado."})

    assert vet.post(f"{STAYS}{stay['id']}/rounds/", {"notes": "x"}).status_code == 400
    assert vet.post(f"{STAYS}{stay['id']}/status/", {"new_status": "STABLE"}).status_code == 400
    # La línea de tiempo se sigue consultando.
    assert vet.get(f"{STAYS}{stay['id']}/timeline/").status_code == 200


@pytest.mark.parametrize("role", [RoleName.RECEPTIONIST, RoleName.OWNER])
def test_otros_roles_no_ven_ni_anotan(role, stay):
    client = client_for(make_user(role))
    assert client.get(f"{STAYS}{stay['id']}/timeline/").status_code == 403
    assert client.post(f"{STAYS}{stay['id']}/rounds/", {"notes": "x"}).status_code == 403
