from nutrition.models import Entry


MEAL_LABELS = dict(Entry.Meal.choices)
MEAL_LABELS.update({f"meal{n}": f"Приём пищи {n}" for n in range(5, 17)})


def meal_options(answers, recorded=()):
    count = answers.get("meals") or 4
    names = answers.get("mealNames", {})
    visible = set(list(MEAL_LABELS)[:count]).union(recorded)
    return {key: names.get(key, label) for key, label in MEAL_LABELS.items() if key in visible}


def selected_snacks(menu):
    options = menu.get("snackOptions", [])
    index = menu.get("snackIndex", -1)
    return options[index] if 0 <= index < len(options) else []
