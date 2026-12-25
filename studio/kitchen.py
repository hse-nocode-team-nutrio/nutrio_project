from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Case, Exists, F, IntegerField, OuterRef, Prefetch, Q, Value, When
from django.shortcuts import get_object_or_404
from django.utils import timezone

from nutrition.forms import LabelForm
from nutrition.models import Favorite, Food
from studio.meals import MEAL_LABELS, meal_options, selected_snacks
from studio.models import FoodDetail, Log, MenuGeneration, Recipe
from studio.services.common import (
    Problem,
    body,
    choice,
    endpoint,
    event,
    iso_day,
    number,
    once,
    profile,
    title,
)
from studio.services.targets import KEYS, plan
from studio.services.biotin import catalog_micros
from studio.services import micros

CATEGORIES = (
    "Мясо и птица",
    "Рыба и морепродукты",
    "Овощи",
    "Фрукты и ягоды",
    "Крупы и злаки",
    "Молочные продукты",
    "Яйца",
    "Бобовые",
    "Орехи и семена",
    "Хлеб и выпечка",
    "Напитки",
    "Десерты",
    "Готовые блюда",
    "Фастфуд и снеки",
    "Другие продукты",
)


def normalized(s):
    return s.casefold().replace("ё", "е")


def stem(word):
    """Отрезает окончание, чтобы «гречку», «гречка» и «гречкой» находили одно и то же."""
    if len(word) >= 6:
        return word[:-2]
    if len(word) == 5:
        return word[:-1]
    return word


def word_start(text_field, part):
    """Часть слова должна стоять в начале какого-нибудь слова: «кола» не найдёт «шоколад»."""
    cond = Q(**{f"{text_field}__startswith": part})
    for sep in (" ", "(", "-", "«", '"'):
        cond |= Q(**{f"{text_field}__contains": sep + part})
    return cond


def search(foods, q):
    if not q:
        return foods, False
    # Короткие слова вроде «с», «и», «в» не помогают искать.
    words = [w for w in q.replace(",", " ").split() if len(w) > 1][:6] or [q]
    cond = Q()
    for w in words:
        cond &= word_start("detail__search_text", stem(w))
    matched = foods.filter(cond)
    if not matched.exists():
        # Запасной вариант: совпадение в любом месте названия.
        matched = foods.filter(Q(detail__search_text__contains=q) | Q(name__icontains=q))
    foods = matched.annotate(
        rank=Case(
            When(detail__search_text__startswith=stem(words[0]), then=Value(0)),
            default=Value(1),
            output_field=IntegerField(),
        )
    )
    return foods, True


def portion(values, factor):
    result = {k: round(values[k] * factor, 8) for k in KEYS}
    if "micros" in values:
        result["micros"] = micros.scale(values["micros"], factor)
    return result


def sum_rows(rows):
    result = {k: round(sum(row[k] for row in rows), 8) for k in KEYS}
    if not rows or any("micros" in row for row in rows):
        result["micros"] = micros.combine(row["micros"] for row in rows if "micros" in row)
    return result


def rows_weight(rows):
    """Сумма весов ингредиентов: так считаем вес блюда, если готовое блюдо не взвешивали."""
    total = sum(float(row.get("grams") or 0) for row in rows)
    return total if total > 0 else None


def food_dict(f):
    meta = getattr(f, "detail", None)
    nutrients, biotin_source = catalog_micros(f, meta.micros if meta else {})
    return {
        "id": f.pk,
        "name": f.name,
        "per100": {k: float(getattr(f, k)) for k in KEYS},
        "micros": nutrients,
        "biotinSource": biotin_source,
        "source": f.source,
        "category": meta.category if meta else CATEGORIES[-1],
        "state": meta.state if meta else "",
        "aliases": meta.aliases if meta else "",
        "allergens": meta.allergens if meta else [],
        "private": bool(f.owner_id),
        "favorite": getattr(f, "fav", False),
    }


