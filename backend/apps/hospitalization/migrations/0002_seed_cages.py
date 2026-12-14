from django.db import migrations

# Jaulas iniciales: seis en la sala de perros y cuatro en la de gatos y exóticos.
CAGES = [(f"P-{n:02d}", "Sala de perros") for n in range(1, 7)] + [
    (f"G-{n:02d}", "Sala de gatos y exóticos") for n in range(1, 5)
]


def seed_cages(apps, schema_editor):
    Cage = apps.get_model("hospitalization", "Cage")
    for code, ward in CAGES:
        Cage.objects.get_or_create(cage_code=code, defaults={"ward_location": ward})


def unseed_cages(apps, schema_editor):
    apps.get_model("hospitalization", "Cage").objects.filter(
        cage_code__in=[code for code, _ in CAGES], hospitalizations__isnull=True
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("hospitalization", "0001_initial")]
    operations = [migrations.RunPython(seed_cages, unseed_cages)]
