"""Búsqueda sin tildes (T19, FR_25, NFR_08).

Crea ``unaccent_upper(texto)``, que quita las tildes y pasa a mayúsculas, y rehace los índices
de búsqueda sobre esa función. ``unaccent`` por sí sola no se puede indexar porque PostgreSQL
no la marca como inmutable; con el diccionario fijo (``public.unaccent``) el resultado no
cambia, así que la función que la envuelve sí se declara ``IMMUTABLE``.
"""

import django.contrib.postgres.indexes
import django.db.models
from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations

INDEXES = [
    ("owner", "first_name", "owner_first_name_search"),
    ("owner", "last_name", "owner_last_name_search"),
    ("owner", "national_id", "owner_national_id_search"),
    ("pet", "name", "pet_name_search"),
]

CREATE_FUNCTION = """
CREATE FUNCTION unaccent_upper(text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
AS $$ SELECT upper(public.unaccent('public.unaccent'::regdictionary, $1)) $$;
"""


def rebuild_index(table, column, name):
    return migrations.SeparateDatabaseAndState(
        database_operations=[
            migrations.RunSQL(
                [
                    f'DROP INDEX "{name}";',
                    f'CREATE INDEX "{name}" ON "{table}" '
                    f'USING gin ((unaccent_upper("{column}")) gin_trgm_ops);',
                ],
                reverse_sql=[
                    f'DROP INDEX "{name}";',
                    f'CREATE INDEX "{name}" ON "{table}" '
                    f'USING gin ((UPPER("{column}")) gin_trgm_ops);',
                ],
            )
        ],
        state_operations=[
            migrations.RemoveIndex(model_name=table, name=name),
            migrations.AddIndex(
                model_name=table,
                index=django.contrib.postgres.indexes.GinIndex(
                    django.contrib.postgres.indexes.OpClass(
                        django.db.models.Func(column, function="unaccent_upper"),
                        name="gin_trgm_ops",
                    ),
                    name=name,
                ),
            ),
        ],
    )


class Migration(migrations.Migration):
    dependencies = [("clients", "0003_search_indexes")]

    operations = [
        UnaccentExtension(),
        migrations.RunSQL(CREATE_FUNCTION, reverse_sql="DROP FUNCTION unaccent_upper(text);"),
        *(rebuild_index(*index) for index in INDEXES),
    ]
