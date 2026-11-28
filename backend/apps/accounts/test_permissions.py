"""Pruebas de los permisos RBAC (T06): uno, varios o ningún rol."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from apps.accounts import services
from apps.accounts.models import RoleName
from apps.accounts.permissions import HasRole, RoleActionPermission, get_role_names

pytestmark = pytest.mark.django_db

factory = APIRequestFactory()


class SoloVeterinarioOAdmin(APIView):
    permission_classes = [HasRole(RoleName.VETERINARIAN, RoleName.ADMINISTRATOR)]

    def get(self, request):
        return Response({"ok": True})


class MascotasViewSet(viewsets.ViewSet):
    permission_classes = [RoleActionPermission]
    role_permissions = {
        "list": [RoleName.RECEPTIONIST, RoleName.VETERINARIAN],
        "create": [RoleName.RECEPTIONIST],
        "*": [RoleName.ADMINISTRATOR],
    }

    def list(self, request):
        return Response([])

    def create(self, request):
        return Response({}, status=201)

    def destroy(self, request, pk=None):
        return Response(status=204)


class PorMetodo(APIView):
    permission_classes = [RoleActionPermission]
    role_permissions = {"get": [RoleName.OWNER]}

    def get(self, request):
        return Response({"ok": True})

    def post(self, request):
        return Response({"ok": True})


def make_user(*roles, email="u@vetcare.co", **extra):
    return services.create_user(
        email=email, password="x", first_name="U", last_name="V", roles=roles, **extra
    )


def call(view, method="get", user=None, **kwargs):
    request = getattr(factory, method)("/")
    if user is not None:
        force_authenticate(request, user=user)
    return view(request, **kwargs)


# --- HasRole -------------------------------------------------------------------------


def test_has_role_un_rol_permitido():
    view = SoloVeterinarioOAdmin.as_view()
    assert call(view, user=make_user(RoleName.VETERINARIAN)).status_code == 200


def test_has_role_un_rol_no_permitido():
    view = SoloVeterinarioOAdmin.as_view()
    assert call(view, user=make_user(RoleName.RECEPTIONIST)).status_code == 403


def test_has_role_varios_roles_basta_uno():
    view = SoloVeterinarioOAdmin.as_view()
    user = make_user(RoleName.OWNER, RoleName.ADMINISTRATOR)
    assert call(view, user=user).status_code == 200


def test_has_role_sin_roles():
    view = SoloVeterinarioOAdmin.as_view()
    assert call(view, user=make_user()).status_code == 403


def test_has_role_anonimo():
    view = SoloVeterinarioOAdmin.as_view()
    assert call(view).status_code in (401, 403)


def test_has_role_usuario_inactivo():
    view = SoloVeterinarioOAdmin.as_view()
    user = make_user(RoleName.VETERINARIAN, is_active=False)
    assert call(view, user=user).status_code == 403


def test_has_role_exige_al_menos_un_rol():
    with pytest.raises(ValueError):
        HasRole()


# --- RoleActionPermission en un ViewSet ----------------------------------------------

lista = MascotasViewSet.as_view({"get": "list", "post": "create"})
detalle = MascotasViewSet.as_view({"delete": "destroy"})


def test_accion_con_rol_permitido():
    user = make_user(RoleName.VETERINARIAN)
    assert call(lista, user=user).status_code == 200


def test_accion_con_rol_no_permitido():
    user = make_user(RoleName.VETERINARIAN)
    assert call(lista, "post", user=user).status_code == 403


def test_accion_varios_roles_basta_uno():
    user = make_user(RoleName.OWNER, RoleName.RECEPTIONIST)
    assert call(lista, "post", user=user).status_code == 201


def test_accion_sin_roles():
    assert call(lista, user=make_user()).status_code == 403


def test_accion_no_listada_se_niega():
    user = make_user(RoleName.RECEPTIONIST, RoleName.VETERINARIAN)
    assert call(detalle, "delete", user=user, pk=1).status_code == 403


def test_comodin_permite_cualquier_accion():
    admin = make_user(RoleName.ADMINISTRATOR)
    assert call(lista, user=admin).status_code == 200
    assert call(lista, "post", user=admin).status_code == 201
    assert call(detalle, "delete", user=admin, pk=1).status_code == 204


# --- RoleActionPermission en una APIView (por método HTTP) ---------------------------


def test_por_metodo_http():
    view = PorMetodo.as_view()
    owner = make_user(RoleName.OWNER)
    assert call(view, user=owner).status_code == 200
    assert call(view, "post", user=owner).status_code == 403


def test_vista_sin_role_permissions_falla_explicitamente():
    class SinMapa(APIView):
        permission_classes = [RoleActionPermission]

        def get(self, request):
            return Response({})

    with pytest.raises(AttributeError):
        call(SinMapa.as_view(), user=make_user(RoleName.OWNER))


# --- Utilidades ----------------------------------------------------------------------


def test_roles_se_consultan_una_vez_por_peticion():
    request = factory.get("/")
    request.user = make_user(RoleName.OWNER, RoleName.VETERINARIAN)
    with CaptureQueriesContext(connection) as queries:
        assert get_role_names(request) == {"OWNER", "VETERINARIAN"}
        get_role_names(request)
    assert len(queries) == 1


def test_get_role_names_usuario_anonimo():
    from django.contrib.auth.models import AnonymousUser

    request = factory.get("/")
    request.user = AnonymousUser()
    assert get_role_names(request) == frozenset()
