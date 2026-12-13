"""Pruebas del ingreso y alta hospitalaria (T32, US_VET_05, FR_42–FR_47, BR_23, BR_24, BR_26)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import Owner, Pet, PetStatus, Species
from apps.hospitalization.models import (
    Cage,
    CageStatus,
    HealthStatus,
    Hospitalization,
    StatusChange,
)

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
CAGES = "/api/hospitalization/cages/"
STAYS = "/api/hospitalization/hospitalizations/"


def make_user(role):
    return accounts.create_user(
        email=f"{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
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
def assistant():
    return client_for(make_user(RoleName.ASSISTANT))


@pytest.fixture
def owner():
    return Owner.objects.create(
        national_id="1020304050", first_name="Laura", last_name="Gómez", phone="3001234567"
    )


@pytest.fixture
def pet(owner):
    return Pet.objects.create(
        owner=owner, species=Species.objects.get(species_name="Perro"), name="Max"
    )


@pytest.fixture
def other_pet(owner):
    return Pet.objects.create(
        owner=owner, species=Species.objects.get(species_name="Gato"), name="Luna"
    )


@pytest.fixture
def cage():
    return Cage.objects.get(cage_code="P-01")


def admit(client, pet, cage, status=HealthStatus.CRITICAL, **extra):
    body = {
        "pet": str(pet.pk),
        "cage": cage.pk,
        "initial_status": status,
        "admission_reason": "Gastroenteritis",
        **extra,
    }
    return client.post(STAYS, body, format="json")


def test_seed_creates_ten_free_cages():
    assert Cage.objects.filter(occupancy_status=CageStatus.FREE).count() == 10


def test_admission_occupies_cage_and_logs_initial_status(vet, vet_user, pet, cage):
    response = admit(vet, pet, cage, HealthStatus.STABLE)

    assert response.status_code == 201, response.data
    assert response.data["current_status"] == HealthStatus.STABLE
    assert response.data["cage"] == "P-01"
    assert response.data["is_active"] is True
    cage.refresh_from_db()
    assert cage.occupancy_status == CageStatus.OCCUPIED
    change = StatusChange.objects.get(hospitalization_id=response.data["id"])
    assert change.previous_status == ""
    assert change.new_status == HealthStatus.STABLE
    assert change.changed_by == vet_user


def test_map_shows_patient_and_status(vet, assistant, pet, cage):
    admit(vet, pet, cage, HealthStatus.CRITICAL)

    response = assistant.get(CAGES)

    assert response.status_code == 200
    cages = {c["cage_code"]: c for c in response.data}
    assert len(cages) == 10
    assert cages["P-01"]["occupancy_status"] == CageStatus.OCCUPIED
    assert cages["P-01"]["hospitalization"]["pet"]["name"] == "Max"
    assert cages["P-01"]["hospitalization"]["current_status"] == HealthStatus.CRITICAL
    assert cages["P-02"]["hospitalization"] is None


def test_map_uses_fixed_number_of_queries(vet, pet, other_pet, django_assert_max_num_queries):
    admit(vet, pet, Cage.objects.get(cage_code="P-01"))
    admit(vet, other_pet, Cage.objects.get(cage_code="G-01"))
    from apps.hospitalization import services
    from apps.hospitalization.serializers import CageMapSerializer

    with django_assert_max_num_queries(2):
        CageMapSerializer(services.occupancy_map(), many=True).data  # noqa: B018


def test_cannot_admit_to_occupied_cage(vet, pet, other_pet, cage):
    admit(vet, pet, cage)

    response = admit(vet, other_pet, cage)

    assert response.status_code == 400
    assert response.data["code"] == "business_rule"
    assert Hospitalization.objects.filter(cage=cage).count() == 1


def test_cannot_admit_to_out_of_service_cage(vet, pet, cage):
    Cage.objects.filter(pk=cage.pk).update(occupancy_status=CageStatus.OUT_OF_SERVICE)

    response = admit(vet, pet, cage)

    assert response.status_code == 400
    assert "fuera de servicio" in response.data["detail"]


def test_cannot_admit_pet_already_hospitalized(vet, pet):
    admit(vet, pet, Cage.objects.get(cage_code="P-01"))

    response = admit(vet, pet, Cage.objects.get(cage_code="P-02"))

    assert response.status_code == 400
    assert "ya está hospitalizada" in response.data["detail"]
    assert Cage.objects.get(cage_code="P-02").occupancy_status == CageStatus.FREE


def test_cannot_admit_inactive_pet(vet, pet, cage):
    Pet.objects.filter(pk=pet.pk).update(status=PetStatus.DECEASED)

    response = admit(vet, pet, cage)

    assert response.status_code == 400
    assert Hospitalization.objects.count() == 0


def test_admission_requires_status_and_reason(vet, pet, cage):
    response = vet.post(STAYS, {"pet": str(pet.pk), "cage": cage.pk}, format="json")

    assert response.status_code == 400
    assert "initial_status" in response.data
    assert "admission_reason" in response.data


def test_admission_date_cannot_be_future(vet, pet, cage):
    future = (timezone.now() + timedelta(days=1)).isoformat()

    response = admit(vet, pet, cage, admission_date=future)

    assert response.status_code == 400
    assert "admission_date" in response.data


def test_assistant_sees_but_cannot_admit_or_discharge(vet, assistant, pet, other_pet, cage):
    stay_id = admit(vet, pet, cage).data["id"]

    assert admit(assistant, other_pet, Cage.objects.get(cage_code="P-02")).status_code == 403
    response = assistant.post(
        f"{STAYS}{stay_id}/discharge/", {"discharge_summary": "Bien"}, format="json"
    )
    assert response.status_code == 403
    assert assistant.get(f"{STAYS}{stay_id}/").status_code == 200


def test_receptionist_cannot_see_map():
    receptionist = client_for(make_user(RoleName.RECEPTIONIST))

    assert receptionist.get(CAGES).status_code == 403
    assert receptionist.get(STAYS).status_code == 403


def test_discharge_frees_cage_and_stores_summary(vet, pet, cage):
    stay_id = admit(vet, pet, cage).data["id"]

    response = vet.post(
        f"{STAYS}{stay_id}/discharge/",
        {"discharge_summary": "  Recuperado, dieta blanda por 3 días.  "},
        format="json",
    )

    assert response.status_code == 200, response.data
    assert response.data["is_active"] is False
    assert response.data["discharge_summary"] == "Recuperado, dieta blanda por 3 días."
    assert response.data["discharge_date"] is not None
    cage.refresh_from_db()
    assert cage.occupancy_status == CageStatus.FREE
    # La jaula liberada acepta un nuevo ingreso, y la mascota puede volver a internarse.
    assert admit(vet, pet, cage).status_code == 201


def test_discharge_requires_summary(vet, pet, cage):
    stay_id = admit(vet, pet, cage).data["id"]

    response = vet.post(f"{STAYS}{stay_id}/discharge/", {"discharge_summary": "  "}, format="json")

    assert response.status_code == 400
    cage.refresh_from_db()
    assert cage.occupancy_status == CageStatus.OCCUPIED


def test_discharge_twice_is_rejected(vet, pet, cage):
    stay_id = admit(vet, pet, cage).data["id"]
    url = f"{STAYS}{stay_id}/discharge/"
    vet.post(url, {"discharge_summary": "Alta"}, format="json")

    response = vet.post(url, {"discharge_summary": "Otra vez"}, format="json")

    assert response.status_code == 400
    assert "ya fue dada de alta" in response.data["detail"]


def test_discharge_before_admission_is_rejected(vet, pet, cage):
    stay_id = admit(vet, pet, cage).data["id"]
    before = (timezone.now() - timedelta(days=2)).isoformat()

    response = vet.post(
        f"{STAYS}{stay_id}/discharge/",
        {"discharge_summary": "Alta", "discharge_date": before},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["code"] == "business_rule"


def test_list_filters_active(vet, pet, other_pet):
    first = admit(vet, pet, Cage.objects.get(cage_code="P-01")).data["id"]
    admit(vet, other_pet, Cage.objects.get(cage_code="P-02"))
    vet.post(f"{STAYS}{first}/discharge/", {"discharge_summary": "Alta"}, format="json")

    active = vet.get(STAYS, {"active": "true"}).data["results"]
    finished = vet.get(STAYS, {"active": "false"}).data["results"]

    assert [s["pet"]["name"] for s in active] == ["Luna"]
    assert [s["pet"]["name"] for s in finished] == ["Max"]
    assert len(vet.get(STAYS, {"pet": str(pet.pk)}).data["results"]) == 1
