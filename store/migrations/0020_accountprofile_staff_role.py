from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("store", "0019_site_content_and_social_links")]

    operations = [
        migrations.AddField(
            model_name="accountprofile",
            name="staff_role",
            field=models.CharField(
                blank=True,
                choices=[
                    ("orders", "Order operations"),
                    ("support", "Customer support"),
                    ("catalogue", "Product catalogue"),
                ],
                default="orders",
                max_length=24,
            ),
        ),
    ]
