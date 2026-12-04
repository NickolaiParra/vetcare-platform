"""Crea la fila ``vaccine`` de los ítems de tipo vacuna que ya existían (T39).

Desde ahora la API la crea al guardar el ítem; esta migración completa los ítems creados
antes, para que se puedan aplicar sin pasar por el admin. Quedan sin intervalo (dosis única)
hasta que se edite el ítem.
"""

from django.db import migrations


def create_missing_vaccines(apps, schema_editor):
    InventoryItem = apps.get_model("inventory", "InventoryItem")
    Vaccine = apps.get_model("inventory", "Vaccine")
    missing = InventoryItem.objects.filter(item_type="VACCINE", vaccine__isnull=True)
    Vaccine.objects.bulk_create(Vaccine(item=item) for item in missing)


class Migration(migrations.Migration):
    dependencies = [("inventory", "0004_vaccine")]
    operations = [migrations.RunPython(create_missing_vaccines, migrations.RunPython.noop)]
