from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("store", "0011_bilingual_library_order_audit_hierarchy")]

    operations = [
        migrations.AlterField(
            model_name="designrequest",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("generated", "Legacy generated image retained"),
                    ("unavailable", "Legacy generation unavailable record"),
                    ("failed", "Legacy failed-generation record"),
                    ("library_matched", "Matched from local image library"),
                    ("no_library_match", "No matching local design found"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="designrequest",
            name="generation_prompt",
            field=models.TextField(blank=True, help_text="Legacy metadata retained for historical records; no image-generation service is used."),
        ),
    ]
