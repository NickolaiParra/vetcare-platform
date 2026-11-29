"""Pruebas de la ficha clínica por especie (T20, US_VET_01)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Owner, Pet, Species
from apps.clinical.models import ConsultationRecord

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
FORM = "/api/clinical/consultation-form/"
CONSULTATIONS = "/api/clinical/consultations/"


def make_user(role, email=None):
    return accounts.create_user(
        email=email or f"{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name=role.title(),
        roles=[role],
    )


def client_for(user):
    client = APIClient()
    tokens = accounts.login(email=user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def vet_user():
    return make_user(RoleName.VETERINARIAN)


@pytest.fixture
def vet(vet_user):
    return client_for(vet_user)


@pytest.fixture
def owner():
    return Owner.objects.create(
        national_id="1020304050", first_name="Laura", last_name="Gómez", phone="3001234567"
    )


def pet_of(owner, species_name, name="Paciente", **extra):
    species = Species.objects.get(species_name=species_name)
    return Pet.objects.create(owner=owner, species=species, name=name, **extra)


@pytest.fixture
def dog(owner):
    return pet_of(owner, "Perro", "Max", allergies="Pollo")


@pytest.fixture
def cat(owner):
    return pet_of(owner, "Gato", "Luna")


def open_consultation(client, pet, **data):
    body = {"pet": str(pet.id), "reason_for_visit": "Control general", **data}
    return client.post(CONSULTATIONS, body, format="json")


# --- Formulario por especie (FR_19, BR_10) --------------------------------------------


def test_formulario_del_perro(vet, dog):
    body = vet.get(FORM, {"pet": dog.id}).json()
    assert body["consultation_group"] == "DOG"
    keys = [field["key"] for field in body["species_fields"]]
    assert keys == [
        "body_condition_score",
        "hydration",
        "mucous_membranes",
        "capillary_refill_seconds",
    ]
    temperature = body["vital_signs"][0]
    assert temperature == {
        "key": "temperature",
        "unit": "°C",
        "normal_min": "37.50",
        "normal_max": "39.20",
    }


def test_el_gato_tiene_su_campo_propio(vet, cat):
    keys = [field["key"] for field in vet.get(FORM, {"pet": cat.id}).json()["species_fields"]]
    assert "retroviral_status" in keys


def test_los_exoticos_tienen_otros_campos(vet, owner):
    ave = pet_of(owner, "Ave", "Paco")
    body = vet.get(FORM, {"pet": ave.id}).json()
    assert body["consultation_group"] == "EXOTIC"
    keys = {field["key"] for field in body["species_fields"]}
    assert {"diet", "housing", "habitat_temperature"} <= keys
    assert "hydration" not in keys
    # El rango de temperatura del ave es distinto al del perro.
    assert body["vital_signs"][0]["normal_min"] == "40.00"


def test_el_reptil_no_tiene_rango_de_temperatura(vet, owner):
    reptil = pet_of(owner, "Reptil", "Iggy")
    temperature = vet.get(FORM, {"pet": reptil.id}).json()["vital_signs"][0]
    assert temperature["normal_min"] is None and temperature["normal_max"] is None


def test_formulario_sin_mascota_o_inexistente(vet):
    assert vet.get(FORM).status_code == 400
    assert vet.get(FORM, {"pet": "no-es-un-id"}).status_code == 404
    assert vet.get(FORM, {"pet": "00000000-0000-0000-0000-000000000000"}).status_code == 404


# --- Abrir la consulta (FR_20) --------------------------------------------------------


def test_el_veterinario_abre_la_consulta(vet, vet_user, cat):
    response = open_consultation(
        vet,
        cat,
        weight="4.20",
        temperature="38.5",
        heart_rate=180,
        respiratory_rate=25,
        diagnosis="Gastritis",
        treatment="Dieta blanda 3 días",
        evolution_notes="Nota interna",
        species_details={"hydration": "MILD", "retroviral_status": "NEGATIVE"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["version"] == 1
    assert body["previous_version"] is None
    assert body["is_latest"] is True
    assert body["veterinarian"]["id"] == str(vet_user.id)
    assert body["species_details"] == {"hydration": "MILD", "retroviral_status": "NEGATIVE"}
    assert body["out_of_range"] == {}
    assert [v["version"] for v in body["versions"]] == [1]


def test_signos_vitales_fuera_de_rango_se_guardan_y_se_marcan(vet, dog):
    response = open_consultation(vet, dog, temperature="40.5", heart_rate=50)
    assert response.status_code == 201
    assert response.json()["out_of_range"] == {"temperature": "HIGH", "heart_rate": "LOW"}


@pytest.mark.parametrize(
    ("field", "value"),
    [("temperature", "80"), ("heart_rate", 0), ("respiratory_rate", 1000), ("weight", "0")],
)
def test_valores_imposibles_se_rechazan(vet, dog, field, value):
    response = open_consultation(vet, dog, **{field: value})
    assert response.status_code == 400
    assert field in response.json()


def test_fecha_futura_se_rechaza(vet, dog):
    tomorrow = (timezone.now() + timedelta(days=1)).isoformat()
    response = open_consultation(vet, dog, consultation_date=tomorrow)
    assert response.status_code == 400
    assert "consultation_date" in response.json()


def test_motivo_de_consulta_obligatorio(vet, dog):
    response = vet.post(CONSULTATIONS, {"pet": str(dog.id)}, format="json")
    assert response.status_code == 400
    assert "reason_for_visit" in response.json()


@pytest.mark.parametrize(
    ("details", "bad_key"),
    [
        ({"diet": "Concentrado"}, "diet"),  # campo de exóticos en un perro
        ({"body_condition_score": 12}, "body_condition_score"),
        ({"body_condition_score": 4.5}, "body_condition_score"),
        ({"hydration": "MUCHA"}, "hydration"),
        ({"capillary_refill_seconds": "rápido"}, "capillary_refill_seconds"),
    ],
)
def test_campos_de_especie_invalidos(vet, dog, details, bad_key):
    response = open_consultation(vet, dog, species_details=details)
    assert response.status_code == 400
    assert bad_key in response.json()["species_details"]
    assert not ConsultationRecord.objects.exists()


def test_el_campo_de_exoticos_vale_en_un_exotico(vet, owner):
    conejo = pet_of(owner, "Conejo", "Bugs")
    response = open_consultation(
        vet, conejo, species_details={"diet": "Heno", "habitat_temperature": 21.5}
    )
    assert response.status_code == 201
    assert response.json()["species_details"] == {"diet": "Heno", "habitat_temperature": "21.5"}


@pytest.mark.parametrize("role", [RoleName.ASSISTANT, RoleName.RECEPTIONIST, RoleName.OWNER])
def test_solo_el_veterinario_abre_consultas(role, dog):
    response = open_consultation(client_for(make_user(role)), dog)
    assert response.status_code == 403


def test_sin_sesion_no_hay_acceso(dog):
    assert open_consultation(APIClient(), dog).status_code == 401


# --- Corrección con versiones (BR_11) -------------------------------------------------


@pytest.fixture
def consultation(vet, dog):
    return open_consultation(
        vet, dog, temperature="38.5", diagnosis="Otitis", treatment="Gotas"
    ).json()


def correct(client, record_id, **data):
    return client.post(f"{CONSULTATIONS}{record_id}/correct/", data, format="json")


def test_corregir_crea_una_version_nueva_y_conserva_la_anterior(vet, consultation):
    response = correct(vet, consultation["id"], diagnosis="Otitis externa")
    assert response.status_code == 201
    body = response.json()
    assert body["version"] == 2
    assert body["previous_version"] == consultation["id"]
    assert body["diagnosis"] == "Otitis externa"
    # Lo que no se envió se copia de la versión anterior.
    assert body["treatment"] == "Gotas"
    assert body["temperature"] == "38.50"
    assert [v["version"] for v in body["versions"]] == [1, 2]

    first = ConsultationRecord.objects.get(pk=consultation["id"])
    assert first.diagnosis == "Otitis"
    assert vet.get(f"{CONSULTATIONS}{first.id}/").json()["is_latest"] is False


def test_la_correccion_queda_firmada_por_quien_corrige(consultation):
    other = make_user(RoleName.VETERINARIAN, "otro-vet@vetcare.co")
    body = correct(client_for(other), consultation["id"], treatment="Gotas 7 días").json()
    assert body["veterinarian"]["id"] == str(other.id)


def test_solo_se_corrige_la_ultima_version(vet, consultation):
    correct(vet, consultation["id"], diagnosis="B")
    response = correct(vet, consultation["id"], diagnosis="C")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert ConsultationRecord.objects.count() == 2


def test_se_puede_corregir_varias_veces_en_cadena(vet, consultation):
    v2 = correct(vet, consultation["id"], diagnosis="B").json()
    v3 = correct(vet, v2["id"], diagnosis="C").json()
    assert v3["version"] == 3
    detail = vet.get(f"{CONSULTATIONS}{consultation['id']}/").json()
    assert [v["version"] for v in detail["versions"]] == [1, 2, 3]


def test_correccion_vacia(vet, consultation):
    assert correct(vet, consultation["id"]).status_code == 400


def test_la_correccion_valida_los_campos_de_la_especie(vet, consultation):
    response = correct(vet, consultation["id"], species_details={"retroviral_status": "NEGATIVE"})
    assert response.status_code == 400
    assert "retroviral_status" in response.json()["species_details"]


def test_el_asistente_no_corrige(consultation):
    assistant = client_for(make_user(RoleName.ASSISTANT))
    assert correct(assistant, consultation["id"], diagnosis="X").status_code == 403


@pytest.mark.parametrize("method", ["delete", "put", "patch"])
def test_no_se_edita_ni_se_borra(vet, consultation, method):
    response = getattr(vet, method)(
        f"{CONSULTATIONS}{consultation['id']}/", {"diagnosis": "X"}, format="json"
    )
    assert response.status_code in (403, 405)
    record = ConsultationRecord.objects.get(pk=consultation["id"])
    assert record.diagnosis == "Otitis"


# --- Ver la historia (FR_21) ----------------------------------------------------------


def test_el_asistente_ve_la_consulta_completa(consultation):
    assistant = client_for(make_user(RoleName.ASSISTANT))
    response = assistant.get(f"{CONSULTATIONS}{consultation['id']}/")
    assert response.status_code == 200
    assert response.json()["treatment"] == "Gotas"


@pytest.mark.parametrize("role", [RoleName.RECEPTIONIST, RoleName.OWNER, RoleName.ADMINISTRATOR])
def test_otros_roles_no_ven_datos_clinicos(role, consultation, dog):
    client = client_for(make_user(role))
    assert client.get(f"{CONSULTATIONS}{consultation['id']}/").status_code == 403
    assert client.get(f"/api/clinical/pets/{dog.id}/history/").status_code == 403
    assert client.get(FORM, {"pet": dog.id}).status_code == 403


# --- Historial del paciente (FR_24) ---------------------------------------------------


def test_historial_con_alergias_y_ultima_version_de_cada_consulta(vet, dog, consultation):
    correct(vet, consultation["id"], diagnosis="Otitis externa")
    open_consultation(vet, dog, reason_for_visit="Vacunación")
    body = vet.get(f"/api/clinical/pets/{dog.id}/history/").json()
    assert body["patient"]["allergies"] == "Pollo"
    assert body["patient"]["owner"]["phone"] == "3001234567"
    consultations = [(c["reason_for_visit"], c["version"]) for c in body["consultations"]]
    # La más reciente primero; la otitis aparece solo en su versión corregida.
    assert consultations == [("Vacunación", 1), ("Control general", 2)]


def test_historial_vacio(vet, cat):
    body = vet.get(f"/api/clinical/pets/{cat.id}/history/").json()
    assert body["consultations"] == []


def test_historial_de_otra_mascota_no_se_mezcla(vet, consultation, cat):
    assert vet.get(f"/api/clinical/pets/{cat.id}/history/").json()["consultations"] == []


def test_historial_de_mascota_inexistente(vet):
    url = "/api/clinical/pets/00000000-0000-0000-0000-000000000000/history/"
    assert vet.get(url).status_code == 404
