import json
from pathlib import Path

from django.db import migrations

# Готовая еда сетей с названием сети в имени («Пицца Пепперони, Додо Пицца»).
# КБЖУ на 100 г переписаны с официального сайта сети (карточка товара,
# «Пищевая ценность на 100 г»); ссылка на карточку лежит в поле source.
CATALOG = Path(__file__).resolve().parent.parent / "catalog_brands_2026.json"


def rows():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def seed(apps, schema_editor):
    alias = schema_editor.connection.alias
    foods = apps.get_model("nutrition", "Food").objects.using(alias)
    details = apps.get_model("studio", "FoodDetail").objects.using(alias)
    for row in rows():
        food, _ = foods.get_or_create(
            owner=None, name=row["name"],
            defaults={k: row[k] for k in ("kcal", "protein", "fat", "carbs", "source")},
        )
        aliases = ", ".join(row["aliases"])
        details.get_or_create(food_id=food.pk, defaults=dict(
            category=row["category"], state=row["state"], aliases=aliases[:300],
            allergens=row["allergens"],
            search_text=f"{row['name']} {aliases}".casefold().replace("ё", "е"),
        ))


def unseed(apps, schema_editor):
    alias = schema_editor.connection.alias
    data = rows()
    apps.get_model("nutrition", "Food").objects.using(alias).filter(
        owner=None, name__in=[r["name"] for r in data], source__in=[r["source"] for r in data]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("studio", "0008_catalog_2026")]
    operations = [migrations.RunPython(seed, unseed)]
