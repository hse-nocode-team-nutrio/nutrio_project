from datetime import datetime, time

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from studio.analytics import report
from studio.models import Activity, Profile

User = get_user_model()


class AnalyticsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.start = timezone.datetime(2026, 1, 1).date()
        cls.end = timezone.datetime(2026, 1, 31).date()
        cls.u1 = cls.make_user("u1@example.com", "2026-01-01")
        cls.u2 = cls.make_user("u2@example.com", "2026-01-02")
        cls.u3 = cls.make_user("u3@example.com", "2026-01-30")
        cls.test_user = cls.make_user("fixture@example.com", "2026-01-01", is_test=True)
        cls.regular = cls.make_user("regular@example.com", "2025-12-01")
        cls.staff = cls.make_user("staff@example.com", "2025-12-01", is_staff=True)
        cls.superuser = cls.make_user(
            "root@example.com", "2025-12-01", is_staff=True, is_superuser=True
        )

        for user, events in {
            cls.u1: [
                ("registration_completed", "2026-01-01"),
                ("onboarding_completed", "2026-01-01"),
                ("food_log_saved", "2026-01-01"),
                ("diary_reopened", "2026-01-02"),
                ("food_log_saved", "2026-01-03"),
                ("recipe_created", "2026-01-03"),
                ("photo_analysis_started", "2026-01-03"),
                ("photo_analysis_failed", "2026-01-03"),
                ("photo_analysis_started", "2026-01-03"),
                ("photo_analysis_completed", "2026-01-03"),
                ("agent_message_sent", "2026-01-03"),
                ("agent_response_received", "2026-01-03"),
                ("agent_message_sent", "2026-01-03"),
                ("agent_popup_shown", "2026-01-03"),
                ("agent_popup_clicked", "2026-01-03"),
                ("diary_reopened", "2026-01-08"),
            ],
            cls.u2: [
                ("registration_completed", "2026-01-02"),
                ("onboarding_completed", "2026-01-02"),
                ("food_log_saved", "2026-01-02"),
            ],
            cls.u3: [("registration_completed", "2026-01-30")],
            cls.test_user: [
                ("registration_completed", "2026-01-01"),
                ("food_log_saved", "2026-01-01"),
            ],
        }.items():
            for index, (kind, day) in enumerate(events):
                cls.add_event(user, kind, day, minute=index)

    @staticmethod
    def make_user(username, joined, **flags):
        is_test = flags.pop("is_test", False)
        user = User.objects.create_user(username=username, email=username, **flags)
        user.date_joined = timezone.make_aware(datetime.combine(date_value(joined), time(9)))
        user.save(update_fields=["date_joined"])
        Profile.objects.create(user=user, complete=True, is_test=is_test)
        return user

    @staticmethod
    def add_event(user, kind, day, minute=0):
        activity = Activity.objects.create(user=user, kind=kind, is_test=user.wellness.is_test)
        activity.at = timezone.make_aware(
            datetime.combine(date_value(day), time(10, minute % 60))
        )
        activity.save(update_fields=["at"])

    def test_report_calculates_funnel_activity_features_and_retention(self):
        metrics = report(self.start, self.end, is_test=False)

        self.assertEqual(metrics["users"], 4)  # u1, u2, u3 и regular; staff/superuser исключены.
        self.assertEqual(metrics["registered"], 3)
        self.assertEqual(metrics["onboarded"], 2)
        self.assertEqual(metrics["firstLog"], 2)
        self.assertEqual(metrics["returned"], 1)
        self.assertEqual(metrics["registrationConversion"], 66.7)
        self.assertEqual(metrics["logConversion"], 100.0)
        self.assertEqual(metrics["returnConversion"], 50.0)
        self.assertEqual(metrics["activeUsers"], 3)
        self.assertEqual(metrics["averageDau"], 0.2)
        self.assertEqual(metrics["logs"], 3)
        self.assertEqual(metrics["loggingUsers"], 2)
        self.assertEqual(metrics["logsPerUser"], 1.5)
        self.assertEqual(metrics["recipes"], 1)
        self.assertEqual(metrics["recipeAuthors"], 1)
        self.assertEqual(metrics["photos"], 2)
        self.assertEqual(metrics["photoSuccessRate"], 50.0)
        self.assertEqual(metrics["photoErrorRate"], 50.0)
        self.assertEqual(metrics["chats"], 2)
        self.assertEqual(metrics["chatResponseRate"], 50.0)
        self.assertEqual(metrics["popupRate"], 100.0)
        self.assertEqual(metrics["d1Eligible"], 3)
        self.assertEqual(metrics["d1Returned"], 1)
        self.assertEqual(metrics["d1Retention"], 33.3)
        self.assertEqual(metrics["d7Eligible"], 2)
        self.assertEqual(metrics["d7Returned"], 1)
        self.assertEqual(metrics["d7Retention"], 50.0)
        self.assertEqual(metrics["adoption"]["diary"], {"users": 2, "rate": 66.7})
        self.assertEqual(metrics["adoption"]["recipes"], {"users": 1, "rate": 33.3})
        self.assertEqual(len(metrics["daily"]), 31)
        self.assertEqual(metrics["daily"][0]["activeUsers"], 1)
        self.assertEqual(metrics["daily"][1]["activeUsers"], 2)
        self.assertEqual(metrics["daily"][1]["registrations"], 1)

    def test_test_data_is_isolated_and_empty_rates_are_null(self):
        test_metrics = report(self.start, self.end, is_test=True)
        self.assertEqual(test_metrics["registered"], 1)
        self.assertEqual(test_metrics["activeUsers"], 1)
        self.assertEqual(test_metrics["logs"], 1)

        empty = report(timezone.datetime(2026, 2, 1).date(), timezone.datetime(2026, 2, 7).date(), False)
        self.assertEqual(empty["activeUsers"], 0)
        self.assertEqual(empty["averageDau"], 0)
        self.assertIsNone(empty["registrationConversion"])
        self.assertIsNone(empty["d1Retention"])
        self.assertIsNone(empty["photoSuccessRate"])
        self.assertIsNone(empty["logsPerUser"])

    def test_api_and_page_require_superuser(self):
        for user in (self.regular, self.staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get("/api/analytics").status_code, 403)
            self.assertEqual(self.client.get("/admin/analytics").status_code, 403)

        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get("/admin/analytics").status_code, 200)
        response = self.client.get("/api/analytics", {"start": "2026-01-01", "end": "2026-01-31"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["metrics"]["registered"], 3)
        self.assertEqual(response.json()["comparison"], {"start": "2025-12-01", "end": "2025-12-31"})

    def test_api_validates_period(self):
        self.client.force_login(self.superuser)
        invalid_order = self.client.get("/api/analytics", {"start": "2026-02-01", "end": "2026-01-01"})
        self.assertEqual(invalid_order.status_code, 400)
        too_long = self.client.get("/api/analytics", {"start": "2025-01-01", "end": "2026-01-02"})
        self.assertEqual(too_long.status_code, 400)


def date_value(value):
    return timezone.datetime.fromisoformat(value).date()
