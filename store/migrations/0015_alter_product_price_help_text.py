from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0014_inventorycategory_storagelocation_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="product",
            name="price",
            field=models.DecimalField(
                decimal_places=2,
                help_text="Product price in EGP",
                max_digits=10,
            ),
        ),
    ]
