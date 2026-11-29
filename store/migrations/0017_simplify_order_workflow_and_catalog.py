from django.db import migrations, models


def normalize_legacy_values(apps, schema_editor):
    Order = apps.get_model("store", "Order")
    CustomerPaymentMethod = apps.get_model("store", "CustomerPaymentMethod")
    # Preserve every existing order while collapsing internal production milestones
    # into the three factory decisions requested for the new workflow.
    Order.objects.filter(status="new").update(status="pending")
    Order.objects.filter(status__in=["in_production", "quality_check", "ready", "out_for_delivery"]).update(status="confirmed")
    # Previous card simulation values were not real settlements. Keep them unpaid.
    Order.objects.filter(payment_method="visa_demo").update(payment_method="card")
    Order.objects.filter(payment_status__in=["demo_pending", "demo_paid"]).update(payment_status="unpaid")
    CustomerPaymentMethod.objects.filter(method="visa_demo").update(method="card")


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0016_accountprofile_ordermessage_product_factory_labels"),
    ]

    operations = [
        migrations.RunPython(normalize_legacy_values, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="product",
            name="style",
            field=models.CharField(blank=True, help_text="Enter the style offered by the factory", max_length=80),
        ),
        migrations.AlterField(
            model_name="product",
            name="wood_type",
            field=models.CharField(blank=True, help_text="Enter the main material offered by the factory", max_length=80),
        ),
        migrations.AlterField(
            model_name="order",
            name="status",
            field=models.CharField(
                choices=[("pending", "New — waiting for factory"), ("confirmed", "Confirmed"), ("cancelled", "Cancelled"), ("delivered", "Delivered")],
                default="pending",
                max_length=24,
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="payment_method",
            field=models.CharField(
                choices=[("cash", "Cash"), ("card", "Visa / bank card")],
                default="cash",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="payment_status",
            field=models.CharField(choices=[("unpaid", "Unpaid"), ("paid", "Paid")], default="unpaid", max_length=20),
        ),
        migrations.AlterField(
            model_name="customerpaymentmethod",
            name="method",
            field=models.CharField(choices=[("cash", "Cash"), ("card", "Visa / bank card")], max_length=20),
        ),
        migrations.AlterField(
            model_name="customerpaymentmethod",
            name="nickname",
            field=models.CharField(blank=True, help_text="For example: Cash on delivery or Visa / bank card", max_length=60),
        ),
        migrations.AlterField(
            model_name="designrequest",
            name="requested_color",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AlterField(
            model_name="designrequest",
            name="requested_style",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AlterField(
            model_name="designrequest",
            name="requested_wood_type",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AlterField(
            model_name="customdesignorder",
            name="requested_style",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AlterField(
            model_name="customdesignorder",
            name="requested_color",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AlterField(
            model_name="customdesignorder",
            name="requested_wood_type",
            field=models.CharField(blank=True, max_length=80),
        ),
    ]
