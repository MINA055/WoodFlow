from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0015_alter_product_price_help_text"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AccountProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="woodflow_profile", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="OrderMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("body", models.TextField(max_length=3000)),
                ("is_read", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("author", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="woodflow_sent_order_messages", to=settings.AUTH_USER_MODEL)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="store.order")),
            ],
            options={"ordering": ["created_at", "id"], "verbose_name": "Customer message", "verbose_name_plural": "Customer messages"},
        ),
        migrations.AlterField(
            model_name="product",
            name="style",
            field=models.CharField(blank=True, help_text="Enter the style name used by your factory", max_length=80),
        ),
        migrations.AlterField(
            model_name="product",
            name="wood_type",
            field=models.CharField(blank=True, help_text="Enter the wood/material name used by your factory", max_length=80),
        ),
        migrations.AlterField(
            model_name="order",
            name="payment_method",
            field=models.CharField(choices=[("cash", "Cash"), ("visa_demo", "Visa / Bank card")], default="cash", max_length=20),
        ),
        migrations.AlterField(
            model_name="order",
            name="payment_status",
            field=models.CharField(choices=[("unpaid", "Unpaid"), ("paid", "Paid"), ("demo_pending", "Card payment pending"), ("demo_paid", "Card payment recorded")], default="unpaid", max_length=20),
        ),
    ]
