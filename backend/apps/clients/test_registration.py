"""Pruebas del registro de propietarios y mascotas (T18, US_RECEPTIONIST_01)."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients.models import ContactChannel, Owner, Pet, Species

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
OWNERS = "/api/clients/owners/"
SPECIES = "/api/clients/species/"


def client_for(*roles):
    user = accounts.create_user(
        email=f"{'-'.join(roles).lower()}@vetcare.co",
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
        roles=roles,
    )
    client = APIClient()
    tokens = accounts.login(email=user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def api():
    return client_for(RoleName.RECEPTIONIST)


@pytest.fixture
def perro():
    return Species.objects.get(species_name="Perro")


@pytest.fixture
def gato():
    return Species.objects.get(species_name="Gato")


def new_owner(**overrides):
    data = {
        "national_id": "1020304050",
        "first_name": "Laura",
        "last_name": "Gómez",
        "email": "laura@correo.co",
        "phone": "3001234567",
        "address": "Calle 45 # 10-20",
        "preferred_contact_channel": ContactChannel.WHATSAPP,
    }
    return {**data, **overrides}


# --- Quién puede registrar ------------------------------------------------------------


def test_administrador_tambien_puede_registrar():
    response = client_for(RoleName.ADMINISTRATOR).post(OWNERS, new_owner(), format="json")
    assert response.status_code == 201


@pytest.mark.parametrize("role", [RoleName.VETERINARIAN, RoleName.ASSISTANT, RoleName.OWNER])
def test_otros_roles_no_pueden_registrar(role):
    response = client_for(role).post(OWNERS, new_owner(), format="json")
    assert response.status_code == 403
    assert not Owner.objects.exists()


def test_sin_sesion_no_hay_acceso():
    assert APIClient().post(OWNERS, new_owner(), format="json").status_code == 401


# --- Registro del propietario (FR_16, BR_09) -----------------------------------------


def test_registrar_propietario_con_canal_preferido(api):
    response = api.post(OWNERS, new_owner(email="Laura@Correo.CO"), format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["national_id"] == "1020304050"
    assert body["email"] == "laura@correo.co"
    assert body["preferred_contact_channel"] == "WHATSAPP"
    assert body["has_portal_account"] is False
    assert body["pets"] == []
    owner = Owner.objects.get(pk=body["id"])
    assert owner.user is None


def test_el_canal_por_defecto_es_el_correo(api):
    data = new_owner()
    del data["preferred_contact_channel"]
    response = api.post(OWNERS, data, format="json")
    assert response.status_code == 201
    assert response.json()["preferred_contact_channel"] == "EMAIL"


def test_canal_correo_exige_correo(api):
    data = new_owner(preferred_contact_channel=ContactChannel.EMAIL, email="")
    response = api.post(OWNERS, data, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert not Owner.objects.exists()


@pytest.mark.parametrize("channel", [ContactChannel.SMS, ContactChannel.WHATSAPP])
def test_canal_sms_o_whatsapp_exige_telefono(api, channel):
    data = new_owner(preferred_contact_channel=channel, phone="")
    response = api.post(OWNERS, data, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"


def test_canal_inexistente(api):
    response = api.post(OWNERS, new_owner(preferred_contact_channel="PALOMA"), format="json")
    assert response.status_code == 400
    assert "preferred_contact_channel" in response.json()


def test_campos_obligatorios(api):
    response = api.post(OWNERS, {}, format="json")
    assert response.status_code == 400
    assert {"national_id", "first_name", "last_name"} <= set(response.json())


def test_cedula_repetida(api):
    api.post(OWNERS, new_owner(), format="json")
    response = api.post(OWNERS, new_owner(email="otra@correo.co"), format="json")
    assert response.status_code == 400
    assert "cédula" in response.json()["detail"]
    assert Owner.objects.count() == 1


# --- Mascotas en el mismo registro (FR_18, BR_08) ------------------------------------


def test_registrar_propietario_con_varias_mascotas(api, perro, gato):
    data = new_owner(
        pets=[
            {"species": perro.id, "name": "Max", "breed": "Criollo", "current_weight": "12.50"},
            {"species": gato.id, "name": "Luna", "allergies": "Pollo"},
        ]
    )
    response = api.post(OWNERS, data, format="json")
    assert response.status_code == 201
    pets = {pet["name"]: pet for pet in response.json()["pets"]}
    assert set(pets) == {"Max", "Luna"}
    assert pets["Max"]["species"]["species_name"] == "Perro"
    assert pets["Max"]["current_weight"] == "12.50"
    assert pets["Luna"]["status"] == "ACTIVE"
    assert Pet.objects.filter(owner__national_id="1020304050").count() == 2


def test_si_una_mascota_falla_no_se_registra_nada(api, perro):
    data = new_owner(pets=[{"species": perro.id, "name": "Max"}, {"species": 999, "name": "X"}])
    response = api.post(OWNERS, data, format="json")
    assert response.status_code == 400
    assert not Owner.objects.exists()
    assert not Pet.objects.exists()


# --- Vincular una mascota a un propietario existente (FR_18, BR_08) ------------------


@pytest.fixture
def owner(api):
    return Owner.objects.get(pk=api.post(OWNERS, new_owner(), format="json").json()["id"])


def test_vincular_mascota_a_propietario_existente(api, owner, perro, gato):
    api.post(f"{OWNERS}{owner.id}/pets/", {"species": perro.id, "name": "Max"}, format="json")
    response = api.post(
        f"{OWNERS}{owner.id}/pets/",
        {"species": gato.id, "name": "Luna", "date_of_birth": "2022-05-10", "gender": "Hembra"},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["species"]["species_name"] == "Gato"
    assert set(owner.pets.values_list("name", flat=True)) == {"Max", "Luna"}


def test_mascota_requiere_especie_y_nombre(api, owner):
    response = api.post(f"{OWNERS}{owner.id}/pets/", {}, format="json")
    assert response.status_code == 400
    assert {"species", "name"} <= set(response.json())


def test_mascota_con_especie_inexistente(api, owner):
    response = api.post(f"{OWNERS}{owner.id}/pets/", {"species": 999, "name": "X"}, format="json")
    assert response.status_code == 400
    assert response.json()["species"] == ["La especie no existe."]


def test_mascota_con_fecha_de_nacimiento_futura(api, owner, perro):
    tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
    response = api.post(
        f"{OWNERS}{owner.id}/pets/",
        {"species": perro.id, "name": "Max", "date_of_birth": tomorrow},
        format="json",
    )
    assert response.status_code == 400
    assert "date_of_birth" in response.json()


def test_mascota_con_peso_invalido(api, owner, perro):
    response = api.post(
        f"{OWNERS}{owner.id}/pets/",
        {"species": perro.id, "name": "Max", "current_weight": "0"},
        format="json",
    )
    assert response.status_code == 400
    assert "current_weight" in response.json()


def test_vincular_mascota_a_propietario_inexistente(api, perro):
    url = f"{OWNERS}00000000-0000-0000-0000-000000000000/pets/"
    response = api.post(url, {"species": perro.id, "name": "Max"}, format="json")
    assert response.status_code == 404


def test_veterinario_no_vincula_mascotas(owner, perro):
    vet = client_for(RoleName.VETERINARIAN)
    response = vet.post(f"{OWNERS}{owner.id}/pets/", {"species": perro.id, "name": "Max"})
    assert response.status_code == 403


# --- Consultar el propietario registrado y las especies ------------------------------


def test_ver_propietario_con_sus_mascotas(api, owner, perro):
    api.post(f"{OWNERS}{owner.id}/pets/", {"species": perro.id, "name": "Max"}, format="json")
    response = api.get(f"{OWNERS}{owner.id}/")
    assert response.status_code == 200
    assert response.json()["national_id"] == owner.national_id
    assert [pet["name"] for pet in response.json()["pets"]] == ["Max"]


def test_listar_especies_sembradas(api):
    response = api.get(SPECIES)
    assert response.status_code == 200
    names = {item["species_name"] for item in response.json()}
    assert {"Perro", "Gato", "Ave", "Conejo", "Hámster", "Reptil"} <= names


def test_el_personal_clinico_tambien_ve_las_especies():
    assert client_for(RoleName.VETERINARIAN).get(SPECIES).status_code == 200


def test_el_propietario_no_ve_las_especies():
    assert client_for(RoleName.OWNER).get(SPECIES).status_code == 403


# --- Correo único entre propietarios y cuentas ----------------------------------------


def test_correo_repetido_entre_propietarios(api):
    api.post(OWNERS, new_owner(), format="json")
    response = api.post(
        OWNERS, new_owner(national_id="99887766", email="LAURA@correo.co"), format="json"
    )
    assert response.status_code == 400
    assert "1020304050" in response.json()["detail"]
    assert Owner.objects.count() == 1


def test_correo_de_una_cuenta_existente(api):
    accounts.create_user(email="vet@vetcare.co", password=PASSWORD, first_name="A", last_name="B")
    response = api.post(OWNERS, new_owner(email="vet@vetcare.co"), format="json")
    assert response.status_code == 400
    assert "cuenta" in response.json()["detail"]


def test_varios_propietarios_sin_correo(api):
    api.post(
        OWNERS,
        new_owner(email="", preferred_contact_channel=ContactChannel.SMS),
        format="json",
    )
    response = api.post(
        OWNERS,
        new_owner(national_id="99887766", email="", preferred_contact_channel=ContactChannel.SMS),
        format="json",
    )
    assert response.status_code == 201


# --- Ficha del propietario en el portal (T27, FR_30) --------------------------------------


def test_el_propietario_ve_su_ficha_con_sus_mascotas(perro):
    result = accounts.register_owner(
        email="laura@correo.co",
        password=PASSWORD,
        first_name="Laura",
        last_name="Gómez",
        national_id="1020304050",
        accept_terms=True,
    )
    Pet.objects.create(owner=result.user.owner_profile, species=perro, name="Firulais")
    client = APIClient()
    tokens = accounts.login(email="laura@correo.co", password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")

    response = client.get(f"{OWNERS}me/")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(result.user.owner_profile.id)
    assert body["national_id"] == "1020304050"
    assert [pet["name"] for pet in body["pets"]] == ["Firulais"]


def test_la_ficha_del_portal_no_consulta_una_vez_por_mascota(perro, gato):
    result = accounts.register_owner(
        email="laura@correo.co",
        password=PASSWORD,
        first_name="Laura",
        last_name="Gómez",
        national_id="1020304050",
        accept_terms=True,
    )
    owner = result.user.owner_profile
    Pet.objects.create(owner=owner, species=perro, name="Firulais")
    client = APIClient()
    tokens = accounts.login(email="laura@correo.co", password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")

    with CaptureQueriesContext(connection) as una:
        assert client.get(f"{OWNERS}me/").status_code == 200
    Pet.objects.create(owner=owner, species=gato, name="Michi")
    Pet.objects.create(owner=owner, species=perro, name="Rocky")
    with CaptureQueriesContext(connection) as tres:
        response = client.get(f"{OWNERS}me/")
    assert len(response.json()["pets"]) == 3
    assert len(tres) == len(una)


def test_el_personal_no_puede_ver_la_ficha_del_portal(api):
    # La ficha propia es solo del propietario: el personal usa la búsqueda (FR_25).
    assert api.get(f"{OWNERS}me/").status_code == 403


def test_sin_sesion_no_hay_ficha_en_el_portal():
    assert APIClient().get(f"{OWNERS}me/").status_code == 401


def test_cuenta_propietario_sin_ficha_da_404():
    client = client_for(RoleName.OWNER)
    response = client.get(f"{OWNERS}me/")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
