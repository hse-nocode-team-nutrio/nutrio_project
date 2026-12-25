"""Biotin per 100 g edible portion, MEXT Standard Tables of Food Composition.
Each pairing refers to a comparable generic food with the same preparation.
"""
MEXT = {
    # USDA FDC ID -> MEXT item number, micrograms per 100 g
    "173944": ("07_07107_7", 1.4),  # banana, raw
    "169967": ("6_06264_7", 7.1),   # broccoli florets, boiled
    "171711": ("7_07124_7", 1.1),   # blueberries, raw
    "171284": ("13_13025_6", 2.5),  # plain whole-milk yogurt
    "168153": ("1_07054_7", 1.4),   # green kiwifruit, raw
    "173424": ("12_12005_7", 25.0), # whole hen's egg, boiled
}


def catalog_micros(food, values):
    prefix = "https://fdc.nal.usda.gov/portal-data/external/"
    pair = MEXT.get(food.source.removeprefix(prefix)) if food.source.startswith(prefix) else None
    if food.owner_id or "b7" in values or pair is None:
        return values, None
    item, amount = pair
    return {**values, "b7": amount}, f"https://fooddb.mext.go.jp/details/details.pl?ITEM_NO={item}&WEIGHT=100"
