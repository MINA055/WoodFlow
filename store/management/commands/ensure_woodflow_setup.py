from django.core.management import call_command
from django.core.management.base import BaseCommand

from store.models import District, Governorate


class Command(BaseCommand):
    help = "Ensure the WoodFlow owner account and curated, customer-friendly Egyptian delivery areas are present."

    def handle(self, *args, **options):
        call_command("bootstrap_woodflow_admin")
        governorates = Governorate.objects.filter(is_active=True, source_code__startswith="EG").count()
        curated_areas = District.objects.filter(
            source_code__startswith="WF-CURATED-",
            admin_level=District.AdminLevel.DISTRICT,
        ).count()
        if governorates >= 27 and curated_areas >= 230:
            self.stdout.write(self.style.SUCCESS(
                f"WoodFlow setup is ready ({governorates} governorates, {curated_areas} curated areas, including any areas intentionally hidden by the owner)."
            ))
            return
        call_command("import_woodflow_delivery_areas")
