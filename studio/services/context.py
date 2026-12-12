import re
from collections import defaultdict
from datetime import timedelta

from django.db.models import Exists, OuterRef

from nutrition.models import Favorite, Food
from studio.kitchen import day_data, food_dict, normalized, portion, sum_rows
from studio.models import Log
from studio.services.common import profile


PERSONAL = re.compile(
    r"\b(?:мой|моя|моё|мои|моего|моей|моих|мне|меня|мной|я|личн\w*|персон\w*)\b"
    r"|дневник|мне осталось|сколько осталось"
    r"|(?:состав|подбер|собер|постро|сдела|предлож)\w*.{0,50}(?:меню|рацион|блюд|ужин|обед|завтрак)"
    r"|проанализируй|скорректируй|что приготовить",
    re.IGNORECASE,
)
CATALOG = re.compile(
    r"меню|рацион|приготов|подбер|собер|замен|скоррект|улучш|добав|убери|исключ"
    r"|что поесть|иде[яи]|блюд|продукт|ужин|обед|завтрак|перекус",
    re.IGNORECASE,
)
REQUEST_CATEGORIES = {
    "Рыба и морепродукты": re.compile(r"морепродукт|рыб|кревет|лосос|семг|тунц|треск|кальмар|мидии", re.I),
    "Овощи": re.compile(r"овощ|брокколи|морков|капуст|помидор|огурц|перц|шпинат", re.I),
    "Фрукты и ягоды": re.compile(r"фрукт|ягод|яблок|банан|апельсин|груш", re.I),
    "Крупы и злаки": re.compile(r"круп|греч|овсян|рис|киноа|булгур|злак", re.I),
    "Молочные продукты": re.compile(r"молоч|творог|йогурт|сыр|кефир", re.I),
    "Бобовые": re.compile(r"бобов|нут|чечевиц|фасол|горох", re.I),
    "Мясо и птица": re.compile(r"мяс|куриц|индейк|говядин|свинин", re.I),
}


def is_personal(question, previous=""):
    return bool(PERSONAL.search(question) or (previous and PERSONAL.search(previous)))


def wants_catalog(question):
    analysis_only = re.search(r"анализ|разбери|разбор|сколько|итог|показател", question, re.I)
    planning = re.search(r"меню|состав|подбер|замен|скоррект|улучш|приготов|добав|убери", question, re.I)
    return bool(CATALOG.search(question) and (planning or not analysis_only))


def compact_log(row):
    return {
        "day": row["day"],
        "meal": row["meal"],
        "name": row["name"],
        "weight_g": row["weight"],
        "servings": row["amount"],
        "totals": row["totals"],
        "ingredients": [
            {
                "foodId": item.get("foodId"),
                "name": item["name"],
                "grams": item["grams"],
                "totals": item["totals"],
            }
            for item in row["ingredients"]
        ],
    }


def week_context(user, day):
    start = day - timedelta(days=6)
    records = Log.objects.filter(user=user, day__range=(start, day)).order_by("day", "created")
    days = []
    for offset in range(7):
        current = start + timedelta(days=offset)
        entries = [row for row in records if row.day == current]
        days.append({
            "date": current.isoformat(),
            "has_logs": bool(entries),
            "totals": sum_rows([portion(row.totals, row.amount) for row in entries]),
            "entries": [
                {
                    "meal": row.meal,
                    "name": row.name,
                    "totals": portion(row.totals, row.amount),
                }
                for row in entries
            ],
        })
    return days


def allergy_conflict(food, answers):
    detail = getattr(food, "detail", None)
    declared = [normalized(value) for value in (detail.allergens if detail else [])]
    searchable = normalized(" ".join((food.name, detail.search_text if detail else "")))
    for value in answers.get("allergens", []):
        allergen = normalized(value).strip()
        if len(allergen) < 3:
            continue
        if allergen in searchable or any(allergen in item or item in allergen for item in declared):
            return True
    return False


def diet_conflict(category, answers):
    diet = answers.get("diet", "")
    if diet == "Веганское":
        return category in {"Мясо и птица", "Рыба и морепродукты", "Молочные продукты", "Яйца"}
    if diet == "Вегетарианское":
        return category in {"Мясо и птица", "Рыба и морепродукты"}
    if diet == "Пескетарианское":
        return category == "Мясо и птица"
    return False


def catalog_context(user, question, answers):
    foods = (
        Food.available(user)
        .select_related("detail")
        .annotate(fav=Exists(Favorite.objects.filter(user=user, food_id=OuterRef("pk"))))
        .order_by("name", "pk")
    )
    requested = {name for name, pattern in REQUEST_CATEGORIES.items() if pattern.search(question)}
    likes = [normalized(value) for value in answers.get("likes", [])]
    dislikes = [normalized(value) for value in answers.get("dislikes", [])]
    ranked = []
    for food in foods:
        item = food_dict(food)
        category = item["category"]
        searchable = normalized(" ".join((item["name"], item["aliases"])))
        if allergy_conflict(food, answers) or diet_conflict(category, answers):
            continue
        if any(len(value) > 2 and value in searchable for value in dislikes):
            continue
        score = (5 if category in requested else 0) + (3 if item["favorite"] else 0)
        score += sum(4 for value in likes if len(value) > 2 and value in searchable)
        ranked.append((score, item))
    groups = defaultdict(list)
    for score, item in sorted(ranked, key=lambda row: (-row[0], row[1]["name"], row[1]["id"])):
        groups[item["category"]].append((score, item))
    selected = []
    for category, rows in groups.items():
        selected.extend(rows[:10 if category in requested else 4])
    if len(selected) < 60:
        chosen = {item["id"] for _, item in selected}
        selected.extend((score, item) for score, item in ranked if item["id"] not in chosen)
    return [
        {
            "foodId": item["id"],
            "name": item["name"],
            "category": item["category"],
            "state": item["state"],
            "per100": item["per100"],
            "favorite": item["favorite"],
        }
        for _, item in selected[:60]
    ]


def build_personal_context(user, question, day):
    p = profile(user)
    answers = p.answers
    daily = day_data(user, day)
    data = {
        "profile": {
            "goal": answers.get("goal"),
            "diet": answers.get("diet"),
            "allergens": answers.get("allergens", []),
            "likes": answers.get("likes", []),
            "dislikes": answers.get("dislikes", []),
            "meal_count": answers.get("meals"),
            "targets": p.targets,
        },
        "selected_day": {
            "date": day.isoformat(),
            "totals": daily["totals"],
            "logs": [compact_log(row) for row in daily["logs"]],
        },
        "last_7_days": week_context(user, day),
        "data_rules": {
            "empty_day_means_no_records": True,
            "photo_estimates_are_approximate": True,
            "nutrients_tracked": ["kcal", "protein", "fat", "carbs"],
        },
    }
    if wants_catalog(question):
        data["available_foods"] = catalog_context(user, question, answers)
    return data
