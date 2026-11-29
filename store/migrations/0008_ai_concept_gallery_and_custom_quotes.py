from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("store", "0007_customer_profile_addresses_and_payment_preferences"),
    ]

    operations = [
        migrations.AlterField(
            model_name="designrequest",
            name="generated_image",
            field=models.ImageField(blank=True, upload_to="private_designs/previews/%Y/%m/"),
        ),
        migrations.AddField(
            model_name="designrequest",
            name="customer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="woodflow_design_requests",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.CreateModel(
            name="DesignConceptImage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("image", models.ImageField(upload_to="private_designs/concepts/%Y/%m/")),
                ("variation_number", models.PositiveSmallIntegerField(default=1)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("design_request", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="concept_images", to="store.designrequest")),
            ],
            options={"ordering": ["variation_number", "id"]},
        ),
        migrations.AddConstraint(
            model_name="designconceptimage",
            constraint=models.UniqueConstraint(fields=("design_request", "variation_number"), name="unique_design_concept_variation"),
        ),
        migrations.CreateModel(
            name="CustomDesignOrder",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("request_number", models.CharField(blank=True, editable=False, max_length=32, unique=True)),
                ("prompt", models.TextField(max_length=1800)),
                ("category_label", models.CharField(blank=True, max_length=80)),
                ("requested_style", models.CharField(blank=True, choices=[("modern", "Modern"), ("classic", "Classic"), ("minimal", "Minimal"), ("rustic", "Rustic / Natural")], max_length=30)),
                ("requested_color", models.CharField(blank=True, choices=[("", "Any color"), ("beige", "Beige / Cream"), ("white", "White / Off-white"), ("brown", "Brown / Walnut"), ("oak", "Natural Oak"), ("grey", "Grey"), ("black", "Black"), ("green", "Soft Green / Sage")], max_length=50)),
                ("requested_wood_type", models.CharField(blank=True, choices=[("natural_wood", "Natural wood"), ("mdf", "MDF / engineered board"), ("plywood", "Plywood"), ("mixed", "Mixed materials")], max_length=60)),
                ("dimensions", models.CharField(blank=True, max_length=160)),
                ("budget", models.DecimalField(blank=True, decimal_places=2, help_text="Customer's target budget, not the factory's quote", max_digits=10, null=True)),
                ("status", models.CharField(choices=[("submitted", "Submitted — awaiting factory review"), ("reviewing", "Under factory review"), ("needs_info", "Factory needs more information"), ("quoted", "Price quote ready"), ("accepted", "Quote accepted by customer"), ("declined", "Quote declined by customer")], default="submitted", max_length=20)),
                ("quoted_price", models.DecimalField(blank=True, decimal_places=2, help_text="Final/custom quote supplied by the factory after review", max_digits=12, null=True)),
                ("factory_notes", models.TextField(blank=True, help_text="Customer-facing note or clarification shown with the quote")),
                ("internal_notes", models.TextField(blank=True, help_text="Private factory team notes; never shown to the customer")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="custom_design_orders", to=settings.AUTH_USER_MODEL)),
                ("design_request", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="factory_requests", to="store.designrequest")),
                ("selected_image", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="selected_for_requests", to="store.designconceptimage")),
            ],
            options={"ordering": ["-created_at"], "verbose_name": "Custom design quote request", "verbose_name_plural": "Custom design quote requests"},
        ),
    ]
