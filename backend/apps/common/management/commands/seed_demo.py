"""Llena la base con datos de demostración (T13). Ver ``apps/common/demo_seed.py``."""

import os

from django.core.management.base import BaseCommand

from apps.common import demo_seed


class Command(BaseCommand):
    help = (
        "Crea datos de demostración: personal, propietarios y mascotas, citas, consultas, "
        "vacunas, inventario y pacientes hospitalizados. Si ya están, no hace nada."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Borra los datos de demostración antes de crearlos de nuevo.",
        )
        parser.add_argument(
            "--password",
            default=os.environ.get("DEMO_PASSWORD"),
            help=(
                "Contraseña de las cuentas que se creen (por defecto la variable DEMO_PASSWORD "
                "o una aleatoria que se muestra al final). Las cuentas que ya existen no cambian."
            ),
        )

    def handle(self, *args, **options):
        if options["reset"]:
            removed = demo_seed.reset_demo_data()
            self.stdout.write(f"Datos de demostración borrados ({removed} propietarios).")
        result = demo_seed.seed_demo_data(password=options["password"])
        if not result.created:
            self.stdout.write(
                "Los datos de demostración ya existen. Usa --reset para crearlos de nuevo."
            )
            return
        for name, count in result.counts.items():
            self.stdout.write(f"  {name}: {count}")
        if result.password and not options["password"]:
            self.stdout.write(
                self.style.WARNING(
                    f"Contraseña de las cuentas nuevas: {result.password} (guárdala, no se "
                    "vuelve a mostrar)."
                )
            )
        self.stdout.write(self.style.SUCCESS("Datos de demostración creados."))
