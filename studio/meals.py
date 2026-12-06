from nutrition.models import Entry


MEAL_LABELS = dict(Entry.Meal.choices)
MEAL_LABELS.update({f"meal{n}": f"Приём пищи {n}" for n in range(5, 17)})


def meal_options(answers, recorded=()):
    count = answers.get("meals") or 4
    names = answers.get("mealNames", {})
    visible = set(list(MEAL_LABELS)[:count]).union(recorded)
    return {key: names.get(key, label) for key, label in MEAL_LABELS.items() if key in visible}
