from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0003_designrequest_preferences"),
    ]

    operations = [
        migrations.AlterField(
            model_name="product",
            name="available_colors",
            field=models.CharField(
                blank=True,
                help_text="Comma-separated options the factory actually offers, e.g. Beige, Oak, Brown",
                max_length=240,
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="available_wood_types",
            field=models.CharField(
                blank=True,
                help_text="Comma-separated wood/material options this product can be made in, e.g. Beech, Oak, MDF, Plywood",
                max_length=240,
            ),
        ),
        migrations.AddField(
            model_name="orderitem",
            name="requested_wood_type",
            field=models.CharField(blank=True, max_length=80),
        ),
    ]
