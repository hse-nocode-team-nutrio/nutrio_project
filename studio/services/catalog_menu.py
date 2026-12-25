"""Daily menus using the food catalog when no model is available."""
from heapq import nsmallest
from random import random

from studio.kitchen import normalized
from studio.services.common import Problem
from studio.services.menu_portions import energy_shares, fit_portion, nutrients, with_side
from studio.services.targets import KEYS

# Match the seeded catalog by name, never by database-specific primary keys.
# Meal kind, title, ingredients in grams for one serving, card for a matching dish.
DISHES = [
    ("breakfast", "Овсянка с бананом и ягодами", [("Овсяная каша", 240), ("Банан,", 100), ("Голубика,", 50), ("Орех грецкий", 20)], 1),
    ("breakfast", "Тост с авокадо", [("Хлеб цельнопшеничный", 90), ("Авокадо,", 100), ("Помидор", 80)], 3),
    ("breakfast", "Пшённая каша с яблоком", [("Пшено,", 210), ("Яблоко", 100), ("Семена тыквы", 15)], 24),
    ("breakfast", "Яйца с тостом и овощами", [("Яйцо куриное, вкрутую", 110), ("Хлеб ржаной", 80), ("Авокадо,", 60), ("Огурец", 80)], 25),
    ("breakfast", "Творог с малиной", [("Зернёный творог", 200), ("Малина,", 70), ("Банан,", 95)], 26),
    ("main", "Лосось с брокколи", [("Лосось", 160), ("Брокколи отварная", 180), ("Рис бурый", 130)], 12),
    ("main", "Курица с рисом и овощами", [("Куриная грудка", 140), ("Рис белый", 200), ("Морковь отварная", 100), ("Масло оливковое", 9)], 13),
    ("main", "Паста с томатами", [("Макароны", 230), ("Помидор", 140), ("Базилик", 8), ("Масло оливковое", 12)], 14),
    ("main", "Гречка с грибами", [("Гречка,", 250), ("Шампиньоны", 150), ("Масло оливковое", 14)], 17),
    ("main", "Боул с тофу и рисом", [("Тофу", 120), ("Рис бурый", 180), ("Огурец", 80), ("Авокадо,", 65)], 19),
    ("main", "Салат с креветками", [("Креветки", 160), ("Авокадо,", 110), ("Салат ромэн", 80), ("Киноа,", 140)], 20),
    ("main", "Нут с овощами", [("Нут,", 210), ("Морковь отварная", 90), ("Помидор", 100), ("Масло оливковое", 10)], 27),
    ("main", "Чечевица с рисом", [("Чечевица,", 160), ("Рис белый", 150), ("Перец красный", 100), ("Масло оливковое", 10)], 28),
    ("main", "Индейка с гречкой", [("Грудка индейки", 140), ("Гречка,", 190), ("Брокколи отварная", 90), ("Масло оливковое", 10)], 29),
    ("main", "Фасоль с перловкой", [("Красная фасоль", 150), ("Крупа перловая", 150), ("Морковь отварная", 120), ("Масло оливковое", 10)], 30),
    ("snack", "Фруктовый салат", [("Киви", 60), ("Банан,", 100), ("Манго,", 90), ("Клубника,", 60)], 10),
    ("snack", "Груша с миндалём", [("Груша,", 150), ("Миндаль", 25)], 31),
    ("snack", "Йогурт с голубикой", [("Йогурт греческий", 180), ("Голубика,", 70), ("Семена тыквы", 10)], 32),
    ("main", "Треска с картофелем и огурцом", [("Треска", 160), ("Картофель,", 230), ("Огурец", 90), ("Масло оливковое", 10)], 33),
    ("main", "Киноа с овощами и авокадо", [("Киноа,", 180), ("Брокколи отварная", 100), ("Авокадо,", 80), ("Помидор", 80)], 34),
    ("main", "Курица с пастой и томатами", [("Куриная грудка", 140), ("Макароны", 190), ("Помидор", 85), ("Масло оливковое", 10)], 35),
]

