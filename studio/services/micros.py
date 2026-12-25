"""Reporting units and FDA label reference values for the local nutrient preview."""
from studio.services.common import Problem, number

# Amounts use RAE, alpha-tocopherol, niacin equivalents and DFE respectively.
DEFINITIONS = {
    "fiber": ("Клетчатка", "г", 28),
    "a": ("A · ретиноловый эквивалент", "мкг RAE", 900),
    "c": ("C · аскорбиновая кислота", "мг", 90),
    "d": ("D · кальциферол", "мкг", 20),
    "e": ("E · альфа-токоферол", "мг", 15),
    "k": ("K · филлохинон", "мкг", 120),
    "b1": ("B1 · тиамин", "мг", 1.2),
    "b2": ("B2 · рибофлавин", "мг", 1.3),
    "b3": ("B3 · ниацин", "мг NE", 16),
    "b5": ("B5 · пантотеновая кислота", "мг", 5),
    "b6": ("B6 · пиридоксин", "мг", 1.7),
    "b7": ("B7 · биотин", "мкг", 30),
    "b9": ("B9 · фолаты", "мкг DFE", 400),
    "b12": ("B12 · кобаламин", "мкг", 2.4),
}


def daily_targets(overrides):
    """Use label reference values whenever a profile has no individual value."""
    return {key: overrides.get(key, reference) for key, (_, _, reference) in DEFINITIONS.items()}


def clean(values, *, targets=False):
    if not isinstance(values, dict) or values.keys() - DEFINITIONS.keys():
        raise Problem("Проверьте список нутриентов.")
    result = {}
    for key, raw in values.items():
        if raw is None or raw == "":
            continue
        label, unit, _ = DEFINITIONS[key]
        maximum = {"г": 100, "мг": 100000, "мкг": 100000000}[unit.split()[0]]
        value = number(raw, 0, maximum, label)
        if targets and value == 0:
            raise Problem(f"{label}: введите положительный ориентир или оставьте поле пустым.")
        result[key] = value
    return result


def from_food(values, grams):
    return {"count": 1, "known": {key: 1 for key in values},
            "values": {key: value * grams / 100 for key, value in values.items()}}


def scale(summary, factor):
    return {**summary, "values": {key: value * factor for key, value in summary["values"].items()}}


def combine(summaries):
    result = {"count": 0, "values": {}, "known": {}}
    for summary in summaries:
        result["count"] += summary["count"]
        for key, value in summary["values"].items():
            result["values"][key] = result["values"].get(key, 0) + value
            result["known"][key] = result["known"].get(key, 0) + summary["known"][key]
    return result
