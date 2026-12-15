import json
import os
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from nutrition.models import Food
from studio.models import FoodDetail, Log, Profile
from studio.services import context
from studio.services.agent import answer
from studio.services.common import Problem


class PersonalContextTests(TestCase):
    def setUp(self):
        self.day = date(2026, 12, 12)
        self.user = get_user_model().objects.create_user(username="context@example.com", password="test-password")
        Profile.objects.create(
            user=self.user,
            complete=True,
            answers={
                "goal": "healthy",
                "diet": "Без специальных ограничений",
                "allergens": ["Молоко"],
                "likes": ["Лосось"],
                "dislikes": ["Курица"],
                "meals": 4,
            },
            targets={"kcal": 2000, "protein": 100, "fat": 65, "carbs": 250},
        )
        self.salmon = self.food("Лосось запечённый", "Рыба и морепродукты", 208, 22, 13, 0, ["Рыба"])
        self.broccoli = self.food("Брокколи отварная", "Овощи", 35, 2.4, 0.4, 7)
        self.oats = self.food("Овсянка отварная", "Крупы и злаки", 71, 2.5, 1.5, 12)
        self.milk = self.food("Молоко", "Молочные продукты", 60, 3, 3.2, 4.7, ["Молоко"])
        self.chicken = self.food("Курица отварная", "Мясо и птица", 165, 31, 3.6, 0)
        Log.objects.create(
            user=self.user,
            day=self.day,
            meal="lunch",
            name="Лосось с брокколи",
            ingredients=[{
                "foodId": self.salmon.pk,
                "name": self.salmon.name,
                "grams": 150,
                "totals": {"kcal": 312, "protein": 33, "fat": 19.5, "carbs": 0},
            }],
            totals={"kcal": 350, "protein": 35, "fat": 20, "carbs": 7},
            amount=1,
            method="manual",
        )

    @staticmethod
    def food(name, category, kcal, protein, fat, carbs, allergens=None):
        item = Food.objects.create(name=name, kcal=kcal, protein=protein, fat=fat, carbs=carbs)
        FoodDetail.objects.create(food=item, category=category, allergens=allergens or [], search_text=name.casefold())
        return item

    def test_menu_context_has_profile_week_and_safe_relevant_catalog(self):
        data = context.build_personal_context(
            self.user, "Составь мне меню на день из морепродуктов и овощей", self.day,
        )
        self.assertEqual(data["profile"]["targets"]["kcal"], 2000)
        self.assertEqual(data["selected_day"]["totals"]["kcal"], 350)
        self.assertEqual(len(data["last_7_days"]), 7)
        names = {row["name"] for row in data["available_foods"]}
        self.assertIn("Лосось запечённый", names)
        self.assertIn("Брокколи отварная", names)
        self.assertNotIn("Молоко", names)
        self.assertNotIn("Курица отварная", names)

    def test_week_analysis_does_not_send_unneeded_catalog(self):
        data = context.build_personal_context(self.user, "Проанализируй мой рацион за неделю", self.day)
        self.assertNotIn("available_foods", data)
        self.assertEqual(data["last_7_days"][-1]["totals"]["kcal"], 350)
        self.assertFalse(data["last_7_days"][0]["has_logs"])

    @patch.dict(os.environ, {"AI_API_URL": "https://openrouter.ai/api/v1/chat/completions", "AI_MODEL": "test-model", "AI_API_KEY": "test"})
    @patch("studio.services.agent.send")
    def test_llm_receives_personal_context_and_conversation(self, send):
        send.return_value = {"choices": [{"message": {"content": json.dumps({"answer": "Вот персональное меню.", "used": []})}}]}
        history = [
            {"role": "user", "content": "Мне нужно меню без молока"},
            {"role": "assistant", "content": "Учту ограничение."},
        ]
        text, sources = answer(self.user, "Составь мне меню из морепродуктов и овощей", history, day=self.day)
        self.assertEqual(text, "Вот персональное меню.")
        self.assertEqual(sources, [])
        payload = json.loads(send.call_args.args[1])
        self.assertEqual(payload["messages"][1]["content"], "Мне нужно меню без молока")
        current = json.loads(payload["messages"][-1]["content"])
        self.assertEqual(current["personal_context"]["profile"]["targets"]["protein"], 100)
        names = {row["name"] for row in current["personal_context"]["available_foods"]}
        self.assertIn("Лосось запечённый", names)
        self.assertNotIn("Молоко", names)

    @patch.dict(os.environ, {}, clear=True)
    def test_personal_generation_without_model_has_clear_error(self):
        with self.assertRaises(Problem) as caught:
            answer(self.user, "Составь мне личное меню на день", [], day=self.day)
        self.assertEqual(caught.exception.status, 503)
        self.assertIn("OpenRouter", caught.exception.message)
