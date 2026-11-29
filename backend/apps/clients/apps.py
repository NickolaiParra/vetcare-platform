from django.apps import AppConfig


class ClientsConfig(AppConfig):
    name = "apps.clients"
    verbose_name = "Clientes y pacientes"

    def ready(self):
        from . import lookups  # noqa: F401  Registra campo__search.
