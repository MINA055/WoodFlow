from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0005_order_customer_account"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="standard_sizes",
            field=models.CharField(
                blank=True,
                help_text="Comma-separated standard Length × Width presets in cm, e.g. 120x80, 140x80, 160x90",
                max_length=600,
            ),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="requested_length_cm",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=7, null=True),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="requested_width_cm",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=7, null=True),
        ),
    ]
