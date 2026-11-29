"""Integración de la autenticación de VetCare con la documentación OpenAPI (T04, NFR_30)."""

from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class SessionJWTScheme(SimpleJWTScheme):
    """Documenta SessionJWTAuthentication como un token Bearer (JWT)."""

    target_class = "apps.accounts.authentication.SessionJWTAuthentication"
    name = "jwtAuth"
