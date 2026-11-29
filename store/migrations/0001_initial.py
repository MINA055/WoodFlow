import uuid
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Category",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, unique=True)),
                ("slug", models.SlugField(blank=True, max_length=100, unique=True)),
                ("description", models.CharField(blank=True, max_length=240)),
            ],
            options={"ordering": ["name"], "verbose_name_plural": "Categories"},
        ),
        migrations.CreateModel(
            name="Material",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
                ("unit", models.CharField(default="piece", max_length=30)),
                ("quantity", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("reorder_level", models.DecimalField(decimal_places=2, default=5, max_digits=12)),
                ("supplier_name", models.CharField(blank=True, max_length=140)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Order",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("order_number", models.CharField(blank=True, editable=False, max_length=32, unique=True)),
                ("public_token", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("customer_name", models.CharField(max_length=140)),
                ("phone", models.CharField(max_length=30)),
                ("alternative_phone", models.CharField(blank=True, max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("address", models.TextField()),
                ("customer_notes", models.TextField(blank=True, help_text="Delivery details or special instructions")),
                ("status", models.CharField(choices=[("new", "New"), ("confirmed", "Confirmed"), ("in_production", "In Production"), ("quality_check", "Quality Check"), ("ready", "Ready for Delivery"), ("out_for_delivery", "Out for Delivery"), ("delivered", "Delivered"), ("cancelled", "Cancelled")], default="new", max_length=24)),
                ("payment_method", models.CharField(choices=[("cash", "Cash"), ("visa_demo", "Visa (Demo only)")], default="cash", max_length=20)),
                ("payment_status", models.CharField(choices=[("unpaid", "Unpaid"), ("paid", "Paid"), ("demo_pending", "Visa demo pending"), ("demo_paid", "Visa demo completed (not a real payment)")], default="unpaid", max_length=20)),
                ("estimated_delivery", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="Product",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=140)),
                ("slug", models.SlugField(blank=True, max_length=160, unique=True)),
                ("description", models.TextField(blank=True)),
                ("style", models.CharField(choices=[("modern", "Modern"), ("classic", "Classic"), ("minimal", "Minimal"), ("rustic", "Rustic / Natural")], default="modern", max_length=20)),
                ("wood_type", models.CharField(choices=[("natural_wood", "Natural wood"), ("mdf", "MDF / engineered board"), ("plywood", "Plywood"), ("mixed", "Mixed materials")], default="mdf", max_length=20)),
                ("available_colors", models.CharField(help_text="Comma-separated, e.g. Beige, Oak, Brown", max_length=240)),
                ("price", models.DecimalField(decimal_places=2, help_text="Illustrative demo price in EGP", max_digits=10)),
                ("dimensions", models.CharField(blank=True, help_text="Optional size or available size range", max_length=120)),
                ("is_customizable", models.BooleanField(default=False)),
                ("is_available", models.BooleanField(default=True)),
                ("is_active", models.BooleanField(default=True)),
                ("image_url", models.URLField(blank=True, help_text="Optional product image URL")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("category", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="products", to="store.category")),
            ],
            options={"ordering": ["category__name", "name"]},
        ),
        migrations.CreateModel(
            name="OrderItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity", models.PositiveIntegerField(default=1)),
                ("unit_price", models.DecimalField(decimal_places=2, max_digits=10)),
                ("requested_color", models.CharField(blank=True, max_length=80)),
                ("requested_size", models.CharField(blank=True, max_length=120)),
                ("customization_notes", models.TextField(blank=True)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="store.order")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="order_items", to="store.product")),
            ],
        ),
    ]