@endpoint("GET", "POST", onboarding=True)
def catalog(req):
    foods = Food.available(req.user).select_related("detail")
    if req.method == "GET":
        if req.GET.get("filter") == "preferences":
            # Autocomplete only needs names and search metadata, not full recipes or nutrition.
            names = foods.values("name", category=F("detail__category"), aliases=F("detail__aliases"))
            recipes = Recipe.objects.filter(user=req.user).order_by("-created").values_list("name", flat=True)
            return {"foods": list(names), "recipes": list(recipes)}
        foods = foods.annotate(fav=Exists(Favorite.objects.filter(user=req.user, food_id=OuterRef("pk"))))
        if req.GET.get("filter") == "pinned":
            return {"foods": [food_dict(f) for f in foods.filter(fav=True).order_by("name", "pk")]}
        if req.GET.get("id"):
            return food_dict(get_object_or_404(foods, pk=valid_id(req.GET["id"])))
        q = normalized(req.GET.get("q", "").strip())[:120]
        foods, ranked = search(foods, q)
        if category := req.GET.get("category"):
            foods = foods.filter(detail__category=category)
        if req.GET.get("filter") == "favorites":
            foods = foods.filter(fav=True)
        if req.GET.get("filter") == "recent":
            recent = {
                row.get("foodId")
                for log in Log.objects.filter(user=req.user).order_by("-created")[:40]
                for row in log.ingredients
            }
            foods = foods.filter(pk__in=[i for i in recent if i])
        order = ("-fav", "rank", "name", "pk") if ranked else ("-fav", "name", "pk")
        page = Paginator(foods.order_by(*order), 18).get_page(req.GET.get("page"))
        return {
            "foods": [food_dict(f) for f in page],
            "categories": CATEGORIES,
            "page": page.number,
            "pages": page.paginator.num_pages,
            "count": page.paginator.count,
        }
    d = body(req)
    if d.get("action") == "favorite":
        f = get_object_or_404(foods, pk=valid_id(d.get("id")))
        if d.get("value") is True:
            Favorite.objects.get_or_create(user=req.user, food=f)
        else:
            Favorite.objects.filter(user=req.user, food=f).delete()
        return {"ok": True}

    def save():
        form = LabelForm(d)
        if not form.is_valid():
            raise Problem(" ".join(str(msg) for errors in form.errors.values() for msg in errors))
        name = form.cleaned_data["name"]
        values = {k: form.cleaned_data[k] for k in KEYS}
        category = choice(d.get("category"), CATEGORIES)
        nutrients = micros.clean(d.get("micros", {}))
        f, created = Food.objects.get_or_create(owner=req.user, name=name, defaults=values)
        pin = d.get("action") == "pinIngredient"
        if not created and (not pin or food_dict(f)["micros"] != nutrients or any(getattr(f, k) != v for k, v in values.items())):
            raise Problem("У вас уже есть продукт с таким названием. Укажите другое название.")
        if created:
            FoodDetail.objects.create(food=f, micros=nutrients, category=category, search_text=normalized(f.name))
        if pin:
            Favorite.objects.get_or_create(user=req.user, food=f)
            f.fav = True
        return food_dict(f)

    return once(req, d, save)


def valid_id(value):
    return number(value, 1, 2**53 - 1, "Идентификатор", integer=True)


def composition(user, d):
    rows = d.get("ingredients")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 150:
        raise Problem("Добавьте от 1 до 150 ингредиентов.")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise Problem("Проверьте ингредиенты.")
        grams = number(row.get("grams"), 0.01, 50000, "Вес ингредиента")
        nutrients = {}
        if row.get("foodId") and not row.get("override"):
            f = get_object_or_404(Food.available(user).select_related("detail"), pk=valid_id(row["foodId"]))
            item = food_dict(f)
            nutrients = item["micros"]
            name, per100, allergens, fid = f.name, item["per100"], item["allergens"], f.pk
        else:
            name, fid = title(row.get("name")), None
            per = row.get("per100", {})
            if not isinstance(per, dict):
                raise Problem("Укажите пищевую ценность ингредиента.")
            per100 = {
                k: number(per.get(k), 0, 1000 if k == "kcal" else 100, "Значение на 100 г") for k in KEYS
            }
            allergens = []
            if row.get("foodId"):
                f = get_object_or_404(
                    Food.available(user).select_related("detail"), pk=valid_id(row["foodId"])
                )
                item = food_dict(f)
                allergens, fid, nutrients = item["allergens"], f.pk, item["micros"]
        result.append(
            {
                "foodId": fid,
                "name": name,
                "grams": grams,
                "per100": per100,
                "override": bool(row.get("override")),
                "micros": nutrients,
                "totals": {**portion(per100, grams / 100), "micros": micros.from_food(nutrients, grams)},
                "allergens": allergens,
            }
        )
    return result, sum_rows([r["totals"] for r in result])


