from uuid import uuid4

from django.conf import settings
from django.db import models

from nutrition.models import Food

USER = settings.AUTH_USER_MODEL


class Profile(models.Model):
    user = models.OneToOneField(USER, on_delete=models.CASCADE, related_name="wellness")
    step = models.PositiveSmallIntegerField(default=1)
    complete = models.BooleanField(default=False)
    avatar = models.BinaryField(default=bytes, blank=True)
    answers = models.JSONField(default=dict)
    targets = models.JSONField(default=dict)
    micro_targets = models.JSONField(default=dict)
    preferences = models.JSONField(default=dict)
    consent_at = models.DateTimeField(null=True)
    is_test = models.BooleanField(default=False)


class FoodDetail(models.Model):
    food = models.OneToOneField(Food, on_delete=models.CASCADE, related_name="detail")
    micros = models.JSONField(default=dict)
    category = models.CharField(max_length=80, default="Другие продукты", db_index=True)
    aliases = models.CharField(max_length=300, blank=True)
    state = models.CharField(max_length=80, blank=True)
    allergens = models.JSONField(default=list)
    search_text = models.TextField(blank=True)


class Recipe(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    ingredients = models.JSONField()
    totals = models.JSONField()
    portions = models.PositiveSmallIntegerField()
    cooked_weight = models.FloatField(null=True)
    favorite = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)
    created = models.DateTimeField(auto_now_add=True)


class Log(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    day = models.DateField()
    meal = models.CharField(max_length=12)
    name = models.CharField(max_length=120)
    ingredients = models.JSONField()
    # Nutrients and weight of one reference serving, frozen at confirmation.
    totals = models.JSONField()
    weight = models.FloatField(null=True)
    amount = models.FloatField(default=1)
    method = models.CharField(max_length=12)
    revision = models.PositiveIntegerField(default=1)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "day"])]


class Conversation(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    created = models.DateTimeField(auto_now_add=True)


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, related_name="messages", on_delete=models.CASCADE)
    role = models.CharField(max_length=12)
    body = models.TextField()
    sources = models.JSONField(default=list)
    created = models.DateTimeField(auto_now_add=True)


class Activity(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    kind = models.CharField(max_length=40, db_index=True)
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    is_test = models.BooleanField(default=False)
    # Permitted metadata only. No diary, photo, chat or health information.


class Receipt(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    key = models.UUIDField(default=uuid4)
    stamp = models.CharField(max_length=64)
    result = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="studio_unique_command")]


class Notice(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    code = models.CharField(max_length=32)
    at = models.DateTimeField(auto_now_add=True)
    action = models.CharField(max_length=12, blank=True)

class MenuGeneration(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "В обработке"
        COMPLETED = "completed", "Завершено"
        FAILED = "failed", "Ошибка"

    user = models.ForeignKey(
        USER,
        on_delete=models.CASCADE,
        related_name="menu_generations"
    )
    request_id = models.UUIDField()
    status = models.CharField(
        max_length=12,
        choices=Status,
        default=Status.PENDING
    )

    # Вход сохраняется до запуска фоновой задачи, чтобы HTTP-запрос
    # не ждал ответа языковой модели.
    request_payload = models.JSONField(default=dict)
    targets = models.JSONField(default=dict)
    menu = models.JSONField(default=dict)
    totals = models.JSONField(default=dict)
    error = models.CharField(max_length=500, blank=True)

    within_target = models.BooleanField(null=True)
    accepted = models.BooleanField(null=True)
    saved_recipes = models.ManyToManyField(
        Recipe,
        blank=True,
        related_name="menu_generations",
    )

    rating = models.PositiveSmallIntegerField(null=True)
    comment = models.CharField(max_length=500, blank=True)

    is_test = models.BooleanField(default=False)

    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    completed = models.DateTimeField(null=True)
    decided = models.DateTimeField(null=True)
    rated = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "request_id"],
                name="studio_unique_menu_request"
            )
        ]
        indexes = [
            models.Index(
                fields=["user", "created"],
                name="studio_men_user_id_6caef2_idx"
            )
        ]