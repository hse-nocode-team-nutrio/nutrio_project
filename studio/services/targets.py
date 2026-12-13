from studio.services.common import Problem, number

KEYS = ("kcal", "protein", "fat", "carbs")
ACTIVITY = (1.2, 1.375, 1.55, 1.725, 1.9)


def macro_targets(energy):
    return {
        "protein": round(energy * 0.2 / 4),
        "fat": round(energy * 0.3 / 9),
        "carbs": round(energy * 0.5 / 4),
    }


def estimate(a):
    if a.get("sex") not in ("female", "male") or not 19 <= a.get("age", 0) <= 78:
        return {}
    bmr = 10 * a["weight"] + 6.25 * a["height"] - 5 * a["age"] + (5 if a["sex"] == "male" else -161)
    energy = bmr * ACTIVITY[a["activity"]]
    if not 1200 <= energy <= 5000:
        return {}
    return {
        "bmr": round(bmr, 1),
        "tdee": round(energy, 1),
        "kcal": round(energy),
        **macro_targets(energy),
    }


def manual(values):
    if values is not None and not isinstance(values, dict):
        raise Problem("Проверьте значения целей.")
    if not values or all(values.get(k) in (None, "") for k in KEYS):
        return {}
    return {
        k: number(values.get(k), 1200 if k == "kcal" else 1, 10000 if k == "kcal" else 1500, label)
        for k, label in zip(KEYS, ("Калорийность", "Белки", "Жиры", "Углеводы"))
    }
