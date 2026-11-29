"""Pruebas de la gestión del personal y sus roles (T16)."""

import pytest
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import RoleName, User, UserSession

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
URL = "/api/accounts/staff/"


def make_user(email, *roles, **extra):
    return services.create_user(
        email=email,
        password=PASSWORD,
        first_name="Nombre",
        last_name="Apellido",
        roles=roles,
        **extra,
    )


def client_for(user):
    client = APIClient()
    tokens = services.login(email=user.email, password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def admin():
    return make_user("admin@vetcare.co", RoleName.ADMINISTRATOR)


@pytest.fixture
def api(admin):
    return client_for(admin)


def new_staff(**overrides):
    data = {
        "first_name": "Laura",
        "last_name": "Gómez",
        "email": "laura@vetcare.co",
        "phone": "3001234567",
        "roles": [RoleName.RECEPTIONIST],
        "password": PASSWORD,
    }
    return {**data, **overrides}


# --- Solo el administrador (BR_02) ---------------------------------------------------


@pytest.mark.parametrize("role", [RoleName.VETERINARIAN, RoleName.RECEPTIONIST, RoleName.OWNER])
def test_otros_roles_no_pueden_gestionar_personal(role):
    client = client_for(make_user("otro@vetcare.co", role))
    assert client.get(URL).status_code == 403
    assert client.post(URL, new_staff(), format="json").status_code == 403


def test_sin_sesion_no_hay_acceso():
    assert APIClient().get(URL).status_code == 401


# --- Crear (FR_12) -------------------------------------------------------------------


def test_crear_cuenta_con_varios_roles(api):
    response = api.post(
        URL, new_staff(roles=[RoleName.VETERINARIAN, RoleName.ASSISTANT]), format="json"
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "laura@vetcare.co"
    assert sorted(body["roles"]) == ["ASSISTANT", "VETERINARIAN"]
    assert "password" not in body
    assert User.objects.get(email="laura@vetcare.co").check_password(PASSWORD)


def test_la_cuenta_creada_puede_iniciar_sesion(api):
    api.post(URL, new_staff(), format="json")
    result = services.login(email="laura@vetcare.co", password=PASSWORD)
    assert result.user.role_names == {"RECEPTIONIST"}


def test_crear_exige_campos_obligatorios(api):
    response = api.post(URL, {}, format="json")
    assert response.status_code == 400
    assert {"first_name", "last_name", "email", "roles", "password"} <= set(response.json())


def test_crear_rechaza_correo_repetido(api):
    make_user("Laura@VetCare.co", RoleName.ASSISTANT)
    response = api.post(URL, new_staff(), format="json")
    assert response.status_code == 400
    assert response.json()["detail"] == "Ya existe una cuenta con ese correo."


def test_crear_exige_un_rol_de_la_clinica(api):
    response = api.post(URL, new_staff(roles=[RoleName.OWNER]), format="json")
    assert response.status_code == 400
    response = api.post(URL, new_staff(roles=[]), format="json")
    assert response.status_code == 400


def test_crear_rechaza_rol_inexistente(api):
    response = api.post(URL, new_staff(roles=["SUPERHEROE"]), format="json")
    assert response.status_code == 400


def test_crear_valida_la_contrasena(api):
    response = api.post(URL, new_staff(password="123"), format="json")
    assert response.status_code == 400
    assert "password" in response.json()


# --- Listar --------------------------------------------------------------------------


def test_listado_solo_muestra_personal(api):
    make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    make_user("dueno@vetcare.co", RoleName.OWNER)
    emails = {row["email"] for row in api.get(URL).json()["results"]}
    assert emails == {"admin@vetcare.co", "vet@vetcare.co"}


def test_listado_filtra_por_busqueda_rol_y_estado(api):
    make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    make_user("inactivo@vetcare.co", RoleName.ASSISTANT, is_active=False)

    by_search = api.get(URL, {"search": "vet@"}).json()["results"]
    assert [row["email"] for row in by_search] == ["vet@vetcare.co"]
    by_role = api.get(URL, {"role": RoleName.ASSISTANT}).json()["results"]
    assert [row["email"] for row in by_role] == ["inactivo@vetcare.co"]
    inactive = api.get(URL, {"is_active": "false"}).json()["results"]
    assert [row["email"] for row in inactive] == ["inactivo@vetcare.co"]


# --- Editar (FR_13, FR_15, BR_04) ----------------------------------------------------


def test_editar_datos(api):
    user = make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    response = api.patch(f"{URL}{user.pk}/", {"first_name": "Ana", "phone": "123"}, format="json")
    assert response.status_code == 200
    user.refresh_from_db()
    assert (user.first_name, user.phone) == ("Ana", "123")


def test_editar_correo_repetido(api):
    user = make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    response = api.patch(f"{URL}{user.pk}/", {"email": "admin@vetcare.co"}, format="json")
    assert response.status_code == 400


def test_cambiar_contrasena(api):
    user = make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    api.patch(f"{URL}{user.pk}/", {"password": "Otra-clave-456"}, format="json")
    user.refresh_from_db()
    assert user.check_password("Otra-clave-456")


def test_los_roles_nuevos_rigen_desde_el_siguiente_login(api):
    vet = make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    vet_client = client_for(vet)
    assert vet_client.get(URL).status_code == 403

    response = api.patch(
        f"{URL}{vet.pk}/",
        {"roles": [RoleName.VETERINARIAN, RoleName.ADMINISTRATOR]},
        format="json",
    )
    assert sorted(response.json()["roles"]) == ["ADMINISTRATOR", "VETERINARIAN"]

    # La sesión abierta conserva los roles con que inició.
    assert vet_client.get(URL).status_code == 403
    assert vet_client.get("/api/accounts/me/").json()["roles"] == ["VETERINARIAN"]
    # Al volver a iniciar sesión ya tiene los permisos del rol nuevo (FR_15).
    assert client_for(vet).get(URL).status_code == 200


def test_admin_no_puede_quitarse_su_rol(api, admin):
    response = api.patch(f"{URL}{admin.pk}/", {"roles": [RoleName.VETERINARIAN]}, format="json")
    assert response.status_code == 400
    assert admin.has_role(RoleName.ADMINISTRATOR)


def test_editar_cuenta_inexistente(api):
    response = api.patch(f"{URL}00000000-0000-0000-0000-000000000000/", {}, format="json")
    assert response.status_code == 404


# --- Desactivar y reactivar (FR_14, BR_03) -------------------------------------------


def test_desactivar_impide_iniciar_sesion_y_cierra_sesiones(api):
    vet = make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    vet_client = client_for(vet)

    response = api.post(f"{URL}{vet.pk}/deactivate/")
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    with pytest.raises(services.InvalidCredentials):
        services.login(email="vet@vetcare.co", password=PASSWORD)
    assert vet_client.get("/api/accounts/me/").status_code == 401
    assert not UserSession.objects.filter(user=vet, ended_at__isnull=True).exists()


def test_reactivar_permite_volver_a_entrar(api):
    vet = make_user("vet@vetcare.co", RoleName.VETERINARIAN, is_active=False)
    assert api.post(f"{URL}{vet.pk}/activate/").json()["is_active"] is True
    assert services.login(email="vet@vetcare.co", password=PASSWORD).user == vet


def test_admin_no_puede_desactivarse(api, admin):
    response = api.post(f"{URL}{admin.pk}/deactivate/")
    assert response.status_code == 400
    admin.refresh_from_db()
    assert admin.is_active


def test_siempre_queda_un_administrador_activo(admin):
    other = make_user("otro-admin@vetcare.co", RoleName.ADMINISTRATOR)
    client = client_for(other)
    assert client.post(f"{URL}{admin.pk}/deactivate/").status_code == 200
    # "other" queda como único administrador activo y no puede perder el rol.
    third = make_user("tercero@vetcare.co", RoleName.ADMINISTRATOR, is_active=False)
    services.set_staff_active(third, active=True, acting_user=other)
    services.set_staff_active(third, active=False, acting_user=other)
    with pytest.raises(services.BusinessRuleError):
        services.update_staff(other, acting_user=third, roles=[RoleName.VETERINARIAN])


def test_no_hay_borrado(api):
    vet = make_user("vet@vetcare.co", RoleName.VETERINARIAN)
    assert api.delete(f"{URL}{vet.pk}/").status_code == 405
