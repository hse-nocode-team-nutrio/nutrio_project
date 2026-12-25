"""Пересчёт плана КБЖУ в личном профиле, когда меняется цель или данные анкеты."""
from django.contrib.auth import get_user_model
from django.test import TestCase

from studio.accounts import DIETS
from studio.models import Profile
from studio.services.targets import estimate, plan

ANSWERS = {
    "name": "Анна", "sex": "female", "age": 25, "height": 165, "weight": 60,
    "activity": 1, "goal": "healthy", "meals": 4, "likes": [], "dislikes": [],
    "allergens": [], "diet": DIETS[0],
}


class PlanTests(TestCase):
    def test_plan_follows_goal(self):
        base = estimate(ANSWERS)
        self.assertEqual(plan(ANSWERS)["kcal"], base["kcal"])
        self.assertEqual(plan({**ANSWERS, "goal": "lose"})["kcal"], round(base["tdee"] * 0.85))
        self.assertEqual(plan({**ANSWERS, "goal": "gain"})["kcal"], round(base["tdee"] * 1.10))

    def test_plan_for_weight_loss_never_goes_below_resting_energy(self):
        # Расход 1269 ккал: минус 15% дало бы 1079, поэтому план останавливается на 1200.
        answers = {**ANSWERS, "goal": "lose", "activity": 0, "weight": 50, "height": 155, "age": 50}
        result = plan(answers)
        self.assertEqual(result["kcal"], 1200)
        self.assertGreaterEqual(result["kcal"], result["bmr"])

    def test_plan_is_empty_when_estimate_is_impossible(self):
        self.assertEqual(plan({**ANSWERS, "sex": "unspecified"}), {})


class RecalculateInProfileTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("anna")
        self.profile = Profile.objects.create(
            user=self.user, complete=True, step=8, answers=dict(ANSWERS),
            targets={"kcal": 1500, "protein": 80, "fat": 50, "carbs": 180},
        )
        self.client.force_login(self.user)

    def edit(self, **changes):
        data = {**ANSWERS, **changes, "action": "edit"}
        return self.client.post("/api/profile", data, content_type="application/json")

    def test_profile_shows_plan_for_current_goal(self):
        data = self.client.get("/api/profile").json()
        self.assertEqual(data["plan"]["kcal"], plan(ANSWERS)["kcal"])

    def test_changing_goal_and_recalculating_updates_plan(self):
        r = self.edit(goal="lose", targetMode="estimate")
        self.assertEqual(r.status_code, 200, r.content)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.answers["goal"], "lose")
        self.assertEqual(self.profile.targets["kcal"], plan({**ANSWERS, "goal": "lose"})["kcal"])
        r = self.edit(goal="gain", targetMode="estimate")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.targets["kcal"], plan({**ANSWERS, "goal": "gain"})["kcal"])
        day = self.client.get("/api/diary", {"date": "2026-12-16"}).json()
        self.assertEqual(day["targets"]["kcal"], self.profile.targets["kcal"])

    def test_keep_mode_leaves_old_plan(self):
        self.edit(goal="lose", targetMode="keep")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.targets["kcal"], 1500)

    def test_recalculate_fills_plan_that_was_saved_empty(self):
        # Старая ошибка: при цели «снижение» без галочки норма сохранялась пустой.
        self.profile.answers["goal"] = "lose"
        self.profile.targets = {}
        self.profile.save()
        r = self.edit(goal="lose", targetMode="estimate")
        self.assertEqual(r.status_code, 200, r.content)
        self.profile.refresh_from_db()
        self.assertGreater(self.profile.targets["kcal"], 1200)

    def test_recalculate_without_possible_estimate_explains_and_keeps_plan(self):
        r = self.edit(sex="unspecified", targetMode="estimate")
        self.assertEqual(r.status_code, 400)
        self.assertIn("вручную", r.json()["error"])
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.targets["kcal"], 1500)
