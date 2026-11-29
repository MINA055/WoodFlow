from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0004_product_wood_options_and_orderitem_wood"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="customer",
            field=models.ForeignKey(
                blank=True,
                help_text="Customer account that owns this order.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="woodflow_orders",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
