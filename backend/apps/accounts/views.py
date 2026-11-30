"""Endpoints de cuentas: login, refresh, logout y datos del usuario actual."""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import (
    action,
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import services
from .models import RoleName
from .permissions import HasRole
from .serializers import (
    DetailSerializer,
    ErrorSerializer,
    InvitationActivateSerializer,
    InvitationSerializer,
    LoginSerializer,
    LogoutSerializer,
    OwnerRegisterSerializer,
    RefreshSerializer,
    SessionSerializer,
    StaffSerializer,
    StaffWriteSerializer,
    TokenPairSerializer,
    UserSerializer,
)

INVALID_CREDENTIALS = "Correo o contraseña incorrectos."


@extend_schema(
    tags=["accounts"],
    summary="Iniciar sesión",
    request=LoginSerializer,
    responses={200: SessionSerializer, 401: ErrorSerializer, 423: ErrorSerializer},
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    """Inicia sesión con correo y contraseña. Devuelve los tokens y el usuario (FR_03, FR_04)."""
    data = LoginSerializer(data=request.data)
    if not data.is_valid():
        return _error(INVALID_CREDENTIALS, "invalid_credentials", status.HTTP_401_UNAUTHORIZED)
    try:
        result = services.login(**data.validated_data)
    except services.InvalidCredentials:
        return _error(INVALID_CREDENTIALS, "invalid_credentials", status.HTTP_401_UNAUTHORIZED)
    except services.AccountLocked as exc:
        minutes = max(1, -(-int((exc.locked_until - timezone.now()).total_seconds()) // 60))
        return _error(
            f"Cuenta bloqueada por intentos fallidos. Intenta de nuevo en {minutes} min.",
            "account_locked",
            status.HTTP_423_LOCKED,
            locked_until=exc.locked_until,
        )
    return Response(
        {
            "access": result.access,
            "refresh": result.refresh,
            "user": UserSerializer(result.user).data,
        }
    )


def _session_response(result, http_status=status.HTTP_200_OK) -> Response:
    return Response(
        {
            "access": result.access,
            "refresh": result.refresh,
            "user": UserSerializer(result.user).data,
        },
        status=http_status,
    )


@extend_schema(
    tags=["accounts"],
    summary="Autorregistro de propietario",
    request=OwnerRegisterSerializer,
    responses={201: SessionSerializer, 400: ErrorSerializer},
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def register(request):
    """Autorregistro de un propietario. Crea la cuenta, la ficha y abre la sesión (FR_01)."""
    data = OwnerRegisterSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        result = services.register_owner(**data.validated_data)
    except services.BusinessRuleError as exc:
        return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
    return _session_response(result, status.HTTP_201_CREATED)


@extend_schema(
    tags=["accounts"],
    summary="Consultar una invitación",
    responses={200: InvitationSerializer, 400: ErrorSerializer},
)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def invitation(request, token):
    """Datos de una invitación vigente, para mostrarlos en la pantalla de activación."""
    try:
        owner = services.get_invited_owner(token)
    except services.BusinessRuleError as exc:
        return _error(str(exc), "invalid_invitation", status.HTTP_400_BAD_REQUEST)
    return Response(
        {"first_name": owner.first_name, "last_name": owner.last_name, "email": owner.email}
    )


@extend_schema(
    tags=["accounts"],
    summary="Activar la cuenta de un propietario invitado",
    request=InvitationActivateSerializer,
    responses={201: SessionSerializer, 400: ErrorSerializer},
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def activate_invitation(request, token):
    """Activa la cuenta del propietario invitado con la contraseña que elige (FR_02)."""
    data = InvitationActivateSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        result = services.activate_invitation(token=token, **data.validated_data)
    except services.BusinessRuleError as exc:
        return _error(str(exc), "invalid_invitation", status.HTTP_400_BAD_REQUEST)
    return _session_response(result, status.HTTP_201_CREATED)


def _owner_portal_access(owner_id, active: bool) -> Response:
    from apps.clients.models import Owner

    owner = get_object_or_404(Owner, pk=owner_id)
    try:
        services.set_owner_portal_access(owner, active=active)
    except services.BusinessRuleError as exc:
        return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
    state = "reactivado" if active else "desactivado"
    return Response({"detail": f"Acceso al portal {state} para {owner.get_full_name()}."})


@extend_schema(
    tags=["accounts"],
    summary="Desactivar el acceso al portal de un propietario",
    request=None,
    responses={200: DetailSerializer, 400: ErrorSerializer},
)
@api_view(["POST"])
@permission_classes([HasRole(RoleName.RECEPTIONIST, RoleName.ADMINISTRATOR)])
def deactivate_owner(request, owner_id):
    """Impide que el propietario inicie sesión en el portal y cierra sus sesiones."""
    return _owner_portal_access(owner_id, active=False)


@extend_schema(
    tags=["accounts"],
    summary="Reactivar el acceso al portal de un propietario",
    request=None,
    responses={200: DetailSerializer, 400: ErrorSerializer},
)
@api_view(["POST"])
@permission_classes([HasRole(RoleName.RECEPTIONIST, RoleName.ADMINISTRATOR)])
def activate_owner(request, owner_id):
    """Devuelve al propietario el acceso al portal."""
    return _owner_portal_access(owner_id, active=True)


@extend_schema(
    tags=["accounts"],
    summary="Invitar a un propietario al portal",
    request=None,
    responses={200: DetailSerializer, 400: ErrorSerializer},
)
@api_view(["POST"])
@permission_classes([HasRole(RoleName.RECEPTIONIST, RoleName.ADMINISTRATOR)])
def invite_owner(request, owner_id):
    """Envía al propietario la invitación para activar su cuenta del portal (FR_17)."""
    from apps.clients.models import Owner

    owner = get_object_or_404(Owner, pk=owner_id)
    try:
        services.send_owner_invitation(owner)
    except services.BusinessRuleError as exc:
        return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
    return Response({"detail": f"Invitación enviada a {owner.email}."})


@extend_schema(
    tags=["accounts"],
    summary="Renovar el token de acceso",
    request=RefreshSerializer,
    responses={200: TokenPairSerializer, 401: ErrorSerializer},
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def refresh(request):
    """Renueva el access token si la sesión sigue activa. El refresh token rota."""
    data = RefreshSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    try:
        access, new_refresh = services.refresh_session(data.validated_data["refresh"])
    except services.SessionEnded:
        return _error(
            "La sesión terminó. Inicia sesión de nuevo.",
            "session_ended",
            status.HTTP_401_UNAUTHORIZED,
        )
    return Response({"access": access, "refresh": new_refresh})


@extend_schema(
    tags=["accounts"],
    summary="Cerrar sesión",
    request=LogoutSerializer,
    responses={204: None},
)
@api_view(["POST"])
def logout(request):
    """Cierra la sesión actual y anula su refresh token (FR_10)."""
    data = LogoutSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    services.logout(
        user=request.user,
        session_id=request.session_id,
        refresh_token=data.validated_data.get("refresh") or None,
    )
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["accounts"], summary="Usuario actual", responses=UserSerializer)
@api_view(["GET"])
def me(request):
    """Datos del usuario autenticado y los roles vigentes en su sesión (BR_04)."""
    data = UserSerializer(request.user).data
    session_roles = getattr(request, "session_roles", None)
    if session_roles is not None:
        data["roles"] = sorted(session_roles)
    return Response(data)


def _error(detail: str, code: str, http_status: int, **extra) -> Response:
    return Response({"detail": detail, "code": code, **extra}, status=http_status)


@extend_schema_view(
    list=extend_schema(summary="Listar cuentas del personal"),
    retrieve=extend_schema(summary="Ver una cuenta del personal"),
    create=extend_schema(
        summary="Crear una cuenta del personal",
        request=StaffWriteSerializer,
        responses={201: StaffSerializer, 400: ErrorSerializer},
    ),
    partial_update=extend_schema(
        summary="Editar una cuenta del personal",
        request=StaffWriteSerializer,
        responses={200: StaffSerializer, 400: ErrorSerializer},
    ),
    deactivate=extend_schema(
        summary="Desactivar una cuenta",
        request=None,
        responses={200: StaffSerializer, 400: ErrorSerializer},
    ),
    activate=extend_schema(
        summary="Reactivar una cuenta",
        request=None,
        responses={200: StaffSerializer, 400: ErrorSerializer},
    ),
)
@extend_schema(tags=["accounts"])
class StaffViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Gestión de cuentas del personal y sus roles. Solo para administradores (BR_02).

    No hay borrado: las cuentas se desactivan para conservar su historial (FR_14).
    Filtros del listado: ``?search=`` (nombre o correo), ``?role=``, ``?is_active=true|false``.
    """

    permission_classes = [HasRole(RoleName.ADMINISTRATOR)]
    serializer_class = StaffSerializer

    def get_queryset(self):
        queryset = services.staff_queryset()
        params = self.request.query_params
        if search := params.get("search", "").strip():
            queryset = queryset.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
            )
        if role := params.get("role"):
            queryset = queryset.filter(roles__role_name=role)
        if (active := params.get("is_active")) in ("true", "false"):
            queryset = queryset.filter(is_active=active == "true")
        return queryset

    def create(self, request):
        data = StaffWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            user = services.create_staff(**data.validated_data)
        except services.BusinessRuleError as exc:
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        return Response(StaffSerializer(user).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        user = self.get_object()
        data = StaffWriteSerializer(data=request.data, creating=False)
        data.is_valid(raise_exception=True)
        try:
            user = services.update_staff(user, acting_user=request.user, **data.validated_data)
        except services.BusinessRuleError as exc:
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        return Response(StaffSerializer(user).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._set_active(active=False)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        return self._set_active(active=True)

    def _set_active(self, *, active: bool):
        user = self.get_object()
        try:
            user = services.set_staff_active(user, active=active, acting_user=self.request.user)
        except services.BusinessRuleError as exc:
            return _error(str(exc), "business_rule", status.HTTP_400_BAD_REQUEST)
        return Response(StaffSerializer(user).data)
