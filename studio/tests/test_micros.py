from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from nutrition.models import Food
from studio.models import Profile
from studio.services.micros import DEFINITIONS


class NutrientDiaryTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("local-micros")
        Profile.objects.create(user=user, complete=True, answers={"meals": 4})
        self.client.force_login(user)

    def post(self, url, **data):
        response = self.client.post(url, {**data, "requestId": str(uuid4())}, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_partial_coverage_survives_recipe_portions_copy_and_delete(self):
        food = self.post("/api/foods", name="Этикетка", kcal=100, fat=1, protein=3, carbs=12,
                         micros={"fiber":0,"b7":5}, category="Другие продукты")
        second = Food.objects.get(name="Малина, свежая", owner=None)
        recipe = self.post("/api/recipes", name="Проверка", portions=2,
                           ingredients=[{"foodId":food["id"], "grams":100},{"foodId":second.pk,"grams":100}])
        day = timezone.localdate().isoformat()
        create = self.post("/api/diary", recipeId=recipe["id"], amount=1.5, day=day, meal="lunch")["log"]
        summary = self.client.get("/api/diary",{"date":day}).json()["totals"]["micros"]
        self.assertEqual(summary["values"]["b7"], 3.75)
        self.assertEqual((summary["known"]["fiber"],summary["known"]["b7"],summary["count"]),(2,1,2))
        copied = self.post("/api/diary", action="copy", id=create["id"],revision=1,day=day,amount=1,meal="lunch")["log"]
        self.assertEqual(self.client.get("/api/diary").json()["totals"]["micros"]["values"]["b7"], 6.25)
        self.post("/api/diary", action="delete", id=copied["id"], revision=1)
        self.assertEqual(self.client.get("/api/diary").json()["totals"]["micros"], summary)

    def test_saved_targets_and_unknown_values(self):
        self.assertEqual(len(DEFINITIONS),14)
        default = {k: v[2] for k, v in DEFINITIONS.items()}
        self.assertEqual(self.client.get("/api/profile").json()["microTargets"], default)
        self.post("/api/profile", action="microTargets", values={"fiber":26,"b7":30})
        self.assertEqual(self.client.get("/api/diary").json()["microTargets"], {**default,"fiber":26})
        self.post("/api/profile", action="microTargets", values={})
        self.assertEqual(self.client.get("/api/diary").json()["microTargets"], default)
        food = Food.objects.get(name="Малина, свежая",owner=None)
        self.assertNotIn("b7",self.client.get("/api/foods",{"id":food.pk}).json()["micros"])
        self.assertEqual(self.client.get("/api/diary").json()["totals"]["micros"]["count"],0)


    def test_biotin_for_matched_catalog_food(self):
        egg = Food.objects.get(name="Яйцо куриное, вкрутую", owner=None)
        data = self.client.get("/api/foods", {"id": egg.pk}).json()
        self.assertIn("12005", data["biotinSource"])
        self.assertEqual(data["micros"]["b7"], 25)
        recipe = self.post("/api/recipes", name="Полпорции", portions=1,
                           ingredients=[{"foodId": egg.pk, "grams": 50}])
        self.assertEqual(recipe["totals"]["micros"]["values"]["b7"], 12.5)