def revision(obj, d):
    if obj.revision != d.get("revision"):
        raise Problem("Запись изменилась в другой вкладке. Откройте актуальную версию.", 409)


def saved_guide(recipe):
    # Reuse the accepted menu, including menus saved before recipe cards existed.
    # An edited recipe may no longer correspond to the old preparation steps.
    for source in getattr(recipe, "source_menus", []):
        for meal in source.menu.get("meals", []) + selected_snacks(source.menu):
            if (recipe.portions == 1 and recipe.ingredients == meal["ingredients"]
                    and recipe.name == f"{meal['label']}. {meal['name']}"[:120]):
                return {k: meal.get(k) for k in ("name", "label", "steps", "photo", "sideId")}
    return None


def recipe_dict(r):
    return {
        "id": r.pk,
        "name": r.name,
        "ingredients": r.ingredients,
        "totals": r.totals,
        "portions": r.portions,
        "cookedWeight": r.cooked_weight,
        "dishWeight": r.cooked_weight or rows_weight(r.ingredients),
        "favorite": r.favorite,
        "revision": r.revision,
        "created": r.created.date().isoformat(),
    }


@endpoint("GET", "POST")
def recipes(req):
    qs = Recipe.objects.filter(user=req.user)
    if req.method == "GET":
        if req.GET.get("id"):
            return recipe_dict(get_object_or_404(qs, pk=valid_id(req.GET["id"])))
        menus = MenuGeneration.objects.filter(user=req.user, accepted=True).only("menu")
        qs = qs.prefetch_related(Prefetch("menu_generations", queryset=menus, to_attr="source_menus"))
        return {"recipes": [dict(recipe_dict(r), guide=saved_guide(r)) for r in qs.order_by("-favorite", "-created")]}
    d = body(req)

    def save():
        r = (
            get_object_or_404(qs.select_for_update(), pk=valid_id(d["id"]))
            if d.get("id")
            else Recipe(user=req.user)
        )
        if r.pk:
            revision(r, d)
            r.revision += 1
        if d.get("action") == "favorite" and r.pk:
            r.favorite = d.get("value") is True
        else:
            r.name = title(d.get("name"), "Название блюда")
            r.ingredients, r.totals = composition(req.user, d)
            r.portions = number(d.get("portions"), 1, 200, "Число порций", integer=True)
            r.cooked_weight = (
                number(d["cookedWeight"], 0.01, 100000, "Готовый вес")
                if d.get("cookedWeight") not in (None, "")
                else None
            )
            if not r.pk:
                event(req.user, "recipe_created")
            event(req.user, "recipe_saved")
        r.save()
        return recipe_dict(r)

    return once(req, d, save)


def log_dict(log):
    reference = dict(log.totals)
    reference.setdefault("micros", {"values": {}, "known": {}, "count": max(1, len(log.ingredients))})
    return {
        "id": log.pk,
        "name": log.name,
        "day": log.day.isoformat(),
        "meal": log.meal,
        "weight": log.weight,
        "amount": log.amount,
        "method": log.method,
        "reference": log.totals,
        "totals": portion(reference, log.amount),
        "ingredients": log.ingredients,
        "revision": log.revision,
        "time": timezone.localtime(log.created).strftime("%H:%M"),
    }


