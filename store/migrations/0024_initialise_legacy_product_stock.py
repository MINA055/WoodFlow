from django.db import migrations


def mark_uninventoried_products_unavailable(apps, schema_editor):
    Product = apps.get_model("store", "Product")
    Product.objects.using(schema_editor.connection.alias).filter(stock_quantity__isnull=True).update(stock_quantity=0)


class Migration(migrations.Migration):
    dependencies = [("store", "0023_product_stock_and_home_hero")]

    operations = [
        migrations.RunPython(mark_uninventoried_products_unavailable, migrations.RunPython.noop),
    ]
