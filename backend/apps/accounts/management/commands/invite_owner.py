"""Envía la invitación al portal a un propietario ya registrado.

Uso: python manage.py invite_owner <cédula>
En desarrollo el correo se imprime en la consola (logs del contenedor api).
"""

from django.core.management.base import BaseCommand, CommandError

from apps.accounts import services
from apps.clients.models import Owner


class Command(BaseCommand):
    help = "Envía al propietario el enlace para activar su cuenta del portal."

    def add_arguments(self, parser):
        parser.add_argument("national_id", help="Cédula del propietario")

    def handle(self, *args, national_id, **options):
        owner = Owner.objects.filter(national_id=national_id).first()
        if owner is None:
            raise CommandError(f"No hay un propietario con la cédula {national_id}.")
        try:
            link = services.send_owner_invitation(owner)
        except services.BusinessRuleError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Invitación enviada a {owner.email}"))
        self.stdout.write(f"Enlace de activación: {link}")
