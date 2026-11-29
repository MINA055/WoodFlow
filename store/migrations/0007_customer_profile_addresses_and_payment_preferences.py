from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("store", "0006_product_standard_sizes_and_orderitem_dimensions"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="building_number",
            field=models.CharField(blank=True, help_text="Building or house number", max_length=100),
        ),
        migrations.AddField(
            model_name="order",
            name="floor_number",
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name="order",
            name="apartment_number",
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name="order",
            name="delivery_area",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="order",
            name="delivery_city",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="order",
            name="delivery_instructions",
            field=models.TextField(blank=True, help_text="Gate code, landmark or delivery directions"),
        ),
        migrations.AlterField(
            model_name="order",
            name="address",
            field=models.TextField(help_text="Street address or address line"),
        ),
        migrations.CreateModel(
            name="CustomerAddress",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("label", models.CharField(default="Home", help_text="For example: Home, Work or Parents", max_length=40)),
                ("recipient_name", models.CharField(max_length=140)),
                ("phone", models.CharField(max_length=30)),
                ("alternative_phone", models.CharField(blank=True, max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("street_address", models.TextField(help_text="Street name, house or street number")),
                ("building_number", models.CharField(blank=True, help_text="Building or house number", max_length=100)),
                ("floor_number", models.CharField(blank=True, max_length=30)),
                ("apartment_number", models.CharField(blank=True, max_length=30)),
                ("area", models.CharField(blank=True, max_length=100)),
                ("city", models.CharField(blank=True, max_length=100)),
                ("delivery_instructions", models.TextField(blank=True, help_text="Landmark or delivery instructions")),
                ("is_default", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="customer_addresses", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-is_default", "label", "id"]},
        ),
        migrations.CreateModel(
            name="CustomerPaymentMethod",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("method", models.CharField(choices=[("cash", "Cash"), ("visa_demo", "Visa (Demo only)")], max_length=20)),
                ("nickname", models.CharField(blank=True, help_text="For example: Cash on delivery or Visa (demo)", max_length=60)),
                ("is_default", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="customer_payment_methods", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-is_default", "id"]},
        ),
        migrations.AddConstraint(
            model_name="customerpaymentmethod",
            constraint=models.UniqueConstraint(fields=("user", "method"), name="unique_customer_payment_method"),
        ),
    ]
