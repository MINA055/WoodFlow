from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0022_delivery_coverage_and_original_discovery"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="stock_quantity",
            field=models.PositiveIntegerField(blank=True, default=None, help_text="Available finished-product units. Leave unset only for legacy products awaiting a stock count.", null=True),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="stock_reserved_quantity",
            field=models.PositiveIntegerField(default=0, editable=False),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_kicker_en",
            field=models.CharField(blank=True, default="WOODFLOW · FURNITURE MADE PERSONAL", max_length=180),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_kicker_ar",
            field=models.CharField(blank=True, default="وود فلو · أثاث على ذوقك", max_length=180),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_heading_en",
            field=models.CharField(blank=True, default="Make room for", max_length=180),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_heading_ar",
            field=models.CharField(blank=True, default="سيب مساحة لـ", max_length=180),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_emphasis_en",
            field=models.CharField(blank=True, default="better living.", max_length=180),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_emphasis_ar",
            field=models.CharField(blank=True, default="حياة أجمل.", max_length=180),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_body_en",
            field=models.TextField(blank=True, default="Furniture that fits the way you live. Explore the collection, choose the details that matter, and let the factory bring your idea to life."),
        ),
        migrations.AddField(
            model_name="sitecontent",
            name="hero_body_ar",
            field=models.TextField(blank=True, default="أثاث يناسب طريقة حياتك. استكشف المجموعة، واختار التفاصيل اللي تهمك، وسيب المصنع يحوّل فكرتك لقطعة حقيقية."),
        ),
        migrations.CreateModel(
            name="ProductStockMovement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("movement_type", models.CharField(choices=[("opening", "Opening stock"), ("adjustment", "Stock adjustment"), ("order", "Order reservation"), ("release", "Order cancellation / release")], max_length=16)),
                ("quantity_change", models.IntegerField(help_text="Positive adds stock; negative reserves/removes stock")),
                ("balance_after", models.PositiveIntegerField(blank=True, null=True)),
                ("reason", models.CharField(blank=True, max_length=240)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("order", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="product_stock_movements", to="store.order")),
                ("order_item", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="stock_movements", to="store.orderitem")),
                ("performed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="woodflow_product_stock_movements", to=settings.AUTH_USER_MODEL)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="stock_movements", to="store.product")),
            ],
            options={
                "verbose_name": "Finished product stock movement",
                "verbose_name_plural": "Finished product stock movements",
                "ordering": ["-created_at", "-pk"],
            },
        ),
    ]
