from nutrition.models import Entry


MEAL_LABELS = dict(Entry.Meal.choices)
MEAL_LABELS.update({f"meal{n}": f"Приём пищи {n}" for n in range(5, 17)})


def meal_options(answers):
    count = answers.get("meals") or 4
    return dict(list(MEAL_LABELS.items())[:count])
