"""Structured menu settings, shared by profile editing and generation."""
from django.utils import timezone

from studio.meals import meal_options
from studio.services.common import Problem, choice, iso_day, number
from studio.services.targets import manual

DRINKS = ("Латте", "Капучино", "Американо", "Цикорий", "Матча-латте", "Какао")
BUDGETS = ("До 7 000 ₽", "7 000–10 000 ₽", "10 000–13 000 ₽", "Без ограничения")
FREQUENCIES = ("1 раз в день", "2 раза в день", "3 раза в день", "1 раз в неделю", "2 раза в неделю")


def validate_setup(data, answers):
    if not isinstance(data, dict):
        raise Problem("Проверьте параметры меню.")

    def many(key, options, low=0, high=6):
        items = data.get(key, [])
        if (not isinstance(items, list) or not low <= len(items) <= high
                or any(not isinstance(i, str) or i not in options for i in items)
                or len(items) != len(set(items))):
            raise Problem("Проверьте выбранные варианты.")
        return items

    def count(key, low, high):
        return number(data.get(key), low, high, "Количество", integer=True)

    days = data.get("days")
    if not isinstance(days, list) or not 1 <= len(days) <= 7:
        raise Problem("Выберите хотя бы один день готовки.")
    days = sorted({iso_day(day) for day in days})
    if any(not 0 <= (day - timezone.localdate()).days <= 7 for day in days):
        raise Problem("Обновите даты готовки.")
    result = {
        "days": [day.isoformat() for day in days],
        "meals": many("meals", meal_options(answers), 2),
        "adults": count("adults", 1, 12),
        "children": count("children", 0, 12),
        "repeat": count("repeat", 1, 3),
        "budget": choice(data.get("budget"), BUDGETS),
        "drinks": many("drinks", DRINKS),
        "targets": manual(data.get("targets")),
    }
    if result["drinks"]:
        result.update(frequency=choice(data.get("frequency"), FREQUENCIES), sugar=count("sugar", 0, 10))
    result.update(weight_goal(data, answers))
    return result


def weight_goal(data, answers):
    result = {}
    if answers.get("goal") in ("lose", "gain") and data.get("weightGoal") is not None:
        weight = number(data["weightGoal"], 30, 350, "Желаемый вес")
        pace = number(data.get("pace"), 0.2, 0.5, "Темп")
        sign = 1 if answers["goal"] == "gain" else -1
        if not answers.get("weight") or pace not in (0.2, 0.4, 0.5) or (weight - answers["weight"]) * sign <= 0:
            raise Problem("Проверьте направление цели и темп изменения веса.")
        result.update(weightGoal=weight, pace=pace)
    return result
