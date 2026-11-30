from django.test import SimpleTestCase

from studio.services.targets import ACTIVITY, estimate


def answers(sex="male", age=30, weight=80, height=180, activity=2):
    """Базовый «эталонный» набор ответов анкеты с возможностью переопределить поля."""
    return {"sex": sex, "age": age, "weight": weight, "height": height, "activity": activity}


class EstimateTypicalTest(SimpleTestCase):
    """Блок A. Типичные (усреднённые) значения."""

    def test_typical_male(self):
        # A-01: BMR = 10*80 + 6.25*180 - 5*30 + 5 = 1780; TDEE = 1780 * 1.55
        self.assertEqual(
            estimate(answers()),
            {"bmr": 1780.0, "tdee": 2759.0, "kcal": 2759,
             "protein": 138, "fat": 92, "carbs": 345},
        )

    def test_typical_female(self):
        # A-02: женская константа -161; BMR = 650 + 1031.25 - 150 - 161 = 1370.25
        self.assertEqual(
            estimate(answers(sex="female", weight=65, height=165, activity=1)),
            {"bmr": 1370.2, "tdee": 1884.1, "kcal": 1884,
             "protein": 94, "fat": 63, "carbs": 236},
        )

    def test_all_activity_levels(self):
        # A-03: один и тот же человек, прогон всех пяти коэффициентов
        expected_tdee = [2091.0, 2395.9, 2700.9, 3005.8, 3310.8]
        expected_kcal = [2091, 2396, 2701, 3006, 3311]
        for level in range(5):
            with self.subTest(activity=level):
                result = estimate(answers(age=25, weight=75, height=178, activity=level))
                self.assertEqual(result["bmr"], 1742.5)  # BMR не зависит от активности
                self.assertEqual(result["tdee"], expected_tdee[level])
                self.assertEqual(result["kcal"], expected_kcal[level])

    def test_activity_tuple_has_five_levels(self):
        # Защита от случайного изменения кортежа коэффициентов
        self.assertEqual(ACTIVITY, (1.2, 1.375, 1.55, 1.725, 1.9))


class EstimateAgeBoundsTest(SimpleTestCase):
    """Блок B. Границы возраста: анкета принимает 18–110, формула — только 19–78."""

    def test_age_18_rejected(self):
        # B-01. Риск: анкета пропускает 18 лет, формула молча отказывает
        self.assertEqual(estimate(answers(age=18)), {})

    def test_age_19_accepted(self):
        # B-02: нижняя граница формулы включена
        self.assertEqual(
            estimate(answers(age=19)),
            {"bmr": 1835.0, "tdee": 2844.2, "kcal": 2844,
             "protein": 142, "fat": 95, "carbs": 356},
        )

    def test_age_78_accepted(self):
        # B-03: верхняя граница формулы включена
        self.assertEqual(
            estimate(answers(age=78)),
            {"bmr": 1540.0, "tdee": 2387.0, "kcal": 2387,
             "protein": 119, "fat": 80, "carbs": 298},
        )

    def test_age_79_rejected(self):
        # B-04: анкета допускает до 110, формула — нет
        self.assertEqual(estimate(answers(age=79)), {})


