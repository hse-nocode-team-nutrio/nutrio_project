from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from nutrition.models import Food
from studio.models import Profile, Recipe


def image_upload():
    out = BytesIO()
    Image.new("RGB", (240, 320), "green").save(out, "PNG")
    return SimpleUploadedFile("test.png", out.getvalue(), content_type="image/png")


class NutrioV2Tests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("reader")
        self.profile = Profile.objects.create(user=self.user, complete=True)
        self.client.force_login(self.user)
        self.broccoli = Food.objects.get(name="Брокколи отварная")

    def post(self, url, **data):
        return self.client.post(url, data, content_type="application/json")

    def test_onboarding_favorites_sync_across_catalog_and_detail(self):
        self.profile.complete = False
        self.profile.step = 5
        self.profile.save()
        response = self.post("/api/profile", action="step", step=5, likes=[self.broccoli.name])
        self.assertEqual(response.status_code, 200)
        pinned = self.client.get("/api/foods?filter=pinned").json()["foods"]
        self.assertEqual([f["id"] for f in pinned], [self.broccoli.pk])
        self.assertEqual(pinned[0]["per100"]["kcal"], 35)
        boiled = self.client.get("/api/foods", {"q": "брокколи варёная"}).json()["foods"]
        self.assertEqual([f["id"] for f in boiled], [self.broccoli.pk])
        self.assertTrue(self.client.get("/api/foods", {"id": self.broccoli.pk}).json()["favorite"])
        self.assertEqual(self.client.get("/api/foods").json()["foods"][0]["id"], self.broccoli.pk)
        self.post("/api/foods", action="favorite", id=self.broccoli.pk, value=False)
        self.assertEqual(self.client.get("/api/foods?filter=pinned").json()["foods"], [])

    def test_preferences_only_include_accessible_names_and_search_metadata(self):
        other = get_user_model().objects.create_user("other-cook")
        for user in (other, self.user):
            Recipe.objects.create(user=user, name=f"Суп {user.pk}", ingredients=[], totals={}, portions=1)
            Food.objects.create(owner=user, name=f"Соус {user.pk}", kcal=80, protein=2, fat=4, carbs=9)
        self.profile.complete = False
        self.profile.save()
        data = self.client.get("/api/foods?filter=preferences").json()
        foods = {f["name"]: f for f in data["foods"]}
        self.assertEqual(data["recipes"], [f"Суп {self.user.pk}"])
        self.assertIn(f"Соус {self.user.pk}", foods)
        self.assertNotIn(f"Соус {other.pk}", foods)
        self.assertEqual(set(foods[self.broccoli.name]), {"name", "category", "aliases"})
        self.assertEqual(foods[self.broccoli.name]["category"], "Овощи")

    def test_dishes_and_goal_survive_onboarding_without_numeric_targets(self):
        self.profile.complete = False
        self.profile.save()
        steps = [
            dict(name="Алексей", sex="male", age=29),
            dict(height=180, weight=75),
            dict(goal="lose"),
            dict(activity=2),
            dict(likes=["Борщ", "Мамины драники", self.broccoli.name]),
            dict(dislikes=["Суп с кинзой"]),
            dict(allergens=[], diet="Без специальных ограничений"),
            dict(manual=False, useMaintenance=False),
        ]
        for step, fields in enumerate(steps, 1):
            response = self.post("/api/profile", action="step", step=step, **fields)
            self.assertEqual(response.status_code, 200, response.content)
        self.client.logout()
        self.client.force_login(self.user)
        saved = self.client.get("/api/profile").json()
        self.assertTrue(saved["complete"])
        self.assertEqual(saved["targets"], {})
        answers = saved["answers"]
        self.assertEqual(answers["goal"], "lose")
        self.assertEqual(answers["likes"], steps[4]["likes"])
        self.assertEqual(answers["dislikes"], steps[5]["dislikes"])
        self.assertFalse(Food.objects.filter(name="Мамины драники").exists())
        answers["goal"] = "gain"
        answers["dislikes"].append(answers["likes"].pop(0))
        result = self.post("/api/profile", action="edit", targetMode="keep", **answers)
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(self.client.get("/api/profile").json()["answers"], answers)

    def test_photo_ingredient_can_be_pinned_twice_and_is_private(self):
        payload = dict(name="Домашний соус", kcal=100, protein=3, fat=4, carbs=13,
                       category="Другие продукты", action="pinIngredient")
        for _ in range(2):
            saved = self.post("/api/foods", **payload, requestId=str(uuid4()))
            self.assertEqual(saved.status_code, 200, saved.content)
        food_id = saved.json()["id"]
        self.assertEqual([f["id"] for f in self.client.get("/api/foods?filter=pinned").json()["foods"]], [food_id])
        self.client.force_login(get_user_model().objects.create_user("other"))
        self.assertEqual(self.client.get("/api/foods", {"id": food_id}).status_code, 404)
        self.assertEqual(self.client.get("/api/foods?filter=pinned").json()["foods"], [])

    def test_diary_retains_entries_when_reducing_meal_count(self):
        self.assertEqual(self.post("/api/profile", action="meals", meals=17).status_code, 400)
        self.post("/api/profile", action="meals", meals=6)
        payload = dict(name="Овощи", ingredients=[{"foodId": self.broccoli.pk, "grams": 100}],
                       day="2026-12-01", amount=1, meal="meal6")
        saved = self.post("/api/diary", requestId=str(uuid4()), **payload).json()["log"]
        self.post("/api/profile", action="meals", meals=2)
        data = self.client.get("/api/diary", {"date": payload["day"]}).json()
        self.assertEqual(list(data["meals"]), ["breakfast", "lunch", "meal6"])
        self.assertEqual(data["totals"]["kcal"], 35)
        self.assertEqual(self.post("/api/diary", requestId=str(uuid4()), **payload).status_code, 400)
        edited = self.post("/api/diary", requestId=str(uuid4()), **{**payload, "action": "edit",
                           "id": saved["id"], "revision": saved["revision"], "amount": 2})
        self.assertEqual(edited.json()["log"]["totals"]["kcal"], 70)

    def test_personal_meal_name_survives_count_change_and_keeps_old_entry(self):
        day = "2026-12-01"
        self.post("/api/profile", action="meals", meals=5)
        entry = self.post("/api/diary", requestId=str(uuid4()), day=day, meal="meal5", amount=1,
                          name="Овощи", ingredients=[{"foodId": self.broccoli.pk, "grams": 100}]).json()["log"]
        label = "После тренировки"
        self.assertEqual(self.post("/api/profile", action="renameMeal", meal="meal5", name=label).status_code, 200)
        for key, name in (("meal5", "  "), ("meal5", "а" * 61), ("unknown", label)):
            self.assertEqual(self.post("/api/profile", action="renameMeal", meal=key, name=name).status_code, 400)
        self.post("/api/profile", action="meals", meals=2)
        diary = self.client.get("/api/diary", {"date": day}).json()
        self.assertEqual(diary["meals"]["meal5"], label)
        self.assertEqual(diary["logs"][0]["id"], entry["id"])
        self.post("/api/profile", action="meals", meals=5)
        self.assertEqual(self.client.get("/calculator").context["meal_options"]["meal5"], label)
        other = get_user_model().objects.create_user("other-diary")
        Profile.objects.create(user=other, complete=True, answers={"meals": 5})
        self.client.force_login(other)
        self.assertEqual(self.client.get("/api/diary").json()["meals"]["meal5"], "Приём пищи 5")

    def test_avatar_is_validated_resized_and_private(self):
        url = "/api/profile/avatar"
        self.assertEqual(self.client.post(url + "/upload", {"image": image_upload()}).status_code, 200)
        self.assertEqual(self.client.post(url + "/upload", {"image": SimpleUploadedFile(
            "bad.png", b"invalid", content_type="image/png")}).status_code, 400)
        response = self.client.get(url)
        self.assertIn("no-store", response["Cache-Control"])
        with Image.open(BytesIO(response.content)) as avatar:
            self.assertEqual((avatar.format, avatar.size), ("JPEG", (192, 192)))
        self.client.force_login(get_user_model().objects.create_user("another"))
        self.assertEqual(self.client.get(url).status_code, 404)

    @patch("studio.services.vision.recognize_image")
    def test_label_only_returns_readable_values(self, recognize):
        recognize.return_value = {"name": "  Йогурт ", "kcal": 72, "fat": 1.5, "protein": None, "carbs": 120}
        response = self.client.post("/api/photo/label", {"image": image_upload()})
        self.assertEqual(response.json(), {"name": "Йогурт", "kcal": 72, "fat": 1.5})
        self.assertIn("на 100 г", recognize.call_args.kwargs["system_prompt"])
        recognize.return_value = {}
        self.assertEqual(self.client.post("/api/photo/label", {"image": image_upload()}).status_code, 422)

    def test_goal_and_swipes_persist_independently_of_profile_details(self):
        self.profile.answers = dict(name="Алексей", sex="male", age=29, height=180, weight=75,
                                    goal="healthy", activity=2, meals=4, diet="Без специальных ограничений")
        self.profile.save()
        self.post("/api/profile", action="tastes", goal="gain", weightGoal=78, pace=0.4)
        self.post("/api/profile", action="tastes", likes=["Сырники"], dislikes=["Грибы"])
        data = self.client.get("/api/profile").json()["answers"]
        self.assertEqual(data["menuSetup"], {"weightGoal": 78, "pace": 0.4})
        self.assertEqual(self.post("/api/profile", action="tastes", goal="lose", weightGoal=80, pace=0.2).status_code, 400)
        data.update(weight=79, likes=[], dislikes=[])
        updated = self.post("/api/profile", action="edit", detailsOnly=True, **data).json()["answers"]
        self.assertEqual(updated["likes"], ["Сырники"])
        self.assertEqual(updated["dislikes"], ["Грибы"])
        self.assertNotIn("weightGoal", updated["menuSetup"])

    def test_plan_rejects_unavailable_meals_and_preserves_previous_answers(self):
        from django.utils import timezone
        plan = dict(days=[timezone.localdate().isoformat()], meals=["breakfast", "dinner"],
                    adults=2, children=1, repeat=2, budget="До 7 000 ₽", drinks=["Латте"],
                    frequency="1 раз в день", sugar=1, targets={})
        self.assertEqual(self.post("/api/profile", action="menuSetup", setup=plan).status_code, 200)
        for changes in (dict(meals=["breakfast", "meal12"]), dict(days=[]), dict(repeat=0), dict(adults=0)):
            self.assertEqual(self.post("/api/profile", action="menuSetup", setup={**plan, **changes}).status_code, 400)
        self.assertEqual(self.client.get("/api/profile").json()["answers"]["menuSetup"], plan)
