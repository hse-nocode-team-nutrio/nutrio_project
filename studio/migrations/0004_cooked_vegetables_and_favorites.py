from django.db import migrations
from django.db.models import Q


# USDA SR Legacy, April 2018. Boiled and drained without added salt.
# FDC ID, Russian name, kcal, protein, fat, carbohydrates per 100 g.
VEGETABLES = [
    ('168463', 'Шпинат отварной', '23', '2.97', '0.26', '3.75'),
    ('169229', 'Баклажан отварной', '35', '0.83', '0.23', '8.73'),
    ('169967', 'Брокколи отварная', '35', '2.38', '0.41', '7.18'),
    ('170001', 'Лук репчатый отварной', '44', '1.36', '0.19', '10.15'),
    ('170110', 'Перец красный сладкий отварной', '28', '0.92', '0.2', '6.7'),
    ('170394', 'Морковь отварная', '35', '0.76', '0.18', '8.22'),
    ('170397', 'Цветная капуста отварная', '23', '1.84', '0.45', '4.11'),
]


def seed(apps, schema_editor):
    alias = schema_editor.connection.alias
    foods = apps.get_model("nutrition", "Food").objects.using(alias)
    details = apps.get_model("studio", "FoodDetail").objects.using(alias)
    for fdc_id, name, kcal, protein, fat, carbs in VEGETABLES:
        food, _ = foods.get_or_create(
            owner=None, source=f"https://fdc.nal.usda.gov/portal-data/external/{fdc_id}",
            defaults=dict(name=name, kcal=kcal, protein=protein, fat=fat, carbs=carbs),
        )
        alias_name = name.replace("отварная", "варёная").replace("отварной", "варёный")
        details.get_or_create(food_id=food.pk, defaults=dict(
            category="Овощи", state="отварной, без соли", aliases=alias_name,
            search_text=f"{name} {alias_name} варёные овощи без соли".casefold().replace("ё", "е"),
        ))

    favorites = apps.get_model("nutrition", "Favorite")
    for p in apps.get_model("studio", "Profile").objects.using(alias).iterator():
        names = p.answers.get("likes", [])
        if names:
            ids = foods.filter(Q(owner=None) | Q(owner_id=p.user_id), name__in=names).values_list("pk", flat=True)
            favorites.objects.using(alias).bulk_create(
                [favorites(user_id=p.user_id, food_id=i) for i in ids], ignore_conflicts=True
            )


class Migration(migrations.Migration):
    dependencies = [("studio", "0003_profile_avatar")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