def day_data(user, day):
    start = day - timedelta(days=6)
    logs = [
        log_dict(record)
        for record in Log.objects.filter(user=user, day__range=(start, day)).order_by("created")
    ]
    today = [r for r in logs if r["day"] == day.isoformat()]
    recorded_meals = {r["meal"] for r in today}
    week = []
    for n in range(7):
        key = (start + timedelta(days=n)).isoformat()
        items = [r for r in logs if r["day"] == key]
        week.append({"day": key, "micros": micros.combine(r["totals"]["micros"] for r in items), "value": sum(r["totals"]["kcal"] for r in items) if items else None})
    return {
        "day": day.isoformat(),
        "logs": today,
        "totals": sum_rows([r["totals"] for r in today]),
        "week": week,
        **targets_for(profile(user)),
        "microTargets": micros.daily_targets(profile(user).micro_targets),
        "meals": meal_options(profile(user).answers, recorded_meals),
    }


def targets_for(p):
    """Норма для дневника. Если своя норма не сохранена, показываем оценку по анкете."""
    if p.targets:
        return {"targets": p.targets, "targetsSource": "profile"}
    guess = plan(p.answers)
    if guess:
        return {"targets": guess, "targetsSource": "estimate"}
    return {"targets": {}, "targetsSource": "none"}


@endpoint("GET", "POST")
def diary(req):
    if req.method == "GET":
        day = iso_day(req.GET["date"]) if req.GET.get("date") else timezone.localdate()
        return day_data(req.user, day)
    d = body(req)

    def save():
        action = d.get("action", "add")
        qs = Log.objects.select_for_update().filter(user=req.user)
        if action in ("edit", "delete", "copy"):
            log = get_object_or_404(qs, pk=valid_id(d.get("id")))
            revision(log, d)
            if action == "delete":
                log.delete()
                event(req.user, "food_log_deleted")
                return {"deleted": True}
            if action == "copy":
                log.pk, log.revision = None, 1
            else:
                log.revision += 1
        elif action == "add":
            if d.get("recipeId"):
                recipe = get_object_or_404(Recipe, user=req.user, pk=valid_id(d["recipeId"]))
                if d.get("recipeRevision") is not None and recipe.revision != d["recipeRevision"]:
                    raise Problem("Рецепт изменился. Откройте актуальную версию блюда.", 409)
                # Если готовое блюдо не взвешивали, его вес — сумма ингредиентов.
                dish_weight = recipe.cooked_weight or rows_weight(recipe.ingredients)
                log = Log(
                    user=req.user,
                    name=recipe.name,
                    method="recipe",
                    ingredients=recipe.ingredients,
                    totals=portion(recipe.totals, 1 / recipe.portions),
                    weight=dish_weight / recipe.portions if dish_weight else None,
                )
            else:
                rows, totals = composition(req.user, d)
                method = choice(d.get("method", "manual"), ("manual", "photo", "product"))
                if method == "product":
                    # Быстрое добавление одного продукта: только вес в граммах, без порций.
                    if len(rows) != 1 or not rows[0]["foodId"]:
                        raise Problem("Выберите один продукт из каталога.")
                    weight = number(rows[0]["grams"], 1, 5000, "Вес продукта")
                    name, portions = rows[0]["name"], 1
                else:
                    weight = (
                        number(d["weight"], 0.01, 100000, "Вес блюда")
                        if d.get("weight") not in (None, "")
                        else rows_weight(rows)
                    )
                    name = title(d.get("name"))
                    portions = number(d.get("portions", 1), 1, 200, "Порции", integer=True)
                log = Log(
                    user=req.user,
                    name=name,
                    method=method,
                    ingredients=rows,
                    totals=portion(totals, 1 / portions),
                    weight=weight / portions if weight else None,
                )
        else:
            raise Problem("Неизвестное действие.")
        allowed = meal_options(profile(req.user).answers)
        if action in ("edit", "copy") and log.meal in MEAL_LABELS:
            allowed[log.meal] = MEAL_LABELS[log.meal]
        log.day, log.meal = iso_day(d.get("day")), choice(d.get("meal"), allowed)
        log.amount = number(d.get("amount"), 0.001, 10000, "Количество порций")
        log.save()
        event(req.user, "food_log_updated" if action == "edit" else "food_log_saved")
        risks = {normalized(a) for a in profile(req.user).answers.get("allergens", [])}
        warned = sorted(
            {a for row in log.ingredients for a in row.get("allergens", []) if normalized(a) in risks}
        )
        return {"log": log_dict(log), "warnings": warned}

    return once(req, d, save)
