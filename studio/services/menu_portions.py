"""Serving sizes for one person, shared by local and AI-generated menus."""
from collections import defaultdict
from math import floor

from studio.kitchen import normalized, portion, sum_rows
from studio.services.common import Problem

# Recipe design limits in grams, including anything served alongside the dish.
MAX_GRAMS = {"breakfast": 450, "snack": 300}
WEIGHTS = {"breakfast": 0.85, "snack": 0.45}
CATEGORY_LIMITS = {
    "Мясо и птица": 200, "Рыба и морепродукты": 200, "Крупы и злаки": 250,
    "Хлеб и выпечка": 100, "Орехи и семена": 30, "Яйца": 160, "Бобовые": 230,
}
# Ready-to-eat options from the filtered public catalog only.
SIDES = {
    "Хлеб цельнопшеничный": 60, "Хлеб ржаной": 60,
    "Моцарелла из частично обезжиренного молока": 50,
    "Семена тыквы, очищенные, сушёные": 20,
    "Миндаль": 25, "Орех грецкий": 20,
    "Шоколад тёмный, 70–85% какао": 20,
    "Банан, свежий": 100,
}


def max_grams(key):
    return MAX_GRAMS.get(key, 550)


def energy_shares(meals, kcal):
    total = sum(WEIGHTS.get(key, 1) for key in meals)
    return {key: kcal * WEIGHTS.get(key, 1) / total for key in meals}


def ready_sides(catalog):
    return {f["id"]: (f, SIDES[f["name"]]) for f in catalog
            if not f["private"] and f["name"] in SIDES}


def _group(food):
    name = normalized(food["name"])
    for prefix, grams in (("масло", 15), ("корица", 3), ("мед", 20), ("сахар", 15),
                          ("джем", 25), ("шоколад", 30), ("моцарелла", 60)):
        if name.startswith(prefix):
            return prefix, grams
    if "хлопья" in name or (food["category"] == "Крупы и злаки" and "сух" in name):
        return "dry_grains", 100
    category = food["category"]
    if category in CATEGORY_LIMITS:
        return category, CATEGORY_LIMITS[category]
    return food["id"], 250


def fit_portion(key, items, *, reserve=0):
    """Cap dense ingredients as a group, then scale the plate to fit its slot."""
    amounts = defaultdict(int)
    foods = {}
    for food, grams in items:
        foods[food["id"]] = food
        amounts[food["id"]] += grams

    def limit_total(ids, limit):
        total = sum(amounts[i] for i in ids)
        if total > limit:
            # Reserve one gram per row so small ingredients survive rounding.
            if len(ids) > limit:
                raise Problem("Слишком много ингредиентов одной группы. Составьте меню ещё раз.", 502)
            scale = (limit - len(ids)) / (total - len(ids))
            for i in ids:
                amounts[i] = 1 + floor((amounts[i] - 1) * scale)

    groups = defaultdict(list)
    for food_id, food in foods.items():
        groups[_group(food)].append(food_id)
    for (_, limit), ids in groups.items():
        limit_total(ids, limit)
    limit_total(foods, max_grams(key) - reserve)
    return [(foods[i], grams) for i, grams in amounts.items()]


def nutrients(items):
    return sum_rows([portion(food["per100"], grams / 100) for food, grams in items])


def with_side(key, items, side, target):
    """Add one ready food only when it reduces a meaningful calorie gap."""
    food, grams = side
    if any(f["id"] == food["id"] or _group(f)[0] == _group(food)[0] for f, _ in items):
        return None
    kcal = nutrients(items)["kcal"]
    if target - kcal < max(75, 0.12 * target):
        return None
    combined = fit_portion(key, items, reserve=grams) + [side]
    if abs(target - nutrients(combined)["kcal"]) >= target - kcal:
        return None
    return combined