class EstimateEnergyCorridorTest(SimpleTestCase):
    """Блоки C и D. Коридор 1200 <= TDEE <= 5000."""

    def test_below_1200_rejected(self):
        # C-01: BMR = 10*42.34 + 6.25*150 - 5*40 - 161 = 999.9; TDEE = 1199.88
        self.assertEqual(
            estimate(answers(sex="female", age=40, weight=42.34, height=150, activity=0)),
            {},
        )

    def test_exactly_1200_accepted(self):
        # C-02: нижняя граница включена в допуск; BMR ровно 1000.0, TDEE ровно 1200.0
        self.assertEqual(
            estimate(answers(sex="female", age=40, weight=42.35, height=150, activity=0)),
            {"bmr": 1000.0, "tdee": 1200.0, "kcal": 1200,
             "protein": 60, "fat": 40, "carbs": 150},
        )

    def test_just_above_1200_accepted(self):
        # C-03: TDEE = 1200.12
        self.assertEqual(
            estimate(answers(sex="female", age=40, weight=42.36, height=150, activity=0)),
            {"bmr": 1000.1, "tdee": 1200.1, "kcal": 1200,
             "protein": 60, "fat": 40, "carbs": 150},
        )

    def test_just_below_5000_accepted(self):
        # D-02: BMR = 10*152.6479 + 6.25*200 - 5*30 + 5 = 2631.479; TDEE = 4999.8101
        # Курьёз: kcal округляется ровно до 5000, хотя tdee < 5000
        self.assertEqual(
            estimate(answers(age=30, weight=152.6479, height=200, activity=4)),
            {"bmr": 2631.5, "tdee": 4999.8, "kcal": 5000,
             "protein": 250, "fat": 167, "carbs": 625},
        )

    def test_just_above_5000_rejected(self):
        # D-03: TDEE = 5000.0001 — отказ на одну десятитысячную ккал.
        # Ровно 5000.0 на коэффициенте 1.9 недостижимо из-за float (5000/1.9
        # не представимо точно), поэтому границу проверяем парой снизу/сверху.
        self.assertEqual(
            estimate(answers(age=30, weight=152.6579, height=200, activity=4)),
            {},
        )

    def test_clearly_above_5000_rejected(self):
        # D-04: TDEE = 5139.5
        self.assertEqual(
            estimate(answers(age=30, weight=160, height=200, activity=4)),
            {},
        )


class EstimateSexAndExtremesTest(SimpleTestCase):
    """Блоки E и F. Пол и экстремальные комбинации входов."""

    def test_sex_unspecified_rejected(self):
        # E-01. Риск: "unspecified" легально для анкеты, но формула молча отказывает
        self.assertEqual(estimate(answers(sex="unspecified")), {})

    def test_all_minimums_rejected(self):
        # F-01: BMR = 300 + 625 - 390 - 161 = 374; TDEE = 448.8 — под коридором
        self.assertEqual(
            estimate(answers(sex="female", age=78, weight=30, height=100, activity=0)),
            {},
        )

    def test_all_maximums_rejected(self):
        # F-02: BMR = 3500 + 1562.5 - 95 + 5 = 4972.5; TDEE = 9447.75 — над коридором
        self.assertEqual(
            estimate(answers(age=19, weight=350, height=250, activity=4)),
            {},
        )


class EstimateRoundingAndContractTest(SimpleTestCase):
    """Блок G. Комплексные проверки: округление, баланс БЖУ, формат ответа."""

    def test_bankers_rounding_on_half_calorie(self):
        # G-01: TDEE ровно 2500.5; round() в Python округляет к чётному:
        # kcal == 2500, а не 2501. В tdee при этом отображается 2500.5.
        self.assertEqual(
            estimate(answers(age=30, weight=110.375, height=180, activity=0)),
            {"bmr": 2083.8, "tdee": 2500.5, "kcal": 2500,
             "protein": 125, "fat": 83, "carbs": 313},
        )

    def test_macro_energy_balance(self):
        # G-02: доли 20/30/50 дают 100% энергии; погрешность от округления
        # граммов не превышает 1% от TDEE
        result = estimate(answers())
        macro_kcal = result["protein"] * 4 + result["fat"] * 9 + result["carbs"] * 4
        self.assertAlmostEqual(macro_kcal, result["tdee"], delta=result["tdee"] * 0.01)

    def test_output_format_contract(self):
        # G-03: bmr и tdee — с одним знаком; kcal/protein/fat/carbs — целые
        result = estimate(answers())
        self.assertEqual(set(result), {"bmr", "tdee", "kcal", "protein", "fat", "carbs"})
        for key in ("kcal", "protein", "fat", "carbs"):
            self.assertIsInstance(result[key], int, key)
        for key in ("bmr", "tdee"):
            self.assertAlmostEqual(result[key], round(result[key], 1), places=7)

    def test_rejection_is_always_empty_dict(self):
        # G-04: отказ — строго пустой dict, без частичных полей и исключений
        rejected = [
            answers(age=18),
            answers(age=79),
            answers(sex="unspecified"),
            answers(sex="female", age=40, weight=42.34, height=150, activity=0),
            answers(age=30, weight=160, height=200, activity=4),
        ]
        for case in rejected:
            with self.subTest(case=case):
                self.assertEqual(estimate(case), {})