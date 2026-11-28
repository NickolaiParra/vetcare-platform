from django.db import migrations

ROLES = [
    ("ADMINISTRATOR", "Gestiona cuentas, roles, inventario y proveedores."),
    ("VETERINARIAN", "Atiende consultas, registra historia clínica y hospitalización."),
    ("RECEPTIONIST", "Registra propietarios y mascotas, gestiona citas y consultorios."),
    ("ASSISTANT", "Apoya cuidados diarios y registra consumo de insumos."),
    ("OWNER", "Propietario de mascotas: solicita citas y consulta el portal."),
]


def seed_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    for name, description in ROLES:
        Role.objects.update_or_create(role_name=name, defaults={"description": description})


def unseed_roles(apps, schema_editor):
    apps.get_model("accounts", "Role").objects.filter(role_name__in=[r[0] for r in ROLES]).delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]
    operations = [migrations.RunPython(seed_roles, unseed_roles)]
