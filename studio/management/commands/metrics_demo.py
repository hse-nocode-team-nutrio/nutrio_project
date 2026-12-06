from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from studio.models import Activity, Profile
from studio.services.common import event


class Command(BaseCommand):
    help = "Создать изолированную контрольную когорту из четырёх учебных аккаунтов."

    @transaction.atomic
    def handle(self, **kwargs):
        User = get_user_model()
        base = timezone.localdate() - timedelta(days=10)
        for n, stages in enumerate((4, 3, 2, 1), 1):
            user, created = User.objects.get_or_create(username=f"metrics-fixture-{n}")
            if not created:
                if not Profile.objects.filter(user=user, is_test=True).exists():
                    raise CommandError("Имя контрольного аккаунта уже занято.")
                continue
            user.set_unusable_password()
            start = timezone.make_aware(datetime.combine(base, time(10)))
            user.date_joined = start
            user.save()
            Profile.objects.create(user=user, is_test=True, complete=stages >= 2)
            events = [
                ("registration_completed", 0),
                ("onboarding_completed", 0),
                ("food_log_saved", 0),
                ("diary_reopened", 1),
            ][:stages]
            if n == 1:
                events += [
                    ("recipe_created", 0),
                    ("recipe_saved", 0),
                    ("photo_analysis_started", 0),
                    ("photo_analysis_failed", 0),
                    ("photo_analysis_started", 1),
                    ("photo_analysis_completed", 1),
                    ("agent_message_sent", 0),
                    ("agent_response_received", 0),
                    ("agent_message_sent", 1),
                    ("agent_popup_shown", 0),
                    ("agent_popup_clicked", 0),
                    ("agent_popup_shown", 1),
                    ("agent_disabled", 1),
                    ("food_log_saved", 3),
                    ("diary_reopened", 7),
                ]
            for i, (kind, day_offset) in enumerate(events):
                event(user, kind)
                activity = Activity.objects.filter(user=user, kind=kind).latest("pk")
                activity.at = start + timedelta(minutes=i, days=day_offset)
                activity.save(update_fields=["at"])
        self.stdout.write(
            f"Учебная когорта 4 → 3 → 2 → 1, события D1/D7 и функций. Начало периода {base}."
        )
