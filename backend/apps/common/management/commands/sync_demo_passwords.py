"""Pone la contraseña de DEMO_PASSWORD a las cuentas de demostración que ya existen.

seed_demo solo usa DEMO_PASSWORD al crear las cuentas; este comando sirve para cambiarla en un
despliegue que ya tiene los datos (el Dockerfile lo corre al arrancar si la variable existe).
"""

import os

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.common.demo_seed import PORTAL_EMAIL, STAFF


class Command(BaseCommand):
    help = "Asigna DEMO_PASSWORD a las cuentas de demostración existentes."

    def handle(self, *args, **options):
        password = os.environ.get("DEMO_PASSWORD")
        if not password:
            raise CommandError("Define la variable DEMO_PASSWORD.")
        emails = [email for email, *_ in STAFF] + [PORTAL_EMAIL]
        updated = 0
        for user in User.objects.filter(email__in=emails):
            if not user.check_password(password):
                user.set_password(password)
                user.save(update_fields=["password"])
                updated += 1
        self.stdout.write(f"Contraseña de demostración actualizada en {updated} cuentas.")
