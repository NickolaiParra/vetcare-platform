from django.db import migrations

SPECIES = [
    ("Perro", "DOG", "Caninos domésticos."),
    ("Gato", "CAT", "Felinos domésticos."),
    ("Ave", "EXOTIC", "Loros, canarios, periquitos y otras aves."),
    ("Conejo", "EXOTIC", "Conejos domésticos."),
    ("Hámster", "EXOTIC", "Hámsteres y otros roedores pequeños."),
    ("Reptil", "EXOTIC", "Tortugas, iguanas, serpientes y otros reptiles."),
]


def seed_species(apps, schema_editor):
    Species = apps.get_model("clients", "Species")
    for name, group, description in SPECIES:
        Species.objects.update_or_create(
            species_name=name,
            defaults={"consultation_group": group, "description": description},
        )


def unseed_species(apps, schema_editor):
    apps.get_model("clients", "Species").objects.filter(
        species_name__in=[s[0] for s in SPECIES], pets__isnull=True
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("clients", "0001_initial")]
    operations = [migrations.RunPython(seed_species, unseed_species)]
