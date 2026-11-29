from decimal import Decimal

import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError

from apps.accounts.models import User
from apps.clients.models import ContactChannel, Owner, Pet, PetStatus, Species, SpeciesGroup

pytestmark = pytest.mark.django_db


@pytest.fixture
def perro():
    return Species.objects.create(species_name="Perro", consultation_group=SpeciesGroup.DOG)


@pytest.fixture
def owner():
    return Owner.objects.create(national_id="1020304050", first_name="Laura", last_name="Gómez")


def test_propietario_con_valores_por_defecto(owner):
    assert owner.user is None
    assert owner.preferred_contact_channel == ContactChannel.EMAIL
    assert owner.created_at is not None
    assert str(owner) == "Laura Gómez (1020304050)"


def test_cedula_unica(owner):
    with pytest.raises(IntegrityError):
        Owner.objects.create(national_id="1020304050", first_name="Otra", last_name="Persona")


def test_nombre_de_especie_unico(perro):
    with pytest.raises(IntegrityError):
        Species.objects.create(species_name="Perro", consultation_group=SpeciesGroup.DOG)


def test_un_propietario_con_varias_mascotas(owner, perro):
    gato = Species.objects.create(species_name="Gato", consultation_group=SpeciesGroup.CAT)
    Pet.objects.create(owner=owner, species=perro, name="Max")
    Pet.objects.create(
        owner=owner, species=gato, name="Luna", current_weight=Decimal("4.25"), allergies="Polen"
    )
    assert set(owner.pets.values_list("name", flat=True)) == {"Max", "Luna"}
    assert owner.pets.get(name="Luna").status == PetStatus.ACTIVE


def test_propietario_ligado_a_su_cuenta_del_portal(owner):
    user = User.objects.create_user(
        email="laura@example.com", password="x", first_name="Laura", last_name="Gómez"
    )
    owner.user = user
    owner.save()
    assert user.owner_profile == owner


def test_una_cuenta_solo_tiene_un_perfil_de_propietario(owner):
    user = User.objects.create_user(
        email="laura@example.com", password="x", first_name="Laura", last_name="Gómez"
    )
    owner.user = user
    owner.save()
    with pytest.raises(IntegrityError):
        Owner.objects.create(national_id="999", first_name="B", last_name="C", user=user)


def test_borrar_la_cuenta_no_borra_al_propietario(owner):
    user = User.objects.create_user(
        email="laura@example.com", password="x", first_name="Laura", last_name="Gómez"
    )
    owner.user = user
    owner.save()
    user.delete()
    owner.refresh_from_db()
    assert owner.user is None


def test_no_se_borra_un_propietario_con_mascotas(owner, perro):
    Pet.objects.create(owner=owner, species=perro, name="Max")
    with pytest.raises(ProtectedError):
        owner.delete()


def test_no_se_borra_una_especie_en_uso(owner, perro):
    Pet.objects.create(owner=owner, species=perro, name="Max")
    with pytest.raises(ProtectedError):
        perro.delete()
