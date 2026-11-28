import json
from pathlib import Path

from django.db import migrations


def load_catalog(apps, schema_editor):
    food = apps.get_model("nutrition", "Food")
    # This file is the immutable SR Legacy seed. Add later revisions in a new migration.
    path = Path(__file__).resolve().parent.parent / "catalog.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    food.objects.using(schema_editor.connection.alias).bulk_create([food(**row) for row in rows])


class Migration(migrations.Migration):
    dependencies = [("nutrition", "0001_initial")]
    operations = [migrations.RunPython(load_catalog)]
