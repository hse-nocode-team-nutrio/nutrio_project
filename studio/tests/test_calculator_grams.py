"""Проверки второй части доработки: каталог больше 1000 позиций, вес блюда по сумме
ингредиентов, запись в дневник по граммам и свой продукт из калькулятора."""
import json
from pathlib import Path
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase

from nutrition.models import Food
from studio.models import Log, Profile

HERE = Path(__file__).resolve().parents[1]
ANSWERS = {
    "name": "Анна", "sex": "female", "age": 25, "height": 165, "weight": 60,
    "activity": 1, "goal": "healthy", "allergens": [], "meals": 4,
}


def load(name):
    return json.loads((HERE / name).read_text("utf-8"))


class CatalogThousandTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("student")
        Profile.objects.create(user=self.user, complete=True, answers=dict(ANSWERS))
        self.client.force_login(self.user)

    def find(self, q):
        return [f["name"] for f in self.client.get("/api/foods", {"q": q}).json()["foods"]]

    def test_catalog_has_more_than_thousand_items_each_with_source(self):
        public = Food.objects.filter(owner=None)
        self.assertGreaterEqual(public.count(), 1000)
        rows = load("catalog_2026_more.json")
        self.assertGreaterEqual(len(rows), 700)
        for row in rows:
            food = public.get(name=row["name"])
            self.assertTrue(food.source.startswith("https://health-diet.ru/"), row["name"])
            self.assertTrue(hasattr(food, "detail"), row["name"])
            self.assertLessEqual(row["protein"] + row["fat"] + row["carbs"], 100.5, row["name"])
            self.assertLessEqual(row["kcal"], 900, row["name"])

    def test_new_catalog_has_no_duplicate_names(self):
        names = [r["name"].casefold().replace("ё", "е")
                 for f in ("catalog_2026.json", "catalog_brands_2026.json", "catalog_2026_more.json")
                 for r in load(f)]
        self.assertEqual(len(names), len(set(names)))

    def test_search_finds_new_dishes_and_products(self):
        self.assertIn("Соус песто", self.find("песто"))
        self.assertIn("Шницель из свинины", self.find("шницель"))
        self.assertIn("Суфле ванильное", self.find("суфле"))
        self.assertIn("Абрикосы сушёные, тушёные без сахара", self.find("курага"))


class GramsInsteadOfPortionsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("cook")
        Profile.objects.create(user=self.user, complete=True, answers=dict(ANSWERS))
        self.client.force_login(self.user)
        self.a = Food.objects.create(name="Тестовая крупа", kcal=300, protein=10, fat=2, carbs=60)
        self.b = Food.objects.create(name="Тестовое молоко", kcal=60, protein=3, fat=3, carbs=5)

    def post(self, url, **data):
        return self.client.post(url, data, content_type="application/json")

    def ingredients(self):
        return [{"foodId": self.a.pk, "grams": 100}, {"foodId": self.b.pk, "grams": 200}]

    def recipe(self, **extra):
        r = self.post("/api/recipes", name="Каша", portions=1, ingredients=self.ingredients(),
                      requestId=str(uuid4()), **extra)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_dish_weight_is_ingredient_sum_when_not_weighed(self):
        recipe = self.recipe()
        self.assertIsNone(recipe["cookedWeight"])
        self.assertEqual(recipe["dishWeight"], 300)

    def test_dish_weight_is_cooked_weight_when_weighed(self):
        self.assertEqual(self.recipe(cookedWeight=450)["dishWeight"], 450)

    def test_saved_dish_logged_by_grams_without_cooked_weight(self):
        recipe = self.recipe()
        # Съели 150 г из 300 г: в окне вводят граммы, в запрос уходит доля 150 / 300.
        r = self.post("/api/diary", action="add", recipeId=recipe["id"], recipeRevision=recipe["revision"],
                      day="2026-12-16", meal="lunch", amount=150 / 300, requestId=str(uuid4()))
        self.assertEqual(r.status_code, 200, r.content)
        log = r.json()["log"]
        self.assertEqual(log["weight"], 300)
        self.assertAlmostEqual(log["weight"] * log["amount"], 150)
        self.assertAlmostEqual(log["totals"]["kcal"], (300 + 120) / 2)

    def test_calculator_dish_logged_without_weight_uses_ingredient_sum(self):
        r = self.post("/api/diary", action="add", method="manual", name="Каша", portions=1, weight=None,
                      ingredients=self.ingredients(), day="2026-12-16", meal="breakfast",
                      amount=200 / 300, requestId=str(uuid4()))
        self.assertEqual(r.status_code, 200, r.content)
        log = Log.objects.get(pk=r.json()["log"]["id"])
        self.assertEqual(log.weight, 300)
        self.assertAlmostEqual(r.json()["log"]["totals"]["kcal"], 420 * 2 / 3)

    def test_calculator_dish_with_cooked_weight_keeps_it(self):
        r = self.post("/api/diary", action="add", method="manual", name="Каша", portions=1, weight=500,
                      ingredients=self.ingredients(), day="2026-12-16", meal="breakfast",
                      amount=250 / 500, requestId=str(uuid4()))
        log = r.json()["log"]
        self.assertEqual(log["weight"], 500)
        self.assertAlmostEqual(log["totals"]["kcal"], 210)

    def test_old_recipe_with_portions_still_logs_one_portion(self):
        recipe = self.post("/api/recipes", name="Суп на 4", portions=4, ingredients=self.ingredients(),
                           requestId=str(uuid4())).json()
        r = self.post("/api/diary", action="add", recipeId=recipe["id"], recipeRevision=recipe["revision"],
                      day="2026-12-16", meal="dinner", amount=1, requestId=str(uuid4()))
        log = r.json()["log"]
        self.assertEqual(log["weight"], 75)
        self.assertAlmostEqual(log["totals"]["kcal"], 105)

    def test_own_product_from_calculator_is_found_and_added(self):
        r = self.post("/api/foods", name="Паста альфредо из магазина", kcal=180, protein=6, fat=8, carbs=20,
                      category="Другие продукты", requestId=str(uuid4()))
        self.assertEqual(r.status_code, 200, r.content)
        food = r.json()
        self.assertTrue(food["private"])
        names = [f["name"] for f in self.client.get("/api/foods", {"q": "альфредо"}).json()["foods"]]
        self.assertIn("Паста альфредо из магазина", names)
        r = self.post("/api/diary", action="add", method="product", day="2026-12-16", meal="lunch", amount=1,
                      ingredients=[{"foodId": food["id"], "grams": 250}], requestId=str(uuid4()))
        self.assertAlmostEqual(r.json()["log"]["totals"]["kcal"], 450)

    def test_own_product_is_private_to_its_owner(self):
        self.post("/api/foods", name="Мой секретный батончик", kcal=400, protein=10, fat=20, carbs=40,
                  category="Другие продукты", requestId=str(uuid4()))
        other = get_user_model().objects.create_user("other")
        Profile.objects.create(user=other, complete=True, answers=dict(ANSWERS))
        self.client.force_login(other)
        names = [f["name"] for f in self.client.get("/api/foods", {"q": "батончик"}).json()["foods"]]
        self.assertNotIn("Мой секретный батончик", names)