GROUPS = {
    "пшеница": ("пшениц", "пшенич"), "молоко": ("творог", "кефир", "йогурт", "моцарелла"),
    "рыба": ("лосось", "тунец", "треска"), "морепродукты": ("кревет", "мидии"),
    "грибы": ("шампиньон",), "орехи": ("миндаль", "орех"), "яйца": ("яйц",),
    "томаты": ("помидор",), "курица": ("курин",), "индейка": ("индейки",),
    "глютен": ("пшениц", "хлеб", "перлов", "овсян", "пита "),
    "лактоза": ("молоко",), "бобовые": ("фасоль", "нут,", "чечевиц", "соя", "горох"),
    "красное мясо": ("говяж", "свин"), "свинина": ("свиная",), "баклажаны": ("баклажан",),
    "болгарский перец": ("перец",), "свежие помидоры": ("помидор",),
    "киноа и булгур": ("киноа", "булгур"), "кофеин": ("кофе", "чай,"),
}


def matches(value, text):
    token = normalized(value)
    if token == "сыр":
        return "сыр" in text.split() or "моцарелла" in text
    return any(part in text for part in (token, *GROUPS.get(token, ())))


def permitted(item, answers):
    diet = answers.get("diet")
    category = item["category"]
    text = normalized(" ".join([item["name"], *item["allergens"]]))
    meat = category == "Мясо и птица" or any(word in text for word in (
        "куриц", "куриная грудка", "индейк", "свинин", "говядин", "баранин", "бекон", "ветчин"
    ))
    seafood = category == "Рыба и морепродукты" or matches("рыба", text) or matches("морепродукты", text)
    if diet in ("Веганское", "Вегетарианское", "Пескетарианское") and meat:
        return False
    if diet in ("Веганское", "Вегетарианское") and seafood:
        return False
    if diet == "Веганское" and (category in ("Молочные продукты", "Яйца") or any(
        word in text for word in ("мед", "молок", "яйц", "творог", "йогурт", "сметан", "сливки")
    ) or matches("сыр", text)):
        return False
    return not any(matches(v, text) for key in ("allergens", "dislikes", "nevers") for v in answers.get(key, []))


def matching_dishes(catalog, answers, original):
    """Offer familiar combinations made entirely of permitted ingredients."""
    for kind, name, ingredients, photo in DISHES:
        if any(m["name"] == name for m in original):
            continue
        items = []
        for prefix, grams in ingredients:
            item = next((f for f in catalog if not f["private"] and f["name"].startswith(prefix)), None)
            if not item:
                break
            items.append((item, grams))
        if len(items) != len(ingredients) or any(matches(v, normalized(name)) for v in answers.get("dislikes", []) + answers.get("nevers", [])):
            continue
        yield kind, name, items, photo


# Dish IDs match the catalog above. Only offer pairings that need no cooking.
SWEET = {1, 10, 24, 26, 31, 32}
NO_COOK = {10, 26, 31, 32}
QUICK = {1, 3, 14, 25, 27, 35}


def _quick_meals(catalog, answers, original):
    """Combine compatible fillings and bases, including dishes outside the swipe deck."""
    bases = [
        ("Пита", "Пита белая", 90, "Разрежьте питу и наполните её начинкой."),
        ("Сэндвич", "Хлеб цельнопшеничный", 85, "Выложите начинку между ломтиками хлеба."),
        ("Боул", "Рис бурый", 160, "Выложите начинку поверх готового бурого риса."),
    ]
    fillings = [
        ("тунцом", "Тунец,", 110), ("тофу", "Тофу", 120),
        ("курицей", "Куриная грудка", 120), ("нутом", "Нут,", 135),
    ]
    public = [f for f in catalog if not f["private"]]
    for base, prefix, grams, step in bases:
        for label, protein, amount in fillings:
            name = f"{base} с {label} и авокадо"
            if name in original or any(matches(v, normalized(name)) for v in answers.get("dislikes", []) + answers.get("nevers", [])):
                continue
            items = []
            for part, weight in [(prefix, grams), (protein, amount), ("Авокадо,", 80), ("Огурец", 70)]:
                food = next((f for f in public if f["name"].startswith(part)), None)
                if food is None:
                    break
                items.append((food, weight))
            if len(items) == 4:
                steps = [f"Нарежьте авокадо и огурец. Смешайте с {label}.", step]
                yield ("main", name, items, None), steps


