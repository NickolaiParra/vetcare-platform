"""Pruebas de la búsqueda de propietarios y pacientes (T19, US_RECEPTIONIST_03)."""

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.clients import services
from apps.clients.models import Owner, Pet, Species

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
OWNERS = "/api/clients/owners/"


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
def clients():
    """Dos propietarios con sus mascotas."""
    perro = Species.objects.get(species_name="Perro")
    gato = Species.objects.get(species_name="Gato")
    laura = Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")
    pedro = Owner.objects.create(national_id="79865432", first_name="Pedro", last_name="Ruiz")
    Pet.objects.create(owner=laura, species=perro, name="Max")
    Pet.objects.create(owner=laura, species=gato, name="Luna")
    Pet.objects.create(owner=pedro, species=perro, name="Toby")
    return laura, pedro


def found(api, search):
    response = api.get(OWNERS, {"search": search})
    assert response.status_code == 200
    return [owner["national_id"] for owner in response.json()["results"]]


# --- Qué encuentra (FR_25) ------------------------------------------------------------


@pytest.mark.parametrize(
    ("search", "expected"),
    [
        ("laura", ["1020304050"]),  # nombre
        ("RUIZ", ["79865432"]),  # apellido, sin importar mayúsculas
        ("góm", ["1020304050"]),  # parte del apellido
        ("gomez", ["1020304050"]),  # sin tilde encuentra "Gómez"
        ("GÓMEZ", ["1020304050"]),
        ("lúna", ["1020304050"]),  # con tilde encuentra "Luna"
        ("1020304050", ["1020304050"]),  # cédula completa
        ("7986", ["79865432"]),  # parte de la cédula
        ("toby", ["79865432"]),  # nombre de la mascota
        ("laura gómez", ["1020304050"]),  # nombre y apellido
        ("pedro toby", ["79865432"]),  # dueño y mascota
    ],
)
def test_busca_por_nombre_cedula_o_mascota(api, clients, search, expected):
    assert found(api, search) == expected


def test_todas_las_palabras_deben_coincidir(api, clients):
    assert found(api, "laura toby") == []


def test_sin_resultados(api, clients):
    assert found(api, "zzz") == []


@pytest.mark.parametrize("search", ["%", "_", "\\"])
def test_los_comodines_se_buscan_como_texto(api, clients, search):
    assert found(api, search) == []


def test_sin_texto_lista_todos_en_orden_alfabetico(api, clients):
    assert found(api, "") == ["1020304050", "79865432"]  # Gómez, Ruiz


def test_un_propietario_con_dos_mascotas_aparece_una_vez(api, clients):
    # "a" coincide con Laura, con Max y con Luna: Laura sale una sola vez.
    assert found(api, "a") == ["1020304050"]


def test_el_resultado_trae_las_mascotas_para_abrir_el_registro(api, clients):
    response = api.get(OWNERS, {"search": "max"})
    owner = response.json()["results"][0]
    assert {pet["name"] for pet in owner["pets"]} == {"Max", "Luna"}
    assert api.get(f"{OWNERS}{owner['id']}/").status_code == 200


def test_resultados_paginados(api, clients):
    body = api.get(OWNERS).json()
    assert body["count"] == 2
    assert {"next", "previous", "results"} <= set(body)


# --- Quién puede buscar ----------------------------------------------------------------


@pytest.mark.parametrize(
    "role",
    [RoleName.RECEPTIONIST, RoleName.VETERINARIAN, RoleName.ASSISTANT, RoleName.ADMINISTRATOR],
)
def test_el_personal_busca_y_consulta(role, clients):
    api = client_for(role)
    assert api.get(OWNERS, {"search": "laura"}).status_code == 200
    assert api.get(f"{OWNERS}{clients[0].id}/").status_code == 200


def test_el_propietario_no_busca(clients):
    assert client_for(RoleName.OWNER).get(OWNERS).status_code == 403


def test_sin_sesion_no_hay_busqueda():
    assert APIClient().get(OWNERS).status_code == 401


def test_el_veterinario_no_registra_propietarios():
    vet = client_for(RoleName.VETERINARIAN)
    data = {"national_id": "1", "first_name": "A", "last_name": "B", "email": "a@b.co"}
    assert vet.post(OWNERS, data, format="json").status_code == 403


# --- Índices (NFR_08) ------------------------------------------------------------------


def _plan(queryset) -> str:
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL enable_seqscan = off")  # Con pocas filas, forzar el índice.
        sql, params = queryset.query.sql_with_params()
        cursor.execute(f"EXPLAIN {sql}", params)
        return "\n".join(row[0] for row in cursor.fetchall())


@pytest.mark.parametrize(
    ("field", "index"),
    [
        ("first_name", "owner_first_name_search"),
        ("last_name", "owner_last_name_search"),
        ("national_id", "owner_national_id_search"),
    ],
)
def test_la_busqueda_de_propietarios_usa_su_indice(clients, field, index):
    plan = _plan(Owner.objects.filter(**{f"{field}__search": "laur"}))
    assert index in plan


def test_la_busqueda_de_mascotas_usa_su_indice(clients):
    assert "pet_name_search" in _plan(Pet.objects.filter(name__search="max"))


def test_la_busqueda_completa_usa_los_indices(clients):
    plan = _plan(services.search_owners("laura"))
    assert "owner_first_name_search" in plan
    assert "pet_name_search" in plan
