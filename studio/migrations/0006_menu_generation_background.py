from django.db import migrations, models
from django.utils import timezone


def fill_updated(apps, schema_editor):
    MenuGeneration = apps.get_model("studio", "MenuGeneration")
    for generation in MenuGeneration.objects.filter(updated__isnull=True).iterator():
        generation.updated = generation.created or timezone.now()
        generation.save(update_fields=["updated"])


class Migration(migrations.Migration):

    dependencies = [
        ("studio", "0005_menu_generation"),
    ]

    operations = [
        migrations.AddField(
            model_name="menugeneration",
            name="request_payload",
            field=models.JSONField(default=dict),
        ),
        migrations.AddField(
            model_name="menugeneration",
            name="error",
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name="menugeneration",
            name="updated",
            field=models.DateTimeField(null=True),
        ),
        migrations.RunPython(fill_updated, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="menugeneration",
            name="updated",
            field=models.DateTimeField(auto_now=True),
        ),
    ]
