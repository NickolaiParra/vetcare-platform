from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    verbose_name = "Autenticación y usuarios"

    def ready(self):
        # Registra la extensión que documenta la autenticación JWT en OpenAPI.
        from . import schema  # noqa: F401
