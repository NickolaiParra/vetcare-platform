"""Pruebas del autorregistro y la invitación de propietarios (T15)."""

import re

import pytest
from django.core import mail, signing
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import RoleName, User
from apps.clients.models import ContactChannel, Owner

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
REGISTER = "/api/accounts/register/"


@pytest.fixture
def api():
    return APIClient()


def registration(**overrides):
    data = {
        "first_name": "Emma",
        "last_name": "Watson",
        "national_id": "1020304050",
        "email": "emma@correo.co",
        "phone": "3001234567",
        "preferred_contact_channel": ContactChannel.WHATSAPP,
        "password": PASSWORD,
        "accept_terms": True,
    }
    return {**data, **overrides}


def token_from_mail() -> str:
    body = mail.outbox[-1].body
    return re.search(r"/activar/(\S+)", body).group(1)


@pytest.fixture
def registered_owner():
    """Propietario registrado por la recepción, todavía sin cuenta del portal."""
    return Owner.objects.create(
        national_id="555666777", first_name="Carlos", last_name="Gómez", email="carlos@correo.co"
    )


# --- Autorregistro (FR_01, FR_02, US_OWNER_03) ---------------------------------------


def test_autorregistro_crea_cuenta_ficha_y_sesion(api):
    response = api.post(REGISTER, registration(), format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["access"] and body["refresh"]
    assert body["user"]["roles"] == ["OWNER"]

    user = User.objects.get(email="emma@correo.co")
    assert user.check_password(PASSWORD)
    owner = user.owner_profile
    assert owner.national_id == "1020304050"
    assert owner.preferred_contact_channel == ContactChannel.WHATSAPP

    api.credentials(HTTP_AUTHORIZATION=f"Bearer {body['access']}")
    assert api.get("/api/accounts/me/").json()["roles"] == ["OWNER"]


def test_autorregistro_luego_puede_iniciar_sesion(api):
    api.post(REGISTER, registration(email="Emma@Correo.CO"), format="json")
    assert services.login(email="emma@correo.co", password=PASSWORD).user.role_names == {"OWNER"}


def test_autorregistro_valida_campos(api):
    response = api.post(REGISTER, {}, format="json")
    assert response.status_code == 400
    assert {"first_name", "last_name", "national_id", "email", "password", "accept_terms"} <= set(
        response.json()
    )


def test_autorregistro_valida_contrasena(api):
    response = api.post(REGISTER, registration(password="123"), format="json")
    assert response.status_code == 400
    assert "password" in response.json()


def test_autorregistro_correo_repetido(api):
    User.objects.create_user(email="emma@correo.co", password="x", first_name="E", last_name="W")
    response = api.post(REGISTER, registration(), format="json")
    assert response.status_code == 400
    assert "correo" in response.json()["detail"]


def test_autorregistro_vincula_la_ficha_que_registro_la_clinica(api, registered_owner):
    response = api.post(
        REGISTER,
        registration(national_id="555666777", email="CARLOS@correo.co", first_name="Carlos"),
        format="json",
    )
    assert response.status_code == 201
    registered_owner.refresh_from_db()
    assert registered_owner.user.email == "carlos@correo.co"
    assert Owner.objects.count() == 1


def test_autorregistro_no_toma_una_ficha_con_otro_correo(api, registered_owner):
    response = api.post(
        REGISTER, registration(national_id="555666777", email="otro@correo.co"), format="json"
    )
    assert response.status_code == 400
    assert "invitación" in response.json()["detail"]
    registered_owner.refresh_from_db()
    assert registered_owner.user is None
    assert not User.objects.filter(email="otro@correo.co").exists()


# --- Invitación de la clínica (FR_17) ------------------------------------------------


def test_invitacion_envia_correo_con_enlace(registered_owner):
    link = services.send_owner_invitation(registered_owner)
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["carlos@correo.co"]
    assert link in message.body
    assert link.startswith("http://localhost:5173/activar/")


def test_activar_invitacion_crea_la_cuenta(api, registered_owner):
    services.send_owner_invitation(registered_owner)
    token = token_from_mail()

    info = api.get(f"/api/accounts/invitations/{token}/").json()
    assert info == {"first_name": "Carlos", "last_name": "Gómez", "email": "carlos@correo.co"}

    response = api.post(
        f"/api/accounts/invitations/{token}/activate/",
        {"password": PASSWORD, "accept_terms": True},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["user"]["roles"] == ["OWNER"]
    registered_owner.refresh_from_db()
    assert registered_owner.user.check_password(PASSWORD)


def test_invitacion_solo_sirve_una_vez(api, registered_owner):
    services.send_owner_invitation(registered_owner)
    token = token_from_mail()
    url = f"/api/accounts/invitations/{token}/activate/"
    api.post(url, {"password": PASSWORD, "accept_terms": True}, format="json")

    again = api.post(url, {"password": PASSWORD, "accept_terms": True}, format="json")
    assert again.status_code == 400
    assert "ya se usó" in again.json()["detail"]
    assert api.get(f"/api/accounts/invitations/{token}/").status_code == 400


def test_invitacion_alterada_o_vencida(api, registered_owner, settings):
    assert api.get("/api/accounts/invitations/inventado/").status_code == 400

    token = signing.dumps(str(registered_owner.pk), salt=services.INVITATION_SALT)
    settings.OWNER_INVITATION_HOURS = -1
    response = api.get(f"/api/accounts/invitations/{token}/")
    assert response.status_code == 400
    assert "venció" in response.json()["detail"]


def test_no_se_invita_sin_correo_o_con_cuenta(registered_owner):
    registered_owner.email = ""
    with pytest.raises(services.BusinessRuleError):
        services.send_owner_invitation(registered_owner)

    registered_owner.email = "carlos@correo.co"
    registered_owner.user = User.objects.create_user(
        email="x@correo.co", password="x", first_name="C", last_name="G"
    )
    with pytest.raises(services.BusinessRuleError):
        services.send_owner_invitation(registered_owner)


@pytest.mark.parametrize(
    ("role", "status"),
    [(RoleName.RECEPTIONIST, 200), (RoleName.ADMINISTRATOR, 200), (RoleName.VETERINARIAN, 403)],
)
def test_endpoint_de_invitacion_por_rol(api, registered_owner, role, status):
    services.create_user(
        email="staff@vetcare.co", password=PASSWORD, first_name="S", last_name="T", roles=[role]
    )
    tokens = services.login(email="staff@vetcare.co", password=PASSWORD)
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    response = api.post(f"/api/accounts/owners/{registered_owner.pk}/invite/")
    assert response.status_code == status
    assert len(mail.outbox) == (1 if status == 200 else 0)


def test_comando_invite_owner(registered_owner, capsys):
    call_command("invite_owner", "555666777")
    assert "/activar/" in capsys.readouterr().out
    assert len(mail.outbox) == 1
    with pytest.raises(CommandError):
        call_command("invite_owner", "000")


# --- Política de tratamiento de datos (Ley 1581 de 2012) -----------------------------


def test_registro_exige_aceptar_la_politica(api):
    response = api.post(REGISTER, registration(accept_terms=False), format="json")
    assert response.status_code == 400
    assert "accept_terms" in response.json()
    assert not User.objects.exists()


def test_registro_guarda_la_fecha_de_aceptacion(api):
    api.post(REGISTER, registration(), format="json")
    assert User.objects.get(email="emma@correo.co").terms_accepted_at is not None


def test_activacion_exige_aceptar_la_politica(api, registered_owner):
    services.send_owner_invitation(registered_owner)
    url = f"/api/accounts/invitations/{token_from_mail()}/activate/"
    assert api.post(url, {"password": PASSWORD}, format="json").status_code == 400
    response = api.post(url, {"password": PASSWORD, "accept_terms": True}, format="json")
    assert response.status_code == 201
    registered_owner.refresh_from_db()
    assert registered_owner.user.terms_accepted_at is not None


def test_autorregistro_no_duplica_el_correo_de_otra_ficha(api, registered_owner):
    response = api.post(
        REGISTER,
        registration(national_id="99999999", email="carlos@correo.co"),
        format="json",
    )
    assert response.status_code == 400
    assert "invitación" in response.json()["detail"]
    assert Owner.objects.filter(email__iexact="carlos@correo.co").count() == 1
# --- Desactivar y reactivar el acceso al portal ---------------------------------------


@pytest.fixture
def owner_with_account(api):
    api.post(REGISTER, registration(), format="json")
    return Owner.objects.get(national_id="1020304050")


def staff_client(role):
    services.create_user(
        email=f"{role.lower()}@vetcare.co",
        password=PASSWORD,
        first_name="S",
        last_name="T",
        roles=[role],
    )
    client = APIClient()
    tokens = services.login(email=f"{role.lower()}@vetcare.co", password=PASSWORD)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.mark.parametrize("role", [RoleName.RECEPTIONIST, RoleName.ADMINISTRATOR])
def test_desactivar_acceso_al_portal(owner_with_account, role):
    owner_session = services.login(email="emma@correo.co", password=PASSWORD)
    owner_client = APIClient()
    owner_client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_session.access}")

    response = staff_client(role).post(f"/api/accounts/owners/{owner_with_account.pk}/deactivate/")
    assert response.status_code == 200

    owner_with_account.user.refresh_from_db()
    assert owner_with_account.user.is_active is False
    # Pierde el acceso al instante y no puede volver a entrar.
    assert owner_client.get("/api/accounts/me/").status_code == 401
    with pytest.raises(services.InvalidCredentials):
        services.login(email="emma@correo.co", password=PASSWORD)
    # La ficha se conserva.
    assert Owner.objects.filter(pk=owner_with_account.pk).exists()


def test_reactivar_acceso_al_portal(owner_with_account):
    client = staff_client(RoleName.RECEPTIONIST)
    client.post(f"/api/accounts/owners/{owner_with_account.pk}/deactivate/")
    response = client.post(f"/api/accounts/owners/{owner_with_account.pk}/activate/")
    assert response.status_code == 200
    assert services.login(email="emma@correo.co", password=PASSWORD).user.is_active


def test_el_detalle_muestra_si_la_cuenta_esta_activa(owner_with_account, registered_owner):
    client = staff_client(RoleName.RECEPTIONIST)
    url = f"/api/clients/owners/{owner_with_account.pk}/"
    assert client.get(url).json()["portal_account_active"] is True
    client.post(f"/api/accounts/owners/{owner_with_account.pk}/deactivate/")
    assert client.get(url).json()["portal_account_active"] is False
    sin_cuenta = client.get(f"/api/clients/owners/{registered_owner.pk}/").json()
    assert sin_cuenta["portal_account_active"] is None


def test_no_se_desactiva_un_propietario_sin_cuenta(registered_owner):
    response = staff_client(RoleName.RECEPTIONIST).post(
        f"/api/accounts/owners/{registered_owner.pk}/deactivate/"
    )
    assert response.status_code == 400


def test_veterinario_no_puede_desactivar(owner_with_account):
    response = staff_client(RoleName.VETERINARIAN).post(
        f"/api/accounts/owners/{owner_with_account.pk}/deactivate/"
    )
    assert response.status_code == 403


def test_cuenta_que_tambien_es_del_personal_se_gestiona_en_personal(owner_with_account):
    services.set_roles(owner_with_account.user, [RoleName.OWNER, RoleName.VETERINARIAN])
    response = staff_client(RoleName.RECEPTIONIST).post(
        f"/api/accounts/owners/{owner_with_account.pk}/deactivate/"
    )
    assert response.status_code == 400
    assert "Personal y roles" in response.json()["detail"]
