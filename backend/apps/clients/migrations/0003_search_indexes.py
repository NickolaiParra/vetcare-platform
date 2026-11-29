"""Índices de búsqueda de propietarios y mascotas (T19, NFR_08).

Son índices GIN de trigramas sobre ``UPPER(campo)``, la expresión que usa Django en
``__icontains``. El SQL se escribe a mano porque Django genera mal los paréntesis de
``OpClass`` con una expresión; el estado de Django queda igual al de ``Meta.indexes``.
"""

import django.contrib.postgres.indexes
import django.db.models.functions.text
from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations

INDEXES = [
    ("owner", "first_name", "owner_first_name_search"),
    ("owner", "last_name", "owner_last_name_search"),
    ("owner", "national_id", "owner_national_id_search"),
    ("pet", "name", "pet_name_search"),
]


def create_index(table, column, name):
    return migrations.SeparateDatabaseAndState(
        database_operations=[
            migrations.RunSQL(
                f'CREATE INDEX "{name}" ON "{table}" USING gin ((UPPER("{column}")) gin_trgm_ops);',
                reverse_sql=f'DROP INDEX "{name}";',
            )
        ],
        state_operations=[
            migrations.AddIndex(
                model_name=table,
                index=django.contrib.postgres.indexes.GinIndex(
                    django.contrib.postgres.indexes.OpClass(
                        django.db.models.functions.text.Upper(column), name="gin_trgm_ops"
                    ),
                    name=name,
                ),
            )
        ],
    )


class Migration(migrations.Migration):
    dependencies = [("clients", "0002_seed_species")]

    operations = [
        # Trigramas: permiten indexar búsquedas de texto contenido (LIKE '%...%').
        TrigramExtension(),
        *(create_index(*index) for index in INDEXES),
    ]
