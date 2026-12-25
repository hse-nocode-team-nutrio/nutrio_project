import json
from pathlib import Path

from django.db import migrations

# Каталог больше 1000 позиций: ещё около 800 частых продуктов и блюд
# (супы, вторые блюда, салаты, выпечка, мясо, рыба, молочные продукты, овощи,
# фрукты, напитки и другие). Значения на 100 г взяты из таблиц справочника
# health-diet.ru, ссылка на страницу таблицы лежит в поле source каждой позиции.
# У готовых блюд это средние значения по рецепту справочника.
CATALOG = Path(__file__).resolve().parent.parent / "catalog_2026_more.json"


def rows():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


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
    data = rows()
    apps.get_model("nutrition", "Food").objects.using(alias).filter(
        owner=None, name__in=[r["name"] for r in data], source__in=[r["source"] for r in data]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("studio", "0009_catalog_brands_2026")]
    operations = [migrations.RunPython(seed, unseed)]
