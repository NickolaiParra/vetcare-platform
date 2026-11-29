"""Autenticación de la API con JWT ligado a una sesión (NFR_03, FR_11, BR_06)."""

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from . import services


class SessionJWTAuthentication(JWTAuthentication):
    """Valida firma y expiración del JWT y, además, que su sesión siga activa.

    Cada petición autenticada cuenta como actividad. Si la sesión se cerró (logout) o
    pasó el tiempo de inactividad, el token se rechaza con 401.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        session_id = token.get(services.SESSION_CLAIM)
        try:
            session = services.touch_session(session_id, user)
        except services.SessionEnded as exc:
            raise AuthenticationFailed(
                "La sesión terminó. Inicia sesión de nuevo.", code="session_ended"
            ) from exc
        request.session_id = session.id
        request.session_roles = session.roles
        return user, token
