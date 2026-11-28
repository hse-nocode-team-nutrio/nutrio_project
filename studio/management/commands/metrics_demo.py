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
        base = timezone.localdate() - timedelta(days=2)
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
            events = ["registration_completed", "onboarding_completed", "food_log_saved", "diary_reopened"][
                :stages
            ]
            if n == 1:
                events += [
                    "recipe_created",
                    "recipe_saved",
                    "photo_analysis_started",
                    "photo_analysis_failed",
                    "agent_message_sent",
                    "agent_popup_shown",
                    "agent_popup_clicked",
                    "agent_disabled",
                ]
            for i, kind in enumerate(events):
                event(user, kind)
                Activity.objects.filter(user=user, kind=kind).update(
                    at=start + timedelta(minutes=i, days=int(kind == "diary_reopened"))
                )
        self.stdout.write(f"Учебная когорта 4 → 3 → 2 → 1. Начало периода {base}.")
