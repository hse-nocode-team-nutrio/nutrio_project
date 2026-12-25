import json
from pathlib import Path

from django.db import migrations

# Расширенный каталог: готовые блюда, фастфуд, напитки, молочные продукты и другие
# частые продукты. Значения на 100 г взяты из таблиц справочника health-diet.ru;
# ссылка на страницу таблицы сохранена в поле source каждого продукта.
CATALOG = Path(__file__).resolve().parent.parent / "catalog_2026.json"


def seed(apps, schema_editor):
    alias = schema_editor.connection.alias
    foods = apps.get_model("nutrition", "Food").objects.using(alias)
    details = apps.get_model("studio", "FoodDetail").objects.using(alias)
    # Keep existing public and personal records intact. Batch remote writes.
    data = {r["name"]: r for r in json.loads(CATALOG.read_text(encoding="utf-8"))}
    existing = set(foods.filter(owner=None).values_list("name", flat=True))
    foods.bulk_create([
        foods.model(name=name, **{k: row[k] for k in ("kcal", "protein", "fat", "carbs", "source")})
        for name, row in data.items() if name not in existing
    ], batch_size=200)
    pending = []
    known = set(details.values_list("food_id", flat=True))
    for pk, name in foods.filter(owner=None).values_list("pk", "name"):
        if name not in data or pk in known:
            continue
        row = data[name]
        aliases = ", ".join(row["aliases"])
        pending.append(details.model(
            food_id=pk, category=row["category"], state=row["state"], aliases=aliases[:300],
            allergens=row["allergens"],
            search_text=f"{name} {aliases}".casefold().replace("ё", "е"),
        ))
    details.bulk_create(pending, batch_size=200)


def unseed(apps, schema_editor):
    alias = schema_editor.connection.alias
    names = [row["name"] for row in json.loads(CATALOG.read_text(encoding="utf-8"))]
    apps.get_model("nutrition", "Food").objects.using(alias).filter(
        owner=None, name__in=names, source__contains="health-diet.ru"
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("studio", "0007_menu_saved_recipes"),
        # Модель Food получила поле ai_generated в командной миграции, его должна видеть загрузка каталога.
        ("nutrition", "0003_food_ai_generated"),
    ]
    operations = [migrations.RunPython(seed, unseed)]
