"""Endpoints de cuentas: login, refresh, logout y datos del usuario actual."""

from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import services
from .serializers import LoginSerializer, LogoutSerializer, RefreshSerializer, UserSerializer

INVALID_CREDENTIALS = "Correo o contraseña incorrectos."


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


@api_view(["GET"])
def me(request):
    """Datos del usuario autenticado y sus roles."""
    return Response(UserSerializer(request.user).data)


def _error(detail: str, code: str, http_status: int, **extra) -> Response:
    return Response({"detail": detail, "code": code, **extra}, status=http_status)
