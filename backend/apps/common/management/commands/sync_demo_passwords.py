"""Pone la contraseña de demostración a las cuentas demo que ya existen.

seed_demo solo usa DEMO_PASSWORD al crear las cuentas; este comando sirve para cambiarla en un
despliegue que ya tiene los datos (el Dockerfile lo corre al arrancar si alguna de las variables
existe). La cuenta del administrador puede llevar una propia, DEMO_ADMIN_PASSWORD, para que
quien vea la demo no pueda desactivar cuentas ni cambiar roles.
"""

import os

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.common.demo_seed import PORTAL_EMAIL, STAFF

ADMIN_EMAIL = "admin@vetcare.local"


class Command(BaseCommand):
    help = "Asigna DEMO_PASSWORD (y DEMO_ADMIN_PASSWORD al admin) a las cuentas demo existentes."

    def handle(self, *args, **options):
        general = os.environ.get("DEMO_PASSWORD")
        admin = os.environ.get("DEMO_ADMIN_PASSWORD") or general
        if not general and not admin:
            raise CommandError("Define DEMO_PASSWORD y/o DEMO_ADMIN_PASSWORD.")
        emails = [email for email, *_ in STAFF] + [PORTAL_EMAIL]
        updated = 0
        for user in User.objects.filter(email__in=emails):
            password = admin if user.email == ADMIN_EMAIL else general
            if password and not user.check_password(password):
                user.set_password(password)
                user.save(update_fields=["password"])
                updated += 1
        self.stdout.write(f"Contraseña de demostración actualizada en {updated} cuentas.")
