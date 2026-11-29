from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0008_ai_concept_gallery_and_custom_quotes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="designrequest",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("generated", "Image generated"),
                    ("unavailable", "Image generation not connected"),
                    ("failed", "Generation failed"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="designrequest",
            name="generation_prompt",
            field=models.TextField(
                blank=True,
                help_text="Prompt sent to the configured image-generation model",
            ),
        ),
    ]
