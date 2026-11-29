"""Export WoodFlow's current governorate/district/shiyakha table as UTF-8 CSV."""
import csv
import sys
from django.core.management.base import BaseCommand
from store.models import District, Governorate


class Command(BaseCommand):
    help = "Export current address hierarchy to CSV (no customer/address data included)."

    def add_arguments(self, parser):
        parser.add_argument("--output", default="woodflow_egypt_admin_divisions.csv", help="Output CSV filename; use - for stdout")

    def handle(self, *args, **options):
        target = options["output"]
        stream = sys.stdout if target == "-" else open(target, "w", encoding="utf-8-sig", newline="")
        try:
            writer = csv.writer(stream)
            writer.writerow(["governorate_source_code", "governorate_name_ar", "governorate_name_en", "area_source_code", "area_name_ar", "area_name_en", "admin_level", "parent_source_code", "is_active"])
            for area in District.objects.select_related("governorate", "parent").order_by("governorate__name_en", "admin_level", "name_en"):
                writer.writerow([area.governorate.source_code, area.governorate.name_ar, area.governorate.name_en, area.source_code, area.name_ar, area.name_en, area.admin_level, area.parent.source_code if area.parent_id else "", area.is_active])
        finally:
            if stream is not sys.stdout:
                stream.close()
        if target != "-":
            self.stdout.write(self.style.SUCCESS(f"Exported address hierarchy to {target}"))
