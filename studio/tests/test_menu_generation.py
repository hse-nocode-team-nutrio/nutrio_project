from uuid import uuid4
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from nutrition.models import Food
from studio.models import FoodDetail, MenuGeneration
from studio.services.common import profile


User = get_user_model()


class MenuGenerationApiTests(TestCase):

    def setUp(self):
        cache.clear()

        self.user = User.objects.create_user(
            "menu@example.com",
            "menu@example.com",
            "pass-12345"
        )

        p = profile(self.user)
        p.complete = True
        p.targets = {
            "kcal": 400,
            "protein": 40,
            "fat": 12,
            "carbs": 60
        }
        p.answers = {
            "meals": 4,
            "allergens": []
        }
        p.save()

        self.food = Food.objects.create(
            owner=None,
            name="Овсяные хлопья",
            kcal=370,
            protein=13,
            fat=7,
            carbs=62
        )

        FoodDetail.objects.create(
            food=self.food,
            category="Крупы и злаки"
        )

        self.client.force_login(self.user)

        self.request_id = str(uuid4())

        self.payload = {
            "requestId": self.request_id,

            "targets": {
                "kcal": 1480,
                "protein": 52,
                "fat": 28,
                "carbs": 248
            },

            "meals": [
                "breakfast",
                "lunch",
                "dinner",
                "snack"
            ],

            "preferences": "Простые блюда",
        }

        self.ai_result = {
            "meals": [
                {
                    "key": key,
                    "name": f"Блюдо {index}",

                    "ingredients": [
                        {
                            "foodId": self.food.pk,
                            "grams": 100
                        }
                    ],

                    "steps": [
                        "Смешайте ингредиенты."
                    ],
                }

                for index, key in enumerate(
                    self.payload["meals"]
                )
            ]
        }

    def test_config_returns_profile_targets_and_meals(self):
        response = self.client.get("/api/menu")

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["targets"]["kcal"],
            400
        )

        self.assertIn(
            "breakfast",
            response.json()["meals"]
        )

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_generate_recalculates_macros_and_persists_result(
        self,
        complete
    ):
        complete.return_value = self.ai_result

        response = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        )

        self.assertEqual(
            response.status_code,
            200,
            response.content
        )

        result = response.json()

        self.assertEqual(
            result["totals"],
            {
                "kcal": 1480.0,
                "protein": 52.0,
                "fat": 28.0,
                "carbs": 248.0,
            }
        )

        self.assertTrue(result["withinTarget"])

        self.assertEqual(
            MenuGeneration.objects.count(),
            1
        )

        self.assertEqual(
            complete.call_count,
            1
        )

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_feedback_accepts_then_records_rating(self, complete):
        complete.return_value = self.ai_result

        generated = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        ).json()

        accepted = self.client.post(
            f"/api/menu/{generated['id']}/feedback",
            {"action": "accept"},
            content_type="application/json"
        )

        self.assertEqual(
            accepted.status_code,
            200,
            accepted.content
        )

        self.assertTrue(
            accepted.json()["accepted"]
        )

        rated = self.client.post(
            f"/api/menu/{generated['id']}/feedback",
            {
                "action": "rate",
                "rating": 5,
                "comment": "Подходит"
            },
            content_type="application/json"
        )

        self.assertEqual(
            rated.status_code,
            200,
            rated.content
        )

        self.assertEqual(
            rated.json()["rating"],
            5
        )

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_catalog_foreign_food_id_is_rejected(self, complete):

        bad = {
            "meals": [
                {
                    **self.ai_result["meals"][0],
                    "key": "breakfast",
                    "ingredients": [
                        {
                            "foodId": 999999,
                            "grams": 100
                        }
                    ]
                }
            ] + self.ai_result["meals"][1:]
        }

        complete.return_value = bad

        response = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        )

        self.assertEqual(
            response.status_code,
            502
        )

        self.assertEqual(
            MenuGeneration.objects.count(),
            0
        )

    def test_invalid_targets_are_rejected_before_provider_call(self):
        self.payload["targets"].pop("protein")

        response = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        )

        self.assertEqual(
            response.status_code,
            400
        )

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_known_profile_allergen_is_blocked_server_side(
        self,
        complete
    ):
        profile_obj = self.user.wellness

        profile_obj.answers = {
            "meals": 4,
            "allergens": ["Овёс"]
        }

        profile_obj.save()

        self.food.detail.allergens = ["Овёс"]
        self.food.detail.save()

        complete.return_value = self.ai_result

        response = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        )

        self.assertEqual(
            response.status_code,
            502
        )

        self.assertEqual(
            MenuGeneration.objects.count(),
            0
        )