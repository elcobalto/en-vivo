"""Searches that ignore accents: "maria becerra" finds "María Becerra" and the other way round.

``field__unaccent`` compares a text column without its accents: PostgreSQL's ``unaccent`` extension (created
by a migration), and on SQLite a Python function with the same name registered on every connection.
"""
import unicodedata

from django.db.backends.signals import connection_created
from django.db.models import CharField, Q, TextField, Transform


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if not unicodedata.combining(c))


class Unaccent(Transform):
    lookup_name = "unaccent"
    function = "UNACCENT"


CharField.register_lookup(Unaccent)
TextField.register_lookup(Unaccent)


def _sqlite_unaccent(sender, connection, **kwargs):
    if connection.vendor == "sqlite":
        connection.connection.create_function(
            "UNACCENT", 1, lambda text: None if text is None else strip_accents(text), deterministic=True)


connection_created.connect(_sqlite_unaccent)


def contains(field: str, q: str) -> Q:
    """``field`` contains ``q``, ignoring capitals and accents."""
    return Q(**{f"{field}__unaccent__icontains": strip_accents(q)})


def any_contains(fields, q: str) -> Q:
    """At least one of ``fields`` contains ``q``, ignoring capitals and accents."""
    found = Q()
    for field in fields:
        found |= contains(field, q)
    return found
