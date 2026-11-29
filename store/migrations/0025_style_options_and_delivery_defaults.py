from django.db import migrations, models


def enable_delivery_for_existing_areas(apps, schema_editor):
    District = apps.get_model("store", "District")
    District.objects.using(schema_editor.connection.alias).filter(
        is_active=True,
        admin_level="district",
    ).update(is_deliverable=True)


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0024_initialise_legacy_product_stock"),
    ]

    operations = [
        migrations.AddField(
            model_name="orderitem",
            name="requested_style",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.AlterField(
            model_name="product",
            name="style",
            field=models.CharField(blank=True, help_text="Comma-separated style options entered by the factory", max_length=600),
        ),
        migrations.AlterField(
            model_name="district",
            name="is_deliverable",
            field=models.BooleanField(default=True),
        ),
        migrations.RunPython(enable_delivery_for_existing_areas, migrations.RunPython.noop),
    ]
