import pytest
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.accounts.models import RoleName
from apps.inventory.models import InventoryItem, InventoryItemType, Supplier

pytestmark = pytest.mark.django_db

SUPPLIER_URL = "/api/inventory/suppliers/"


def make_user(email, role):
    return account_services.create_user(
        email=email,
        password="Clave-segura-123",
        first_name="Ana",
        last_name="Ruiz",
        roles=[role],
    )


def client_for(user):
    client = APIClient()
    tokens = account_services.login(email=user.email, password="Clave-segura-123")
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.access}")
    return client


@pytest.fixture
def admin():
    return make_user("admin@vetcare.co", RoleName.ADMINISTRATOR)


@pytest.fixture
def api(admin):
    return client_for(admin)


def supplier_data(**overrides):
    return {
        "name": "Vet Pharma",
        "contact_name": "Carlos López",
        "email": "ventas@vetpharma.co",
        "phone": "3001234567",
        "address": "Calle 10",
        **overrides,
    }


def test_proveedores_requieren_autenticacion_y_rol_administrador():
    assert APIClient().get(SUPPLIER_URL).status_code == 401
    veterinarian = client_for(make_user("vet@vetcare.co", RoleName.VETERINARIAN))
    assert veterinarian.get(SUPPLIER_URL).status_code == 403
    assert veterinarian.post(SUPPLIER_URL, supplier_data(), format="json").status_code == 403


def test_crear_listar_y_consultar_proveedor(api):
    created = api.post(SUPPLIER_URL, supplier_data(), format="json")
    assert created.status_code == 201
    assert created.json()["name"] == "Vet Pharma"
    assert created.json()["email"] == "ventas@vetpharma.co"
    assert "results" in api.get(SUPPLIER_URL).json()
    detail = api.get(f"{SUPPLIER_URL}{created.json()['id']}/")
    assert detail.status_code == 200
    assert detail.json()["phone"] == "3001234567"


def test_crear_proveedor_valida_el_correo(api):
    response = api.post(SUPPLIER_URL, supplier_data(email="correo-invalido"), format="json")
    assert response.status_code == 400
    assert "email" in response.json()


def test_editar_proveedor(api):
    supplier = Supplier.objects.create(**supplier_data())
    response = api.patch(
        f"{SUPPLIER_URL}{supplier.pk}/",
        {"phone": "3017654321", "contact_name": "Laura Ruiz"},
        format="json",
    )
    assert response.status_code == 200
    supplier.refresh_from_db()
    assert (supplier.phone, supplier.contact_name) == ("3017654321", "Laura Ruiz")


def test_eliminar_proveedor_sin_referencias(api):
    supplier = Supplier.objects.create(**supplier_data())
    response = api.delete(f"{SUPPLIER_URL}{supplier.pk}/")
    assert response.status_code == 204
    assert not Supplier.objects.filter(pk=supplier.pk).exists()


def test_no_elimina_proveedor_asociado_a_un_item(api):
    supplier = Supplier.objects.create(**supplier_data())
    InventoryItem.objects.create(
        name="Amoxicilina",
        item_type=InventoryItemType.MEDICINE,
        supplier=supplier,
    )
    response = api.delete(f"{SUPPLIER_URL}{supplier.pk}/")
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert Supplier.objects.filter(pk=supplier.pk).exists()
