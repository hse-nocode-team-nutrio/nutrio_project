import django.db.models.deletion

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("studio", "0004_cooked_vegetables_and_favorites"),
        migrations.swappable_dependency(
            settings.AUTH_USER_MODEL
        ),
    ]

    operations = [
        migrations.CreateModel(
            name="MenuGeneration",

            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID"
                    )
                ),

                ("request_id", models.UUIDField()),

                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "В обработке"),
                            ("completed", "Завершено"),
                            ("failed", "Ошибка")
                        ],
                        default="pending",
                        max_length=12
                    )
                ),

                ("targets", models.JSONField(default=dict)),
                ("menu", models.JSONField(default=dict)),
                ("totals", models.JSONField(default=dict)),

                ("within_target", models.BooleanField(null=True)),
                ("accepted", models.BooleanField(null=True)),

                ("rating", models.PositiveSmallIntegerField(null=True)),
                ("comment", models.CharField(blank=True, max_length=500)),

                ("is_test", models.BooleanField(default=False)),

                ("created", models.DateTimeField(auto_now_add=True)),
                ("completed", models.DateTimeField(null=True)),
                ("decided", models.DateTimeField(null=True)),
                ("rated", models.DateTimeField(null=True)),

                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="menu_generations",
                        to=settings.AUTH_USER_MODEL
                    )
                ),
            ],

            options={
                "indexes": [
                    models.Index(
                        fields=["user", "created"],
                        name="studio_men_user_id_6caef2_idx"
                    )
                ],

                "constraints": [
                    models.UniqueConstraint(
                        fields=("user", "request_id"),
                        name="studio_unique_menu_request"
                    )
                ],
            },
        ),
    ]