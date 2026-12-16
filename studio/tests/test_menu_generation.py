from datetime import timedelta
from uuid import uuid4
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from nutrition.models import Favorite, Food
from studio.menu_jobs import run_menu_generation
from studio.models import FoodDetail, MenuGeneration, Recipe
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
        # Избранное гарантированно попадает в компактный каталог prompt.
        Favorite.objects.create(user=self.user, food=self.food)

        self.client.force_login(self.user)

        # В API-тестах фоновая задача выполняется немедленно в том же потоке.
        close_connections = mock.patch("studio.menu_jobs.close_old_connections")
        close_connections.start()
        self.addCleanup(close_connections.stop)
        enqueue = mock.patch(
            "studio.assistant.enqueue_menu",
            side_effect=run_menu_generation,
        )
        self.enqueue_mock = enqueue.start()
        self.addCleanup(enqueue.stop)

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

    def start_and_wait(self):
        response = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 202, response.content)
        result = self.client.get(f"/api/menu/{response.json()['id']}")
        self.assertEqual(result.status_code, 200, result.content)
        return result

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

        response = self.start_and_wait()
        result = response.json()
        self.assertEqual(result["status"], "completed")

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
            2
        )

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_feedback_accepts_then_records_rating(self, complete):
        complete.return_value = self.ai_result

        generated = self.start_and_wait().json()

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

        accepted_data = accepted.json()
        self.assertTrue(accepted_data["accepted"])
        self.assertEqual(
            {recipe["name"] for recipe in accepted_data["savedRecipes"]},
            {
                "Завтрак. Блюдо 0",
                "Обед. Блюдо 1",
                "Ужин. Блюдо 2",
                "Перекус. Блюдо 3",
            },
        )

        recipes = list(Recipe.objects.order_by("pk"))
        self.assertEqual(len(recipes), 4)
        self.assertEqual(recipes[0].portions, 1)
        self.assertEqual(recipes[0].ingredients, generated["menu"]["meals"][0]["ingredients"])
        self.assertEqual(recipes[0].totals, generated["menu"]["meals"][0]["totals"])

        repeated = self.client.post(
            f"/api/menu/{generated['id']}/feedback",
            {"action": "accept"},
            content_type="application/json"
        )
        self.assertEqual(repeated.status_code, 409)
        self.assertEqual(Recipe.objects.count(), 4)

        added = self.client.post(
            "/api/diary",
            {
                "requestId": str(uuid4()),
                "recipeId": recipes[0].pk,
                "recipeRevision": recipes[0].revision,
                "day": "2026-12-12",
                "meal": "breakfast",
                "amount": 1,
            },
            content_type="application/json"
        )
        self.assertEqual(added.status_code, 200, added.content)
        self.assertEqual(added.json()["log"]["name"], "Завтрак. Блюдо 0")
        self.assertEqual(added.json()["log"]["method"], "recipe")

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

        response = self.start_and_wait()
        result = response.json()

        self.assertEqual(result["status"], "failed")
        self.assertEqual(MenuGeneration.objects.count(), 1)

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

        response = self.start_and_wait()
        result = response.json()

        self.assertEqual(result["status"], "failed")
        self.assertEqual(MenuGeneration.objects.count(), 1)

    def test_same_request_id_returns_existing_job_without_second_run(self):
        self.enqueue_mock.side_effect = None

        first = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        )
        second = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        )

        self.assertEqual(first.status_code, 202)
        self.assertEqual(second.status_code, 202)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(MenuGeneration.objects.count(), 1)
        self.assertEqual(self.enqueue_mock.call_count, 1)

    def test_stale_pending_job_is_marked_failed(self):
        self.enqueue_mock.side_effect = None
        created = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        ).json()
        MenuGeneration.objects.filter(pk=created["id"]).update(
            updated=timezone.now() - timedelta(hours=1)
        )

        result = self.client.get(f"/api/menu/{created['id']}")

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["status"], "failed")
        self.assertIn("прервана", result.json()["error"])

    def test_user_cannot_poll_another_users_job(self):
        self.enqueue_mock.side_effect = None
        created = self.client.post(
            "/api/menu/generate",
            self.payload,
            content_type="application/json"
        ).json()
        other = User.objects.create_user(
            "other-menu@example.com",
            "other-menu@example.com",
            "pass-12345"
        )
        other_profile = profile(other)
        other_profile.complete = True
        other_profile.save()
        self.client.force_login(other)

        result = self.client.get(f"/api/menu/{created['id']}")

        self.assertEqual(result.status_code, 404)
