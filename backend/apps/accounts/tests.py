from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.utils import timezone

from apps.accounts import services
from apps.accounts.models import Role, RoleName, User, UserRole

pytestmark = pytest.mark.django_db


def test_roles_sembrados_por_migracion():
    assert set(Role.objects.values_list("role_name", flat=True)) == set(RoleName.values)


def test_usuario_con_varios_roles():
    user = services.create_user(
        email="Vet@Example.com",
        password="Clave-segura-123",
        first_name="Ana",
        last_name="Ruiz",
        roles=[RoleName.VETERINARIAN, RoleName.ADMINISTRATOR],
    )
    assert user.email == "vet@example.com"
    assert user.check_password("Clave-segura-123")
    assert user.role_names == {"VETERINARIAN", "ADMINISTRATOR"}
    assert user.has_role(RoleName.ADMINISTRATOR)
    assert not user.has_role(RoleName.OWNER)


def test_rol_inexistente_falla():
    user = User.objects.create_user(email="a@b.co", password="x", first_name="A", last_name="B")
    with pytest.raises(ValueError):
        services.set_roles(user, ["NO_EXISTE"])


def test_email_unico():
    User.objects.create_user(email="a@b.co", password="x", first_name="A", last_name="B")
    with pytest.raises(IntegrityError):
        User.objects.create_user(email="a@b.co", password="y", first_name="C", last_name="D")


def test_user_role_no_se_repite():
    user = User.objects.create_user(email="a@b.co", password="x", first_name="A", last_name="B")
    role = Role.objects.get(role_name=RoleName.OWNER)
    UserRole.objects.create(user=user, role=role)
    with pytest.raises(IntegrityError):
        UserRole.objects.create(user=user, role=role)


def test_bloqueo():
    user = User(email="a@b.co", first_name="A", last_name="B")
    assert not user.is_locked()
    user.locked_until = timezone.now() + timedelta(minutes=15)
    assert user.is_locked()


def test_superusuario_tiene_rol_admin():
    admin = User.objects.create_superuser(
        email="admin@vetcare.co", password="x", first_name="Admin", last_name="VetCare"
    )
    assert admin.is_staff and admin.is_superuser
    assert admin.has_role(RoleName.ADMINISTRATOR)


def test_me_requiere_autenticacion(client):
    assert client.get("/api/accounts/me/").status_code in (401, 403)


def test_me_devuelve_roles(client):
    services.create_user(
        email="r@vetcare.co",
        password="x",
        first_name="R",
        last_name="S",
        roles=[RoleName.RECEPTIONIST],
    )
    tokens = services.login(email="r@vetcare.co", password="x")
    data = client.get("/api/accounts/me/", HTTP_AUTHORIZATION=f"Bearer {tokens.access}").json()
    assert data["email"] == "r@vetcare.co"
    assert data["roles"] == ["RECEPTIONIST"]
