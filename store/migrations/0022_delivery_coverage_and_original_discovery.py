from django.db import migrations, models
from django.db.models import Q
import django.db.models.deletion


def remove_added_discovery_questions(apps, schema_editor):
    DesignQuestion = apps.get_model("store", "DesignQuestion")
    # Remove only the four supplementary prompts added in revision 0018.
    # The original seven questions and any owner edits remain untouched.
    DesignQuestion.objects.using(schema_editor.connection.alias).filter(field_key__in=[
        "room_size_feel", "main_priority", "home_mood", "usage_context",
    ]).delete()


class Migration(migrations.Migration):
    dependencies = [("store", "0021_polished_site_copy")]

    operations = [
        migrations.AddField(
            model_name="district", name="is_deliverable",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="district", name="delivery_fee",
            field=models.DecimalField(blank=True, decimal_places=2, default=None, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name="order", name="shipping_fee",
            field=models.DecimalField(blank=True, decimal_places=2, default=None, max_digits=10, null=True),
        ),
        migrations.AlterField(
            model_name="shipment", name="shipping_fee",
            field=models.DecimalField(blank=True, decimal_places=2, default=None, max_digits=10, null=True),
        ),
        migrations.RunPython(remove_added_discovery_questions, migrations.RunPython.noop),
    ]
