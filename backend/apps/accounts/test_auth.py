"""Pruebas de login, refresh, logout, bloqueo e inactividad (T14)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts import services
from apps.accounts.models import RoleName, User, UserSession
from config.settings import base

pytestmark = pytest.mark.django_db

EMAIL = "vet@vetcare.co"
PASSWORD = "Clave-segura-123"


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def user():
    return services.create_user(
        email=EMAIL,
        password=PASSWORD,
        first_name="Ana",
        last_name="Ruiz",
        roles=[RoleName.VETERINARIAN],
    )


def login(api, email=EMAIL, password=PASSWORD):
    return api.post("/api/accounts/login/", {"email": email, "password": password}, format="json")


def auth(api, access):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")


# --- Login (FR_03, FR_04, FR_05) -----------------------------------------------------


def test_login_correcto_devuelve_tokens_y_usuario(api, user):
    response = login(api)
    assert response.status_code == 200
    body = response.json()
    assert body["access"] and body["refresh"]
    assert body["user"]["email"] == EMAIL
    assert body["user"]["roles"] == ["VETERINARIAN"]
    assert UserSession.objects.filter(user=user, ended_at__isnull=True).count() == 1


def test_login_ignora_mayusculas_en_el_correo(api, user):
    assert login(api, email="VET@VetCare.co").status_code == 200


def test_login_contrasena_incorrecta(api, user):
    response = login(api, password="mala")
    assert response.status_code == 401
    assert response.json()["detail"] == "Correo o contraseña incorrectos."


def test_login_correo_inexistente_mismo_mensaje(api):
    response = login(api, email="nadie@vetcare.co")
    assert response.status_code == 401
    assert response.json()["detail"] == "Correo o contraseña incorrectos."


def test_login_datos_incompletos(api):
    response = api.post("/api/accounts/login/", {"email": "no-es-correo"}, format="json")
    assert response.status_code == 401


def test_login_usuario_inactivo(api, user):
    user.is_active = False
    user.save()
    assert login(api).status_code == 401


def test_el_token_da_acceso_a_endpoints_protegidos(api, user):
    auth(api, login(api).json()["access"])
    assert api.get("/api/accounts/me/").json()["email"] == EMAIL


def test_token_invalido_se_rechaza(api, user):
    auth(api, "no.es.un.token")
    assert api.get("/api/accounts/me/").status_code == 401


def test_contrasena_se_guarda_con_argon2(settings):
    # Las pruebas usan MD5 por velocidad; aquí se usa la configuración real (NFR_01).
    settings.PASSWORD_HASHERS = base.PASSWORD_HASHERS
    user = User.objects.create_user(
        email="a@b.co", password=PASSWORD, first_name="A", last_name="B"
    )
    assert user.password.startswith("argon2")
    assert PASSWORD not in user.password
    assert user.check_password(PASSWORD)


# --- Bloqueo por intentos fallidos (BR_05, NFR_05) -----------------------------------


def test_bloqueo_tras_cinco_intentos_fallidos(api, user):
    for _ in range(4):
        assert login(api, password="mala").status_code == 401
    response = login(api, password="mala")
    assert response.status_code == 423
    assert response.json()["code"] == "account_locked"

    user.refresh_from_db()
    assert user.is_locked()
    # Ni siquiera la contraseña correcta entra mientras dure el bloqueo.
    assert login(api).status_code == 423


def test_bloqueo_dura_quince_minutos(api, user):
    for _ in range(5):
        login(api, password="mala")
    user.refresh_from_db()
    remaining = user.locked_until - timezone.now()
    assert timedelta(minutes=14) < remaining <= timedelta(minutes=15)

    user.locked_until = timezone.now() - timedelta(seconds=1)
    user.save()
    assert login(api).status_code == 200


def test_login_exitoso_reinicia_el_contador(api, user):
    for _ in range(4):
        login(api, password="mala")
    assert login(api).status_code == 200
    user.refresh_from_db()
    assert user.failed_login_attempts == 0
    for _ in range(4):
        login(api, password="mala")
    assert login(api).status_code == 200


# --- Refresh -------------------------------------------------------------------------


def test_refresh_entrega_tokens_nuevos_y_anula_el_anterior(api, user):
    tokens = login(api).json()
    response = api.post("/api/accounts/token/refresh/", {"refresh": tokens["refresh"]})
    assert response.status_code == 200
    assert response.json()["refresh"] != tokens["refresh"]

    again = api.post("/api/accounts/token/refresh/", {"refresh": tokens["refresh"]})
    assert again.status_code == 401


def test_refresh_con_token_invalido(api):
    response = api.post("/api/accounts/token/refresh/", {"refresh": "basura"})
    assert response.status_code == 401


# --- Logout (FR_10) ------------------------------------------------------------------


def test_logout_cierra_la_sesion(api, user):
    tokens = login(api).json()
    auth(api, tokens["access"])
    assert api.post("/api/accounts/logout/", {"refresh": tokens["refresh"]}).status_code == 204

    # El access token deja de servir aunque no haya vencido.
    assert api.get("/api/accounts/me/").status_code == 401
    # Y el refresh token tampoco sirve.
    api.credentials()
    response = api.post("/api/accounts/token/refresh/", {"refresh": tokens["refresh"]})
    assert response.status_code == 401

    assert UserSession.objects.get(user=user).end_reason == "logout"


def test_logout_requiere_autenticacion(api):
    assert api.post("/api/accounts/logout/").status_code == 401


def test_logout_solo_cierra_la_sesion_actual(user):
    phone, laptop = APIClient(), APIClient()
    phone_tokens = login(phone).json()
    auth(phone, phone_tokens["access"])
    auth(laptop, login(laptop).json()["access"])

    phone.post("/api/accounts/logout/", {"refresh": phone_tokens["refresh"]})
    assert phone.get("/api/accounts/me/").status_code == 401
    assert laptop.get("/api/accounts/me/").status_code == 200


# --- Inactividad (FR_11, BR_06) ------------------------------------------------------


def _age_session(user, minutes):
    UserSession.objects.filter(user=user).update(
        last_activity=timezone.now() - timedelta(minutes=minutes)
    )


def test_sesion_expira_tras_diez_minutos_sin_actividad(api, user):
    tokens = login(api).json()
    auth(api, tokens["access"])
    _age_session(user, 11)

    assert api.get("/api/accounts/me/").status_code == 401
    assert UserSession.objects.get(user=user).end_reason == "inactivity"

    api.credentials()
    response = api.post("/api/accounts/token/refresh/", {"refresh": tokens["refresh"]})
    assert response.status_code == 401


def test_refresh_tras_inactividad_tambien_falla(api, user):
    tokens = login(api).json()
    _age_session(user, 11)
    response = api.post("/api/accounts/token/refresh/", {"refresh": tokens["refresh"]})
    assert response.status_code == 401


def test_la_actividad_mantiene_viva_la_sesion(api, user):
    auth(api, login(api).json()["access"])
    _age_session(user, 9)
    assert api.get("/api/accounts/me/").status_code == 200
    session = UserSession.objects.get(user=user)
    assert timezone.now() - session.last_activity < timedelta(seconds=5)


def test_token_sin_sesion_se_rechaza(api, user):
    auth(api, str(AccessToken.for_user(user)))
    assert api.get("/api/accounts/me/").status_code == 401


def test_usuario_desactivado_pierde_acceso(api, user):
    auth(api, login(api).json()["access"])
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert api.get("/api/accounts/me/").status_code == 401
