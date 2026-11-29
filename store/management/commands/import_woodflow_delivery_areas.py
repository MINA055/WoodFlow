import json
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from store.models import District, Governorate


def normalize_arabic(value):
    value = (value or "").strip()
    value = re.sub(r"^(مركز|قسم|مدينة|حي|شياخة)\s+", "", value)
    value = re.sub(r"[\u064B-\u065F\u0670]", "", value)
    value = value.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    value = re.sub(r"\s+", " ", value)
    return value.casefold()


class Command(BaseCommand):
    help = "Import WoodFlow's concise bilingual list of customer-friendly delivery areas (no قسم/مركز prefixes)."

    @transaction.atomic
    def handle(self, *args, **options):
        data_path = Path(__file__).resolve().parents[2] / "data" / "egypt_admin" / "woodflow_delivery_areas.json"
        if not data_path.exists():
            raise CommandError(f"Curated delivery-area data not found: {data_path}")
        data = json.loads(data_path.read_text(encoding="utf-8"))
        governorates = data.get("governorates", [])
        areas = data.get("areas", [])
        if len(governorates) != 27 or len(areas) != 230:
            raise CommandError(f"Unexpected curated data size: {len(governorates)} governorates / {len(areas)} areas.")

        gov_objects = {}
        for index, item in enumerate(governorates, start=1):
            gov = Governorate.objects.filter(source_code=item["code"]).first()
            if gov is None:
                gov = Governorate.objects.filter(name_ar=item["name_ar"]).first() or Governorate.objects.filter(name_en=item["name_en"]).first()
            if gov is None:
                gov = Governorate.objects.create(
                    name_ar=item["name_ar"], name_en=item["name_en"],
                    source_code=item["code"], is_active=True, sort_order=index,
                )
            changed = []
            if gov.source_code != item["code"]:
                gov.source_code = item["code"]; changed.append("source_code")
            if gov.name_ar != item["name_ar"]:
                gov.name_ar = item["name_ar"]; changed.append("name_ar")
            if gov.name_en != item["name_en"]:
                gov.name_en = item["name_en"]; changed.append("name_en")
            if gov.sort_order != index:
                gov.sort_order = index; changed.append("sort_order")
            if changed:
                gov.save(update_fields=changed)
            gov_objects[item["code"]] = gov

        created_count = updated_count = retained_inactive = 0
        active_source_codes = []
        for item in areas:
            gov = gov_objects[item["governorate_code"]]
            source_code = f"WF-CURATED-{item['governorate_code']}-{item['sort_order']:03d}"
            active_source_codes.append(source_code)
            area = District.objects.filter(source_code=source_code).first()
            if area is None:
                # Upgrade matching legacy imported areas in place, preserving the factory's coverage/fee.
                matches = District.objects.filter(
                    governorate=gov, admin_level=District.AdminLevel.DISTRICT,
                ).order_by("-is_active", "pk")
                target = normalize_arabic(item["name_ar"])
                area = next((candidate for candidate in matches if normalize_arabic(candidate.name_ar) == target), None)
            if area is None:
                District.objects.create(
                    governorate=gov, name_ar=item["name_ar"], name_en=item["name_en"],
                    source_code=source_code, admin_level=District.AdminLevel.DISTRICT,
                    is_active=True, is_deliverable=True, delivery_fee=None,
                    sort_order=item["sort_order"], parent=None,
                )
                created_count += 1
                continue

            # Keep an owner-deleted row inactive. Imports and startup must never undo a deliberate removal.
            if not area.is_active:
                retained_inactive += 1
            # Older datasets sometimes used the same English label for both a city section
            # and its rural centre. Keep the customer-facing canonical label unique.
            english_collision = District.objects.filter(
                governorate=gov, admin_level=District.AdminLevel.DISTRICT,
                name_en=item["name_en"],
            ).exclude(pk=area.pk).first()
            if english_collision:
                english_collision.name_en = f"{english_collision.name_en[:95]} · legacy {english_collision.pk}"
                english_collision.save(update_fields=["name_en"])

            changed = []
            for field, value in (
                ("governorate", gov), ("name_ar", item["name_ar"]),
                ("name_en", item["name_en"]), ("source_code", source_code),
                ("admin_level", District.AdminLevel.DISTRICT),
                ("sort_order", item["sort_order"]), ("parent", None),
            ):
                current = getattr(area, f"{field}_id") if field in {"governorate", "parent"} else getattr(area, field)
                expected = value.pk if field in {"governorate", "parent"} and value else (None if field == "parent" else value)
                if current != expected:
                    setattr(area, field, value); changed.append(field)
            if changed:
                area.save(update_fields=changed)
                updated_count += 1

        # Hide obsolete imported administrative records from new checkout selections while
        # preserving them for historical addresses/orders. User-created rows are untouched.
        obsolete = District.objects.filter(
            source_code__startswith="EG", admin_level=District.AdminLevel.DISTRICT,
            is_active=True,
        ).exclude(source_code__in=active_source_codes)
        obsolete_count = obsolete.update(is_active=False)

        self.stdout.write(self.style.SUCCESS(
            f"Curated delivery areas ready: {len(governorates)} governorates, {len(areas)} clean area names; "
            f"created {created_count}, updated {updated_count}, kept {retained_inactive} previously removed, "
            f"hid {obsolete_count} obsolete imported rows."
        ))
        self.stdout.write("All new areas start enabled for delivery with an empty fee. Mark unsupported areas manually and enter fees in Website Administration.")
