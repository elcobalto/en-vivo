from django.db import migrations


def create_unaccent(apps, schema_editor):
    # Accent-insensitive search (events/accents.py). SQLite gets a Python function instead.
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("CREATE EXTENSION IF NOT EXISTS unaccent")


class Migration(migrations.Migration):
    dependencies = [("events", "0068_setlistfm_username")]

    operations = [migrations.RunPython(create_unaccent, migrations.RunPython.noop)]
