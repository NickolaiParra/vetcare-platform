"""Actualiza manualmente las alertas de lotes de medicamentos y vacunas próximos a vencer."""

from django.core.management.base import BaseCommand

from apps.inventory import services


class Command(BaseCommand):
    help = "Genera y resuelve las alertas de vencimiento de medicamentos y vacunas."

    def handle(self, *args, **options):
        created, resolved = services.generate_expiration_alerts()
        self.stdout.write(
            self.style.SUCCESS(
                f"Alertas de vencimiento creadas: {created}; resueltas: {resolved}."
            )
        )
