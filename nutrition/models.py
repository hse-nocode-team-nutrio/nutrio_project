from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import Q

NUTRIENTS = ("kcal", "protein", "fat", "carbs")
USER = settings.AUTH_USER_MODEL


class Food(models.Model):
    # Each row is an immutable nutritional reference, including private label entries.
    owner = models.ForeignKey(USER, null=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    kcal = models.DecimalField(max_digits=6, decimal_places=2)
    protein = models.DecimalField(max_digits=5, decimal_places=2)
    fat = models.DecimalField(max_digits=5, decimal_places=2)
    carbs = models.DecimalField(max_digits=5, decimal_places=2)
    source = models.URLField(blank=True)
    ai_generated = models.BooleanField(default=False)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_personal_food"),
        ]

    def __str__(self):
        return self.name

    @classmethod
    def available(cls, user):
        public = Q(owner__isnull=True)
        return cls.objects.filter(public | Q(owner=user)) if user.is_authenticated else cls.objects.filter(public)

    def portion(self, grams):
        return {name: getattr(self, name) * grams / Decimal(100) for name in NUTRIENTS}


class Favorite(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    food = models.ForeignKey(Food, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "food"], name="unique_favorite")]


class Entry(models.Model):
    class Mode(models.TextChoices):
        JOURNAL = "journal", "Дневник"
        PLAN = "plan", "План"

    class Meal(models.TextChoices):
        BREAKFAST = "breakfast", "Завтрак"
        LUNCH = "lunch", "Обед"
        DINNER = "dinner", "Ужин"
        SNACK = "snack", "Перекус"

    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    day = models.DateField()
    mode = models.CharField(max_length=8, choices=Mode)
    meal = models.CharField(max_length=12, choices=Meal)
    food = models.ForeignKey(Food, on_delete=models.RESTRICT)
    grams = models.DecimalField(max_digits=7, decimal_places=2)
    request_id = models.UUIDField(default=uuid4)
    revision = models.PositiveIntegerField(default=1)
    from_plan = models.OneToOneField("self", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="recorded_entry")

    class Meta:
        indexes = [models.Index(fields=["user", "mode", "day"])]
        constraints = [
            models.UniqueConstraint(fields=["user", "request_id"], name="unique_entry_request"),
            models.CheckConstraint(condition=Q(grams__gt=0), name="positive_grams"),
        ]

    @property
    def nutrients(self):
        return self.food.portion(self.grams)


class Event(models.Model):
    class Kind(models.TextChoices):
        SIGNUP = "signup", "Регистрация"
        PLANNED = "planned", "Запланировано порций"
        RECORDED = "recorded", "Записано порций"

    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, choices=Kind)
    created_at = models.DateTimeField(auto_now_add=True)
