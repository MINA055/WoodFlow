from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="image",
            field=models.ImageField(blank=True, help_text="Upload a product photo from your computer", upload_to="products/"),
        ),
        migrations.CreateModel(
            name="DesignRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("prompt", models.TextField(help_text="Customer's requested furniture design", max_length=1800)),
                ("budget", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("generated", "Image generated"), ("unavailable", "AI not configured"), ("failed", "Generation failed")], default="pending", max_length=20)),
                ("generated_image", models.ImageField(blank=True, upload_to="designs/%Y/%m/")),
                ("error_message", models.CharField(blank=True, max_length=240)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("matched_products", models.ManyToManyField(blank=True, related_name="design_requests", to="store.product")),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
