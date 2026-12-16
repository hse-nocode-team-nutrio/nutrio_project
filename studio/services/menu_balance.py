"""Balance a day's energy after portion limits, without another model call."""
from itertools import combinations

from studio.kitchen import normalized, sum_rows
from studio.meals import selected_snacks
from studio.services.catalog_menu import matches
from studio.services.menu_portions import fit_portion, nutrients
from studio.services.targets import KEYS

ENERGY_TOLERANCE = 0.02
MACRO_TOLERANCE = 0.15

# Ingredients are ready to eat. Amounts are for the largest version of each snack.
SNACKS = [
    ("Яблоко", [("Яблоко с", 200)], "Вымойте яблоко и нарежьте дольками."),
    ("Голубика", [("Голубика,", 140)], "Промойте ягоды и дайте воде стечь."),
    ("Банан", [("Банан,", 160)], "Очистите банан перед подачей."),
    ("Груша с миндалём", [("Груша,", 190), ("Миндаль", 30)], "Нарежьте грушу и подайте с миндалём."),
    ("Йогурт с малиной", [("Йогурт греческий", 200), ("Малина,", 100)], "Добавьте промытые ягоды в йогурт."),
    ("Творог с бананом и орехами", [("Зернёный творог", 150), ("Банан,", 120), ("Орех грецкий", 30)],
     "Нарежьте банан кружочками, смешайте с творогом и посыпьте орехами."),
    ("Банан с тёмным шоколадом и миндалём", [("Банан,", 140), ("Шоколад тёмный", 25), ("Миндаль", 25)],
     "Поломайте шоколад на кусочки и подайте с бананом и миндалём."),
    ("Хлеб с авокадо и семечками", [("Хлеб цельнопшеничный", 90), ("Авокадо,", 100), ("Семена тыквы", 20)],
     "Разомните авокадо вилкой, распределите по хлебу и посыпьте семечками."),
    ("Пита с моцареллой и томатами", [("Пита белая", 95), ("Моцарелла", 60), ("Помидор", 105)],
     "Разрежьте питу и наполните ломтиками моцареллы и томатов."),
    ("Сэндвич с тунцом и огурцом", [("Хлеб ржаной", 95), ("Тунец,", 100), ("Огурец", 75)],
     "Слейте жидкость из банки тунца, выложите рыбу и ломтики огурца на хлеб."),
    ("Пита с авокадо и тофу", [("Пита белая", 100), ("Авокадо,", 100), ("Тофу", 100)],
     "Нарежьте готовый тофу и авокадо ломтиками, наполните ими питу."),
    ("Фруктовый боул с семечками", [("Манго,", 125), ("Банан,", 145), ("Семена тыквы", 30)],
     "Нарежьте фрукты, перемешайте и посыпьте семечками."),
    ("Хлеб с бананом и шоколадом", [("Хлеб цельнопшеничный", 100), ("Банан,", 140), ("Шоколад тёмный", 25)],
     "Разомните банан на хлебе и посыпьте кусочками шоколада."),
    ("Огурец с авокадо и кунжутом", [("Огурец", 125), ("Авокадо,", 140), ("Кунжут,", 25)],
     "Нарежьте огурец и авокадо кубиками, посыпьте кунжутом."),
]


# Only considered if two snacks still leave a substantial shortfall.
QUICK_DISHES = [
    ("Салат с нутом, авокадо и питой",
     [("Нут,", 185), ("Авокадо,", 135), ("Пита белая", 90), ("Семена тыквы", 25), ("Помидор", 100)],
     "Смешайте готовый нут с нарезанными авокадо и томатом, посыпьте семечками. Подайте с питой."),
    ("Салат с тунцом, фасолью и хлебом",
     [("Тунец,", 100), ("Красная фасоль", 160), ("Хлеб ржаной", 90), ("Авокадо,", 120), ("Огурец", 75)],
     "Слейте жидкость из банки тунца. Добавьте готовую фасоль, огурец и авокадо. Подайте с хлебом."),
    ("Салат из тофу с авокадо и семечками",
     [("Тофу", 190), ("Авокадо,", 165), ("Семена тыквы", 30), ("Помидор", 115), ("Масло оливковое", 10)],
     "Нарежьте готовый тофу, авокадо и помидор кубиками. Заправьте маслом и посыпьте семечками."),
]
QUICK_NAMES = {name for name, _, _ in QUICK_DISHES}


def day_totals(menu, targets):
    meals = menu["meals"] + selected_snacks(menu)
    totals = sum_rows([meal["totals"] for meal in meals])
    within = all(abs(totals[k] - targets[k]) <= targets[k] * (
        ENERGY_TOLERANCE if k == "kcal" else MACRO_TOLERANCE
    ) for k in KEYS)
    return totals, within


def _available(catalog, answers, meals, recipes):
    used = [{i["foodId"] for i in meal["ingredients"] if i["foodId"] != meal.get("sideId")}
            for meal in meals]
    for name, recipe, step in recipes:
        if any(matches(v, normalized(name)) for v in answers.get("dislikes", [])):
            continue
        items = []
        for prefix, grams in recipe:
            food = next((f for f in catalog if not f["private"] and f["name"].startswith(prefix)), None)
            if food is None:
                break
            items.append((food, grams))
        if len(items) != len(recipe) or {f["id"] for f, _ in items} in used:
            continue
        text = normalized(name + " " + " ".join(f["name"] for f, _ in items))
        liked = any(matches(v, text) for v in answers.get("likes", []))
        yield name, items, step, nutrients(items)["kcal"], liked


def snack_options(catalog, answers, meals, targets):
    """Rank the shortest no-cook combinations that can cover the gap."""
    totals = sum_rows([m["totals"] for m in meals])
    gap = targets["kcal"] - totals["kcal"]
    if gap <= targets["kcal"] * ENERGY_TOLERANCE:
        return []
    choices = list(_available(catalog, answers, meals, SNACKS))
    dishes = list(_available(catalog, answers, meals, QUICK_DISHES))
    ranked = []
    # Try snacks first. A full dish is optional and appears at most once.
    def with_dish(count):
        for dish in dishes:
            for snacks in combinations(choices, count):
                yield (dish, *snacks)

    for variants in (combinations(choices, 1), combinations(choices, 2),
                     with_dish(0), with_dish(1), with_dish(2)):
        for combo in variants:
            capacity = sum(option[3] for option in combo)
            if capacity <= 0 or gap < capacity * 0.32:
                continue
            scale = min(1, gap / capacity)
            extras = []
            for name, items, step, _, _ in combo:
                key = "main" if name in QUICK_NAMES else "snack"
                sized = fit_portion(key, [(f, round(g * scale)) for f, g in items])
                extras.append((name, sized, step, nutrients(sized)))
            combined = sum_rows([totals] + [e[3] for e in extras])
            error = abs(targets["kcal"] - combined["kcal"])
            if error >= gap:
                continue
            macro_error = sum(abs(combined[k] / targets[k] - 1) for k in KEYS[1:])
            score = error + min(30, 20 * macro_error) - 4 * sum(opt[4] for opt in combo)
            ranked.append((score, error, extras))
        # Do not add more preparation once this group can hit the target.
        if any(error <= targets["kcal"] * ENERGY_TOLERANCE for _, error, _ in ranked):
            break
    if not ranked:
        return []
    best = min(error for _, error, _ in ranked)
    return [extras for _, error, extras in sorted(ranked, key=lambda x: x[0])
            if error <= max(best, targets["kcal"] * ENERGY_TOLERANCE)][:3]
