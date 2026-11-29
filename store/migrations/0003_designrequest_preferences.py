from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("store", "0002_product_image_designrequest")]

    operations = [
        migrations.AlterField(
            model_name="designrequest",
            name="status",
            field=models.CharField(choices=[("pending", "Pending"), ("generated", "Image generated"), ("unavailable", "Local image engine not connected"), ("failed", "Generation failed")], default="pending", max_length=20),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="category_label",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="requested_style",
            field=models.CharField(blank=True, max_length=20),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="requested_color",
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="requested_wood_type",
            field=models.CharField(blank=True, max_length=20),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="dimensions",
            field=models.CharField(blank=True, max_length=160),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="extra_notes",
            field=models.TextField(blank=True, max_length=1200),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="generation_prompt",
            field=models.TextField(blank=True, help_text="Prompt sent to the optional local image model"),
        ),
    ]
