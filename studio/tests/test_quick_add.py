"""Проверки индивидуальной доработки: расширенный каталог, быстрое добавление продукта
в дневник и норма в дневнике, когда цель не сохранена."""
import json
from pathlib import Path
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase

from nutrition.models import Food
from studio.models import Log, Profile

ANSWERS = {
    "name": "Анна", "sex": "female", "age": 25, "height": 165, "weight": 60,
    "activity": 1, "goal": "lose", "allergens": ["Молоко"], "meals": 4,
}


class QuickAddTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("student")
        self.profile = Profile.objects.create(user=self.user, complete=True, answers=dict(ANSWERS))
        self.client.force_login(self.user)

    def post(self, url, **data):
        return self.client.post(url, data, content_type="application/json")

    def find(self, q):
        return [f["name"] for f in self.client.get("/api/foods", {"q": q}).json()["foods"]]

    def add(self, food, grams, **extra):
        return self.post("/api/diary", action="add", method="product", day="2026-12-15", meal="lunch",
                         amount=1, ingredients=[{"foodId": food.pk, "grams": grams}],
                         requestId=str(uuid4()), **extra)

    # Каталог
    def test_catalog_has_several_hundred_items_with_sources(self):
        public = Food.objects.filter(owner=None)
        self.assertGreaterEqual(public.count(), 400)
        rows = json.loads((Path(__file__).resolve().parents[1] / "catalog_2026.json").read_text("utf-8"))
        self.assertGreaterEqual(len(rows), 300)
        for row in rows:
            food = public.get(name=row["name"])
            self.assertTrue(food.source.startswith("https://"), row["name"])
            self.assertTrue(hasattr(food, "detail"), row["name"])

    def test_search_finds_ready_meals_and_drinks_in_any_word_form(self):
        self.assertIn("Борщ", self.find("борщ"))
        self.assertIn("Гречневая каша на воде", self.find("гречку"))
        self.assertIn("Кола", self.find("кола"))
        self.assertNotIn("Шоколад молочный", self.find("кола"))
        self.assertEqual(self.find("кола")[0], "Кола")
        self.assertIn("Салат Столичный", self.find("оливье"))
        self.assertIn("Картофельное пюре", self.find("пюре картофельное"))
        self.assertIn("Кефир 2,5%", self.find("кефир"))
        self.assertEqual(self.find("   "), self.find(""))
        self.assertEqual(self.find("абвгдежзик"), [])

    def test_branded_ready_food_has_chain_name_and_official_source(self):
        rows = json.loads((Path(__file__).resolve().parents[1] / "catalog_brands_2026.json").read_text("utf-8"))
        self.assertGreaterEqual(len(rows), 10)
        for row in rows:
            food = Food.objects.get(owner=None, name=row["name"])
            self.assertIn(row["brand"], food.name)
            self.assertTrue(food.source.startswith("https://dodopizza.ru/"), row["name"])
            self.assertTrue(hasattr(food, "detail"), row["name"])

    def test_branded_food_found_by_dish_and_by_chain(self):
        self.assertIn("Пицца Пепперони, Додо Пицца", self.find("пепперони"))
        self.assertIn("Паста Карбонара, Додо Пицца", self.find("карбонара"))
        self.assertIn("Додстер, Додо Пицца", self.find("додо"))
        food = Food.objects.get(owner=None, name="Пицца Пепперони, Додо Пицца")
        response = self.add(food, 150)
        self.assertEqual(response.status_code, 200, response.content)

    # Быстрое добавление
    def test_quick_add_one_product_counts_kbju_by_grams(self):
        borsch = Food.objects.get(name="Борщ")
        response = self.add(borsch, 250)
        self.assertEqual(response.status_code, 200, response.content)
        log = response.json()["log"]
        self.assertEqual(log["name"], "Борщ")
        self.assertEqual(log["method"], "product")
        self.assertEqual(log["weight"], 250)
        self.assertAlmostEqual(log["totals"]["kcal"], 57.7 * 2.5, places=3)
        self.assertAlmostEqual(log["totals"]["protein"], 3.8 * 2.5, places=3)

    def test_lunch_of_three_products_one_by_one(self):
        for name, grams in (("Борщ", 300), ("Хлеб бородинский", 40), ("Компот яблочный", 200)):
            self.assertEqual(self.add(Food.objects.get(name=name), grams).status_code, 200)
        day = self.client.get("/api/diary", {"date": "2026-12-15"}).json()
        self.assertEqual([r["name"] for r in day["logs"]], ["Борщ", "Хлеб бородинский", "Компот яблочный"])
        expected = 57.7 * 3 + 201 * 0.4 + 55 * 2
        self.assertAlmostEqual(day["totals"]["kcal"], expected, places=3)

    def test_quick_add_rejects_zero_negative_and_huge_weight(self):
        cola = Food.objects.get(name="Кола")
        for grams in (0, -5, 0.5, 5001, 100000, "много", None):
            response = self.add(cola, grams)
            self.assertEqual(response.status_code, 400, grams)
        self.assertEqual(Log.objects.count(), 0)
        self.assertEqual(self.add(cola, 5000).status_code, 200)

    def test_quick_add_needs_exactly_one_catalog_product(self):
        borsch, bread = Food.objects.get(name="Борщ"), Food.objects.get(name="Батон нарезной")
        two = self.post("/api/diary", action="add", method="product", day="2026-12-15", meal="lunch", amount=1,
                        ingredients=[{"foodId": borsch.pk, "grams": 100}, {"foodId": bread.pk, "grams": 30}],
                        requestId=str(uuid4()))
        self.assertEqual(two.status_code, 400)
        custom = self.post("/api/diary", action="add", method="product", day="2026-12-15", meal="lunch", amount=1,
                           ingredients=[{"name": "Что-то", "grams": 100,
                                         "per100": {"kcal": 1, "protein": 0, "fat": 0, "carbs": 0}}],
                           requestId=str(uuid4()))
        self.assertEqual(custom.status_code, 400)
        missing = self.post("/api/diary", action="add", method="product", day="2026-12-15", meal="lunch",
                            amount=1, ingredients=[{"foodId": 10**9, "grams": 100}], requestId=str(uuid4()))
        self.assertEqual(missing.status_code, 404)

    def test_allergen_warning_still_works_for_quick_add(self):
        response = self.add(Food.objects.get(name="Кефир 2,5%"), 200)
        self.assertEqual(response.json()["warnings"], ["Молоко"])
        self.assertEqual(self.add(Food.objects.get(name="Кола"), 330).json()["warnings"], [])

    def test_quick_entry_can_be_changed_in_grams_later(self):
        log = self.add(Food.objects.get(name="Борщ"), 250).json()["log"]
        edited = self.post("/api/diary", action="edit", id=log["id"], revision=log["revision"], day=log["day"],
                           meal="dinner", amount=300 / 250, requestId=str(uuid4()))
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertAlmostEqual(edited.json()["log"]["totals"]["kcal"], 57.7 * 3, places=3)

    def test_old_entries_still_show_next_to_new_ones(self):
        old = self.post("/api/diary", action="add", name="Старое блюдо", day="2026-12-15", meal="lunch", amount=1,
                        ingredients=[{"foodId": Food.objects.get(name="Гречка, отварная").pk, "grams": 200}],
                        weight=200, portions=1, requestId=str(uuid4()))
        self.assertEqual(old.status_code, 200)
        self.add(Food.objects.get(name="Борщ"), 250)
        logs = self.client.get("/api/diary", {"date": "2026-12-15"}).json()["logs"]
        self.assertEqual({r["method"] for r in logs}, {"manual", "product"})

    # Норма в дневнике
    def test_diary_shows_estimate_when_targets_were_saved_empty(self):
        self.profile.targets = {}
        self.profile.save()
        day = self.client.get("/api/diary", {"date": "2026-12-15"}).json()
        self.assertEqual(day["targetsSource"], "estimate")
        self.assertGreater(day["targets"]["kcal"], 1200)
        for key in ("protein", "fat", "carbs"):
            self.assertGreater(day["targets"][key], 0)

    def test_saved_targets_win_over_estimate(self):
        self.profile.targets = {"kcal": 1800, "protein": 90, "fat": 60, "carbs": 220}
        self.profile.save()
        day = self.client.get("/api/diary", {"date": "2026-12-15"}).json()
        self.assertEqual(day["targetsSource"], "profile")
        self.assertEqual(day["targets"]["kcal"], 1800)

    def test_no_targets_when_estimate_is_impossible(self):
        self.profile.answers = {"goal": "lose", "meals": 4}
        self.profile.targets = {}
        self.profile.save()
        day = self.client.get("/api/diary", {"date": "2026-12-15"}).json()
        self.assertEqual(day["targetsSource"], "none")
        self.assertEqual(day["targets"], {})

    def test_quick_kiwi_and_food_with_missing_micros(self):
        kiwi = Food.objects.get(name="Киви зелёный, свежий", owner=None)
        self.assertEqual(self.add(kiwi, 100).status_code, 200)
        day = self.client.get("/api/diary", {"date": "2026-12-15"}).json()
        fiber = day["totals"]["micros"]["values"]["fiber"]
        self.assertEqual(fiber, 3)
        self.assertEqual(day["microTargets"]["fiber"] - fiber, 25)
        other = Food.objects.filter(source__contains="health-diet.ru", owner=None).first()
        self.assertEqual(self.add(other, 50).status_code, 200)
        data = self.client.get("/api/diary", {"date": "2026-12-15"}).json()["totals"]["micros"]
        self.assertEqual((data["count"], data["known"]["fiber"], data["values"]["fiber"]), (2, 1, 3))
