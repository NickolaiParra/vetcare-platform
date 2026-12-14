"""Pruebas de la API de horarios y ausencias de veterinarios (T23, US_ADMIN_03, FR_37)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services as accounts
from apps.accounts.models import RoleName
from apps.scheduling.models import VeterinarianSchedule, VeterinarianTimeOff

pytestmark = pytest.mark.django_db

PASSWORD = "Clave-segura-123"
SCHEDULES = "/api/scheduling/schedules/"
TIME_OFF = "/api/scheduling/time-off/"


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
def admin():
    return client_for(RoleName.ADMINISTRATOR)


@pytest.fixture
def vet():
    return accounts.create_user(
        email="ana.ruiz@vetcare.co",
        password=PASSWORD,
        first_name="Ana",
        last_name="Ruiz",
        roles=[RoleName.VETERINARIAN],
    )


@pytest.fixture
def otro_vet():
    return accounts.create_user(
        email="luis.mora@vetcare.co",
        password=PASSWORD,
        first_name="Luis",
        last_name="Mora",
        roles=[RoleName.VETERINARIAN],
    )


def schedule_payload(vet, **overrides):
    data = {
        "veterinarian": str(vet.id),
        "day_of_week": 0,
        "start_time": "08:00",
        "end_time": "12:00",
    }
    return {**data, **overrides}


def time_off_payload(vet, **overrides):
    start = timezone.now() + timedelta(days=1)
    data = {
        "veterinarian": str(vet.id),
        "start_at": start.isoformat(),
        "end_at": (start + timedelta(hours=4)).isoformat(),
        "reason": "Capacitación",
    }
    return {**data, **overrides}


# --- Permisos (el administrador define horarios y ausencias; la recepción los ve, FR_37) ---


@pytest.mark.parametrize(
    "role",
    [RoleName.VETERINARIAN, RoleName.ASSISTANT, RoleName.OWNER],
)
def test_solo_el_administrador_usa_la_api(role, vet):
    client = client_for(role)
    assert client.get(SCHEDULES).status_code == 403
    assert client.get(TIME_OFF).status_code == 403
    assert client.post(SCHEDULES, schedule_payload(vet), format="json").status_code == 403
    assert client.post(TIME_OFF, time_off_payload(vet), format="json").status_code == 403


def test_la_recepcion_ve_horarios_y_ausencias_pero_no_los_edita(admin, vet):
    bloque = admin.post(SCHEDULES, schedule_payload(vet), format="json").json()
    ausencia = admin.post(TIME_OFF, time_off_payload(vet), format="json").json()
    recepcion = client_for(RoleName.RECEPTIONIST)

    assert recepcion.get(SCHEDULES).json()["count"] == 1
    assert recepcion.get(TIME_OFF).json()["count"] == 1
    assert recepcion.get(f"{SCHEDULES}{bloque['id']}/").status_code == 200
    assert recepcion.get(f"{TIME_OFF}{ausencia['id']}/").status_code == 200

    assert recepcion.post(SCHEDULES, schedule_payload(vet), format="json").status_code == 403
    assert recepcion.post(TIME_OFF, time_off_payload(vet), format="json").status_code == 403
    url = f"{SCHEDULES}{bloque['id']}/"
    assert recepcion.patch(url, {"end_time": "13:00"}, format="json").status_code == 403
    assert recepcion.delete(url).status_code == 403
    assert recepcion.delete(f"{TIME_OFF}{ausencia['id']}/").status_code == 403


def test_sin_sesion_no_hay_acceso():
    assert APIClient().get(SCHEDULES).status_code == 401
    assert APIClient().get(TIME_OFF).status_code == 401


# --- Horario semanal (FR_37) --------------------------------------------------------------


def test_crear_y_consultar_bloque_de_horario(admin, vet):
    response = admin.post(SCHEDULES, schedule_payload(vet), format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["veterinarian"] == str(vet.id)
    assert body["veterinarian_name"] == "Ana Ruiz"
    assert body["day_of_week"] == 0
    assert body["start_time"] == "08:00:00"
    assert body["end_time"] == "12:00:00"

    detail = admin.get(f"{SCHEDULES}{body['id']}/")
    assert detail.status_code == 200
    assert detail.json()["id"] == body["id"]


def test_listar_horarios_y_filtrar_por_veterinario(admin, vet):
    otro_vet = accounts.create_user(
        email="otto.paz@vetcare.co",
        password=PASSWORD,
        first_name="Otto",
        last_name="Paz",
        roles=[RoleName.VETERINARIAN],
    )
    admin.post(SCHEDULES, schedule_payload(vet, day_of_week=0), format="json")
    admin.post(SCHEDULES, schedule_payload(vet, day_of_week=2), format="json")
    admin.post(SCHEDULES, schedule_payload(otro_vet, day_of_week=0), format="json")

    todos = admin.get(SCHEDULES).json()
    assert todos["count"] == 3

    de_ana = admin.get(SCHEDULES, {"veterinarian": str(vet.id)}).json()
    assert de_ana["count"] == 2
    assert {bloque["day_of_week"] for bloque in de_ana["results"]} == {0, 2}


def test_editar_y_borrar_bloque_de_horario(admin, vet):
    bloque = admin.post(SCHEDULES, schedule_payload(vet), format="json").json()
    url = f"{SCHEDULES}{bloque['id']}/"

    patch = admin.patch(url, {"end_time": "13:30", "day_of_week": 6}, format="json")
    assert patch.status_code == 200
    assert patch.json()["end_time"] == "13:30:00"
    assert patch.json()["day_of_week"] == 6

    assert admin.delete(url).status_code == 204
    assert not VeterinarianSchedule.objects.filter(pk=bloque["id"]).exists()


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("end_time", "07:00"),  # fin anterior al inicio
        ("start_time", "12:00"),  # fin igual al inicio
        ("day_of_week", 7),  # fuera de 0–6
        ("day_of_week", -1),
    ],
)
def test_bloque_de_horario_invalido(admin, vet, campo, valor):
    response = admin.post(SCHEDULES, schedule_payload(vet, **{campo: valor}), format="json")
    assert response.status_code == 400


@pytest.mark.parametrize(
    "inicio,fin",
    [("10:00", "14:00"), ("07:00", "09:00"), ("09:00", "11:00"), ("07:00", "13:00")],
)
def test_bloques_solapados_el_mismo_dia(admin, vet, inicio, fin):
    assert admin.post(SCHEDULES, schedule_payload(vet), format="json").status_code == 201
    response = admin.post(
        SCHEDULES, schedule_payload(vet, start_time=inicio, end_time=fin), format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "business_rule"
    assert VeterinarianSchedule.objects.filter(veterinarian=vet).count() == 1


def test_bloques_contiguos_o_en_otro_dia_si_se_permiten(admin, vet, otro_vet):
    assert admin.post(SCHEDULES, schedule_payload(vet), format="json").status_code == 201
    contiguo = schedule_payload(vet, start_time="12:00", end_time="18:00")
    assert admin.post(SCHEDULES, contiguo, format="json").status_code == 201
    otro_dia = schedule_payload(vet, day_of_week=1)
    assert admin.post(SCHEDULES, otro_dia, format="json").status_code == 201
    otro_veterinario = schedule_payload(otro_vet)
    assert admin.post(SCHEDULES, otro_veterinario, format="json").status_code == 201


def test_editar_un_bloque_sin_solaparlo(admin, vet):
    manana = admin.post(SCHEDULES, schedule_payload(vet), format="json").json()
    tarde = schedule_payload(vet, start_time="14:00", end_time="18:00")
    admin.post(SCHEDULES, tarde, format="json")
    url = f"{SCHEDULES}{manana['id']}/"

    # Ampliar el bloque sobre sí mismo está bien; invadir el de la tarde, no.
    assert admin.patch(url, {"start_time": "07:00"}, format="json").status_code == 200
    choque = admin.patch(url, {"end_time": "15:00"}, format="json")
    assert choque.status_code == 400
    assert choque.json()["code"] == "business_rule"


def test_el_horario_solo_es_para_veterinarios(admin):
    recepcionista = accounts.create_user(
        email="recep@vetcare.co",
        password=PASSWORD,
        first_name="Recep",
        last_name="Cionista",
        roles=[RoleName.RECEPTIONIST],
    )
    response = admin.post(SCHEDULES, schedule_payload(recepcionista), format="json")
    assert response.status_code == 400
    assert "veterinario" in str(response.json())


# --- Ausencias (FR_37, BR_18) -------------------------------------------------------------


def test_crear_y_consultar_ausencia(admin, vet):
    response = admin.post(TIME_OFF, time_off_payload(vet), format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["veterinarian"] == str(vet.id)
    assert body["veterinarian_name"] == "Ana Ruiz"
    assert body["reason"] == "Capacitación"

    detalle = admin.get(f"{TIME_OFF}{body['id']}/")
    assert detalle.status_code == 200
    assert detalle.json()["id"] == body["id"]


def test_listar_ausencias_y_filtrar_por_veterinario(admin, vet):
    admin.post(TIME_OFF, time_off_payload(vet), format="json")
    admin.post(TIME_OFF, time_off_payload(vet, reason="Vacaciones"), format="json")
    assert admin.get(TIME_OFF).json()["count"] == 2
    filtradas = admin.get(TIME_OFF, {"veterinarian": str(vet.id)}).json()
    assert filtradas["count"] == 2


def test_editar_y_borrar_ausencia(admin, vet):
    ausencia = admin.post(TIME_OFF, time_off_payload(vet), format="json").json()
    url = f"{TIME_OFF}{ausencia['id']}/"

    patch = admin.patch(url, {"reason": "Congreso"}, format="json")
    assert patch.status_code == 200
    assert patch.json()["reason"] == "Congreso"

    assert admin.delete(url).status_code == 204
    assert not VeterinarianTimeOff.objects.filter(pk=ausencia["id"]).exists()


def test_ausencia_con_fin_anterior_al_inicio(admin, vet):
    payload = time_off_payload(vet)
    payload["end_at"] = payload["start_at"]
    response = admin.post(TIME_OFF, payload, format="json")
    assert response.status_code == 400


def test_la_ausencia_solo_es_para_veterinarios(admin):
    recepcionista = accounts.create_user(
        email="recep2@vetcare.co",
        password=PASSWORD,
        first_name="Recep",
        last_name="Cionista",
        roles=[RoleName.RECEPTIONIST],
    )
    response = admin.post(TIME_OFF, time_off_payload(recepcionista), format="json")
    assert response.status_code == 400
    assert "veterinario" in str(response.json())
