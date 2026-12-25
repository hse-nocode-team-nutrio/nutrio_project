import json
from pathlib import Path
from django.db import migrations


def populate(apps, schema_editor):
    rows = json.loads((Path(__file__).resolve().parents[1] / "usda_micros.json").read_text())
    details = apps.get_model("studio", "FoodDetail").objects.using(schema_editor.connection.alias)
    updated = []
    for detail in details.select_related("food").filter(food__owner__isnull=True, food__source__startswith="https://fdc.nal.usda.gov/"):
        fdc_id = detail.food.source.rsplit("/", 1)[-1]
        if fdc_id in rows:
            detail.micros = rows[fdc_id]
            updated.append(detail)
    details.bulk_update(updated, ["micros"], batch_size=100)


class Migration(migrations.Migration):
    dependencies = [("studio", "0011_nutrient_preview")]
    operations = [migrations.RunPython(populate, migrations.RunPython.noop)]