def _options(key, candidates, answers, target, sides, recent, quick):
    kind = key if key in ("breakfast", "snack") else "main"
    matching = [dish for dish in candidates if dish[0] == kind]
    budget = answers.get("menuSetup", {}).get("budget")
    for _, name, recipe, photo in matching or candidates:
        text = normalized(name + " " + " ".join(f["name"] for f, _ in recipe))
        cost = -min(1.8, sum(matches(v, text) for v in answers.get("likes", [])) * 1.5)
        if budget == "До 7 000 ₽" and any(v in text for v in ("кревет", "лосось", "авокадо", "манго")):
            cost += 2
        if photo not in NO_COOK and name not in quick:
            cost += 0.1 if photo in QUICK else 0.3
        cost += (0.85 if name in recent else 0) + random() * 0.3
        scale = max(0.65, min(1.25, target / nutrients(recipe)["kcal"]))
        items = fit_portion(key, [(f, round(g * scale)) for f, g in recipe])
        raw = {"key": key, "name": name, "ingredients": [
            {"foodId": f["id"], "grams": grams} for f, grams in items
        ]}
        if name in quick:
            raw["steps"] = quick[name]
        yield raw, nutrients(items), cost
        prefixes = ("Шоколад", "Миндаль", "Орех", "Банан") if photo in SWEET else (
            "Хлеб", "Моцарелла", "Семена тыквы")
        if photo in (14, 35):
            prefixes = ("Моцарелла",)
        for side_id, side in sides.items():
            if side[0]["name"].startswith(prefixes):
                combined = with_side(key, items, side, target)
                if combined:
                    yield {**raw, "sideId": side_id}, nutrients(combined), cost + 0.18


def local_menu(candidates, answers, meals, targets, sides, recent=(), catalog=(), original=()):
    """Compare bounded portions across the day, retaining a few good partial menus."""
    candidates = list(candidates)
    quick = {}
    for dish, steps in _quick_meals(catalog, answers, original):
        candidates.append(dish)
        quick[dish[1]] = steps
    shares = energy_shares(meals, targets["kcal"])
    repeat = answers.get("menuSetup", {}).get("repeat", 1)
    plans = [(0, 0, [], dict.fromkeys(KEYS, 0))]
    fraction = 0
    for key, target in shares.items():
        options = list(_options(key, candidates, answers, target, sides, recent, quick))
        fraction += target / targets["kcal"]
        ranked = []
        for _, cost, chosen, totals in plans:
            names = [meal["name"] for meal in chosen]
            for meal, values, penalty in options:
                count = names.count(meal["name"])
                if count >= repeat:
                    continue
                updated = {k: totals[k] + values[k] for k in KEYS}
                # Score actual portions, including any ready-to-eat addition.
                error = {k: abs(updated[k] / targets[k] - fraction) for k in KEYS}
                fit = 12 * error["kcal"] + sum(2 * error[k] for k in KEYS[1:])
                # Prefer a different garnish and avoid repeating the same extra.
                overlap = sum(bool({i["foodId"] for i in meal["ingredients"] if i["grams"] >= 120}
                                   & {i["foodId"] for i in old["ingredients"] if i["grams"] >= 120})
                              for old in chosen)
                same_side = meal.get("sideId") and any(old.get("sideId") == meal["sideId"] for old in chosen)
                score = cost + penalty + count * 2 + overlap * 0.35 + (0.25 if same_side else 0)
                if key == meals[-1]:
                    fit += sum(max(0, delta - 0.15) * 5 for delta in error.values())
                ranked.append((fit + score, score, chosen + [meal], updated))
        if not ranked:
            raise Problem("В локальном каталоге не хватает подходящих блюд для этих условий.")
        plans = nsmallest(48, ranked, key=lambda row: row[0])
    return {"meals": plans[0][2]}
