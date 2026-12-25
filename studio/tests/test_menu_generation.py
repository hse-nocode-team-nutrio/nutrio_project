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
    def test_prompt_distinguishes_catalog_and_raw_weights(self, complete):
        complete.return_value = self.ai_result

        response = self.start_and_wait()

        self.assertEqual(response.json()["status"], "completed")
        system_prompt = complete.call_args.args[0]
        self.assertIn("вес продукта в состоянии", system_prompt)
        self.assertIn("сколько граммов сухого или сырого продукта", system_prompt)
        self.assertIn("Не выдавай вес готового продукта за вес сухого/сырого", system_prompt)
        self.assertNotIn("Не пиши граммовки в шагах рецепта", system_prompt)
        user_prompt = complete.call_args.args[1]
        self.assertIn('"state"', user_prompt)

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

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_sparse_preferences_leave_room_for_other_foods(self, complete):
        import json
        self.payload["preferences"] = ""
        self.client.post("/api/profile", {
            "action": "tastes", "likes": ["Банан"], "dislikes": ["Грибы"],
            "diet": "Веганское", "allergens": ["Орехи"],
        }, content_type="application/json")
        complete.return_value = self.ai_result
        self.assertEqual(self.start_and_wait().json()["status"], "completed")
        complete.assert_called_once()
        data = json.loads(complete.call_args.args[1])
        self.assertEqual(data["likes"], ["Банан"])
        self.assertEqual(data["dislikes"], ["Грибы"])
        self.assertEqual(data["diet"], "Веганское")
        self.assertIn(self.food.pk, [f["foodId"] for f in data["catalog"]])
        self.assertGreater(len(data["catalog"]), 10)
        for f in data["catalog"]:
            self.assertNotIn("Шампиньоны", f["name"])
            self.assertNotIn("Орехи", f["allergens"])
            self.assertNotIn(f["category"], ["Мясо и птица", "Рыба и морепродукты", "Молочные продукты", "Яйца"])

    def test_changing_diet_keeps_allergies_and_dislikes(self):
        self.client.post("/api/profile", {
            "action": "tastes", "likes": [], "dislikes": ["Лук"],
            "diet": "Веганское", "allergens": ["Орехи", "Киви"],
        }, content_type="application/json")
        response = self.client.post("/api/profile", {
            "action": "tastes", "diet": "Вегетарианское",
        }, content_type="application/json")
        answers = response.json()["answers"]
        self.assertEqual(answers["diet"], "Вегетарианское")
        self.assertEqual(answers["allergens"], ["Орехи", "Киви"])
        self.assertEqual(answers["dislikes"], ["Лук"])

    def oatmeal(self):
        ingredients = [
            ("Овсяная каша на воде, без соли", 420),
            ("Банан, свежий", 175),
            ("Голубика, свежая", 88),
            ("Орех грецкий", 35),
        ]
        return [{"foodId": Food.objects.get(name=name).pk, "grams": grams}
                for name, grams in ingredients]

    def test_original_oatmeal_catalog_math(self):
        from studio.kitchen import food_dict
        from studio.services.menu_generation import _composition_from_catalog
        rows = self.oatmeal()
        catalog = {f.pk: food_dict(f) for f in Food.objects.filter(pk__in=[r["foodId"] for r in rows])}
        checked, totals = _composition_from_catalog(rows, catalog)
        self.assertEqual([row["totals"]["kcal"] for row in checked],
                         [298.2, 155.75, 50.16, 228.9])
        self.assertEqual(totals, {
            "kcal": 733.01, "protein": 18.5572, "fat": 30.0754, "carbs": 107.9197,
        })

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_oversized_ai_portions_and_one_ready_side(self, complete):
        import json
        self.payload["preferences"] = ""
        self.payload["targets"].update(kcal=3000)
        chocolate = Food.objects.get(name__startswith="Шоколад тёмный")
        breakfast, lunch, dinner, snack = self.ai_result["meals"]
        breakfast.update(name="Овсянка с бананом и ягодами", ingredients=self.oatmeal(),
                         sideId=chocolate.pk, totals={"kcal": 1})
        oil = Food.objects.get(name="Масло оливковое")
        lunch.update(ingredients=[{"foodId": oil.pk, "grams": 60}] * 2 + self.oatmeal())
        dinner.update(sideId=oil.pk)
        snack.update(ingredients=self.oatmeal(), sideId=[chocolate.pk, oil.pk])
        complete.return_value = self.ai_result
        result = self.start_and_wait().json()
        self.assertEqual(result["status"], "completed", result.get("error"))
        prompt = json.loads(complete.call_args.args[1])
        self.assertEqual([m["maxGrams"] for m in prompt["meals"]], [450, 550, 550, 300])
        meals = result["menu"]["meals"]
        self.assertEqual([m["sideId"] for m in meals], [chocolate.pk, None, None, None])
        self.assertEqual(meals[0]["photo"], 1)
        self.assertLessEqual(meals[0]["ingredients"][0]["grams"], 250)
        self.assertLessEqual(meals[1]["ingredients"][0]["grams"], 15)
        self.assertEqual(len(meals[1]["ingredients"]), 5)
        for meal, limit in zip(meals, [450, 550, 550, 300]):
            self.assertLessEqual(sum(r["grams"] for r in meal["ingredients"]), limit)
            for k, value in meal["totals"].items():
                calculated = sum(r["per100"][k] * r["grams"] / 100 for r in meal["ingredients"])
                self.assertAlmostEqual(value, calculated)
        for k, value in result["totals"].items():
            self.assertAlmostEqual(value, sum(meal["totals"][k] for meal in meals + result["menu"]["extras"]))
        self.client.post(f"/api/menu/{result['id']}/feedback", {"action": "accept"},
                         content_type="application/json")
        recipes = self.client.get("/api/recipes").json()["recipes"]
        saved = next(r for r in recipes if r["guide"]["label"] == "Завтрак")
        self.assertEqual(saved["guide"]["sideId"], chocolate.pk)
        self.assertEqual(saved["totals"], meals[0]["totals"])

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_blocked_or_unneeded_sides_are_not_added(self, complete):
        self.payload["preferences"] = ""
        self.payload["targets"]["kcal"] = 1300
        # The first two dishes have room for a side, but both requested foods are blocked.
        for meal in self.ai_result["meals"][:2]:
            meal["ingredients"][0]["grams"] = 40
        self.client.post("/api/profile", {
            "action": "tastes", "likes": [], "dislikes": ["Шоколад"],
            "diet": "Без специальных ограничений", "allergens": ["Орехи"],
        }, content_type="application/json")
        for meal, name in zip(self.ai_result["meals"], ["Шоколад тёмный", "Миндаль", "Банан,", "Хлеб ржаной"]):
            meal["sideId"] = Food.objects.get(name__startswith=name, source__contains="fdc.nal.usda.gov").pk
        complete.return_value = self.ai_result
        result = self.start_and_wait().json()
        self.assertEqual(result["status"], "completed")
        self.assertTrue(all(m["sideId"] is None for m in result["menu"]["meals"]))

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_local_high_target_limits_each_serving_even_after_replacement(self, complete):
        from studio.services.vision import MENU_NOT_CONFIGURED
        from studio.services.common import Problem
        complete.side_effect = Problem(MENU_NOT_CONFIGURED, 503)
        self.payload["preferences"] = ""
        self.payload["targets"] = {"kcal": 4000, "protein": 200, "fat": 130, "carbs": 500}
        self.payload["meals"] = ["breakfast", "lunch"]
        self.client.post("/api/profile", {
            "action": "tastes", "likes": ["Овсянка"],
            "dislikes": ["Яйца", "Тост", "Творог", "Пшённая каша"],
            "diet": "Без специальных ограничений", "allergens": [],
        }, content_type="application/json")
        with self.settings(DEBUG=True):
            result = self.start_and_wait().json()
            self.assertFalse(result["withinTarget"])
            additions = result["menu"]["extras"]
            self.assertEqual(sum(m["label"] == "Дополнительное блюдо" for m in additions), 1)
            self.assertLessEqual(len(additions), 3)
            for m in additions:
                limit = 550 if m["label"] == "Дополнительное блюдо" else 300
                self.assertLessEqual(sum(r["grams"] for r in m["ingredients"]), limit)
            breakfast, lunch = result["menu"]["meals"]
            self.assertEqual(breakfast["photo"], 1)
            self.assertLessEqual(sum(i["grams"] for i in breakfast["ingredients"]), 450)
            self.assertLessEqual(breakfast["ingredients"][0]["grams"], 250)
            self.assertEqual(len(breakfast["ingredients"]), 5)
            self.assertEqual(breakfast["ingredients"][-1]["foodId"], breakfast["sideId"])
            replacement = self.replace(result)
            updated = self.client.get(f"/api/menu/{replacement.json()['id']}").json()
            self.assertEqual(updated["menu"]["meals"][0], breakfast)
            self.assertNotEqual(updated["menu"]["meals"][1]["name"], lunch["name"])
            for dish in [lunch, updated["menu"]["meals"][1]]:
                self.assertLessEqual(sum(r["grams"] for r in dish["ingredients"]), 550)

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_quota_in_production_skips_second_call_and_recovers(self, complete):
        from studio.services.common import Problem
        from studio.services.menu_generation import PROVIDER_COOLDOWN
        complete.side_effect = Problem("Quota", 429)
        with self.settings(DEBUG=False):
            menu = self.start_and_wait().json()
            self.assertEqual(menu["menu"]["fallback"], "quota")
            self.assertTrue(menu["menu"]["local"])
            self.assertTrue(self.client.get("/api/menu").json()["quotaLimited"])
            self.assertEqual(complete.call_count, 1)
            changed = self.replace(menu)
            new = self.client.get(f"/api/menu/{changed.json()['id']}").json()
            self.assertEqual(new["menu"]["fallback"], "quota")
            self.assertEqual(complete.call_count, 1)
            cache.delete(PROVIDER_COOLDOWN)
            complete.side_effect = None
            complete.return_value = self.ai_result
            self.payload.update(requestId=str(uuid4()), preferences="")
            restored = self.start_and_wait().json()
            self.assertFalse(restored["menu"]["local"])
            self.assertIn(menu["menu"]["meals"][0]["name"], complete.call_args.args[1])

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_quota_during_main_call_and_auth_failure_are_distinct(self, complete):
        from studio.services.common import Problem
        self.payload["preferences"] = ""
        complete.side_effect = [Problem("Ключ отклонён", 502), Problem("Quota", 402)]
        with self.settings(DEBUG=False):
            self.assertEqual(self.start_and_wait().json()["status"], "failed")
            self.payload["requestId"] = str(uuid4())
            result = self.start_and_wait().json()
            self.assertEqual(result["menu"]["fallback"], "quota")

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_snacks_fit_target_and_persist_only_selected_recipes(self, complete):
        self.payload["preferences"] = ""
        self.payload["targets"]["kcal"] = 1884
        self.client.post("/api/profile", {
            "action": "tastes", "likes": ["Банан"], "dislikes": ["Тунец"],
            "diet": "Веганское", "allergens": ["Орехи"],
        }, content_type="application/json")
        complete.return_value = self.ai_result
        result = self.start_and_wait().json()
        self.assertGreater(result["menu"]["snackCount"], 1)
        path = f"/api/menu/{result['id']}"
        def choose(index):
            return self.client.post(path + "/feedback", {"action": "snacks", "index": index},
                                    content_type="application/json")
        self.assertEqual(choose(100).status_code, 400)
        for index in range(result["menu"]["snackCount"]):
            current = choose(index).json()
            self.assertEqual(current["menu"]["meals"], result["menu"]["meals"])
            self.assertLessEqual(abs(current["totals"]["kcal"] - 1884), 1884 * 0.02)
            for snack in current["menu"]["extras"]:
                self.assertLessEqual(sum(r["grams"] for r in snack["ingredients"]), 300)
                for row in snack["ingredients"]:
                    self.assertFalse({"Орехи", "Молоко", "Рыба"}.intersection(row["allergens"]))
        off = choose(-1).json()
        self.assertEqual(off["menu"]["extras"], [])
        self.assertEqual(off["totals"]["kcal"], 1480)
        self.assertFalse(off["withinTarget"])
        selected = choose(1).json()
        self.assertEqual(self.client.get(path).json()["totals"], selected["totals"])
        self.assertEqual(complete.call_count, 1)
        self.client.post(path + "/feedback", {"action": "accept"}, content_type="application/json")
        saved = self.client.get("/api/recipes").json()["recipes"]
        self.assertEqual(len(saved), 4 + len(selected["menu"]["extras"]))
        self.assertIn(selected["menu"]["extras"][0]["name"], [r["guide"]["name"] for r in saved])
        self.assertEqual(choose(-1).status_code, 409)

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_surplus_shrinks_meals_without_adding_snacks(self, complete):
        complete.return_value = self.ai_result
        self.payload["targets"]["kcal"] = 1200
        result = self.start_and_wait().json()
        self.assertEqual(result["menu"]["extras"], [])
        self.assertAlmostEqual(result["totals"]["kcal"], 1200, delta=2)

    def replace(self, source, key="lunch"):
        return self.client.post("/api/menu/generate", {
            "requestId": str(uuid4()), "sourceId": source["id"], "replace": key,
        }, content_type="application/json")

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_single_replacement_preserves_other_meals_and_recomputes_totals(self, complete):
        import json
        complete.return_value = self.ai_result
        original = self.start_and_wait().json()
        banana = Food.objects.get(name="Банан, свежий")
        complete.return_value = {"meals": [{
            "key": "lunch", "name": "Каша с бананом",
            "ingredients": [{"foodId": self.food.pk, "grams": 75}, {"foodId": banana.pk, "grams": 100}],
        }]}
        response = self.replace(original)
        self.assertEqual(response.status_code, 202)
        new = self.client.get(f"/api/menu/{response.json()['id']}").json()
        self.assertEqual(new["status"], "completed", new)
        query = json.loads(complete.call_args.args[1])
        self.assertEqual([m["key"] for m in query["meals"]], ["lunch"])
        self.assertEqual(query["targets"]["kcal"], 370)
        before, after = original["menu"]["meals"], new["menu"]["meals"]
        self.assertEqual(before[:1] + before[2:], after[:1] + after[2:])
        self.assertEqual(after[1]["name"], "Каша с бананом")
        self.assertEqual(new["totals"]["kcal"], 370 * 3.75 + float(banana.kcal))
        self.assertEqual(self.client.get(f"/api/menu/{original['id']}").json()["menu"], original["menu"])
        self.assertEqual(self.replace(new, "meal15").status_code, 404)
        self.client.post(f"/api/menu/{new['id']}/feedback", {"action": "accept"}, content_type="application/json")
        self.assertEqual(self.replace(new).status_code, 404)
        self.assertIn("Обед. Каша с бананом", Recipe.objects.values_list("name", flat=True))
        other = User.objects.create_user("other-menu-reader")
        other_profile = profile(other)
        other_profile.complete = True
        other_profile.save()
        self.client.force_login(other)
        self.assertEqual(self.replace(original).status_code, 404)

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_replacement_does_not_accept_renamed_same_ingredients(self, complete):
        complete.return_value = self.ai_result
        original = self.start_and_wait().json()
        complete.return_value = {"meals": [dict(self.ai_result["meals"][1], name="Новое название")]}
        response = self.replace(original)
        self.assertEqual(self.client.get(f"/api/menu/{response.json()['id']}").json()["status"], "failed")
        self.assertEqual(self.client.get("/api/menu").json()["latest"], original["id"])

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_offline_generation_and_replacement(self, complete):
        from studio.services.vision import MENU_NOT_CONFIGURED
        from studio.services.common import Problem
        complete.side_effect = Problem(MENU_NOT_CONFIGURED, 503)
        self.payload["preferences"] = ""
        with self.settings(DEBUG=True):
            original = self.start_and_wait().json()
            self.assertTrue(original["menu"]["local"])
            response = self.replace(original)
            new = self.client.get(f"/api/menu/{response.json()['id']}").json()
            self.assertEqual(new["status"], "completed")
            self.assertNotEqual(original["menu"]["meals"][1]["name"], new["menu"]["meals"][1]["name"])
            self.assertEqual(original["menu"]["meals"][2:], new["menu"]["meals"][2:])

    @mock.patch("studio.services.menu_generation.complete_json")
    def test_recipe_guide_survives_acceptance_but_not_ingredient_changes(self, complete):
        complete.return_value = self.ai_result
        menu = self.start_and_wait().json()
        response = self.client.post(f"/api/menu/{menu['id']}/feedback", {"action": "accept"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)
        saved = self.client.get("/api/recipes").json()["recipes"]
        self.assertEqual(len(saved), 4)
        dish = next(r for r in saved if r["guide"]["label"] == "Обед")
        self.assertEqual(dish["guide"]["steps"], self.ai_result["meals"][1]["steps"])
        self.assertEqual(dish["guide"]["name"], "Блюдо 1")
        Recipe.objects.filter(pk=dish["id"]).update(favorite=True)
        self.assertEqual(self.client.get("/api/recipes").json()["recipes"][0]["guide"], dish["guide"])
        Recipe.objects.filter(pk=dish["id"]).update(ingredients=[])
        self.assertIsNone(self.client.get("/api/recipes").json()["recipes"][0]["guide"])
