"""Búsqueda de texto sin tildes ni mayúsculas (FR_25, NFR_08).

``campo__search="gomez"`` encuentra "Gómez", "GOMEZ" o "gómez". Se traduce a::

    unaccent_upper(campo) LIKE '%' || unaccent_upper('gomez') || '%'

``unaccent_upper`` es una función de PostgreSQL creada en la migración
``clients/0004_search_without_accents``. Los índices de búsqueda están sobre esa misma
expresión, así que PostgreSQL los usa.
"""

from django.db.models import CharField, Lookup


@CharField.register_lookup
class Search(Lookup):
    lookup_name = "search"

    def as_sql(self, compiler, connection):
        lhs, lhs_params = self.process_lhs(compiler, connection)
        rhs, rhs_params = self.process_rhs(compiler, connection)
        # Escapa %, _ y \ para que se busquen como texto y no como comodines de LIKE.
        rhs_params = [connection.ops.prep_for_like_query(param) for param in rhs_params]
        sql = f"unaccent_upper({lhs}) LIKE '%%' || unaccent_upper({rhs}) || '%%'"
        return sql, (*lhs_params, *rhs_params)
