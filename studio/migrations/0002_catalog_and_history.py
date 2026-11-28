import json
from pathlib import Path

from django.db import migrations


def import_data(apps, schema_editor):
    alias = schema_editor.connection.alias
    foods = apps.get_model("nutrition", "Food").objects.using(alias)
    details = apps.get_model("studio", "FoodDetail").objects.using(alias)
    logs = apps.get_model("studio", "Log").objects.using(alias)
    keys = ("kcal", "protein", "fat", "carbs")
    for row in json.loads((Path(__file__).resolve().parents[1] / "catalog_2018.json").read_text()):
        food, _ = foods.get_or_create(
            source=row["source"], owner=None, defaults={k: row[k] for k in ("name", *keys)}
        )
        aliases = ", ".join(row["aliases"])
        details.create(
            food_id=food.pk,
            category=row["category"],
            aliases=aliases,
            state=row["state"],
            allergens=row["allergens"],
            search_text=(food.name + " " + aliases).casefold().replace("ё", "е"),
        )
    for food in foods.filter(owner__isnull=False):
        details.create(food_id=food.pk, search_text=food.name.casefold().replace("ё", "е"))
    for old in (
        apps.get_model("nutrition", "Entry")
        .objects.using(alias)
        .filter(mode="journal")
        .select_related("food")
        .iterator()
    ):
        totals = {k: float(getattr(old.food, k) * old.grams / 100) for k in keys}
        logs.create(
            user_id=old.user_id,
            name=old.food.name,
            day=old.day,
            meal=old.meal,
            amount=1,
            method="manual",
            weight=float(old.grams),
            totals=totals,
            ingredients=[
                {
                    "foodId": old.food_id,
                    "name": old.food.name,
                    "grams": float(old.grams),
                    "totals": totals,
                    "allergens": [],
                }
            ],
        )


class Migration(migrations.Migration):
    dependencies = [("studio", "0001_initial"), ("nutrition", "0002_catalog_usda_2018")]
    operations = [migrations.RunPython(import_data, migrations.RunPython.noop)]
