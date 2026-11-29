"""Import Egypt's bilingual administrative divisions dataset (CC BY 4.0).

Dataset: https://github.com/open-admin-data/egypt-administrative-divisions
Coverage published by the source: 27 governorates, 365 districts, 5,716 shiyakhas.
The dataset represents these three hierarchy levels; it does not enumerate streets or every village/settlement.
"""
import json
import urllib.request
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from store.models import District, Governorate

BASE_URL = "https://raw.githubusercontent.com/open-admin-data/egypt-administrative-divisions/master/data/"
FILES = {
    "governorates": "all-governorate.json",
    "districts": "all-district.json",
    "shiyakhas": "all-shiyakha.json",
}


def _read_records(name, source_dir=None, download=False):
    filename = FILES[name]
    if source_dir:
        path = Path(source_dir) / filename
        if not path.exists():
            raise CommandError(f"Missing dataset file: {path}")
        raw = path.read_text(encoding="utf-8")
    elif download:
        request = urllib.request.Request(BASE_URL + filename, headers={"User-Agent": "WoodFlow-Education-Prototype/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                raw = response.read().decode("utf-8")
        except Exception as exc:
            raise CommandError(f"Could not download {filename}: {exc}. Download the three JSON files from the source and pass --source-dir.") from exc
    else:
        raise CommandError("Pass --download or --source-dir with governorate and district JSON files; use --include-shiyakhas only if the optional subdistrict layer is required.")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CommandError(f"Invalid JSON in {filename}: {exc}") from exc
    if not isinstance(data, list):
        raise CommandError(f"Expected a JSON array in {filename}")
    return data


def _local_name(record):
    name = record.get("name") or {}
    return (name.get("local") or name.get("ar") or "").strip()


def _english_name(record):
    name = record.get("name") or {}
    return (name.get("en") or name.get("local") or "").strip()


class Command(BaseCommand):
    help = "Import the bilingual 27-governorate / 365-district / 5,716-shiyakha dataset."

    def add_arguments(self, parser):
        parser.add_argument("--download", action="store_true", help="Download dataset files from the public CC BY 4.0 source")
        parser.add_argument("--source-dir", help="Directory containing all-governorate.json and all-district.json; shiyakha data is optional")
        parser.add_argument("--include-shiyakhas", action="store_true", help="Also import the larger optional shiyakha/subdistrict data file")
        parser.add_argument("--disable-missing", action="store_true", help="Mark imported records missing from this dataset inactive (preserves orders/references)")

    @transaction.atomic
    def handle(self, *args, **options):
        source_dir = options.get("source_dir")
        download = options.get("download")
        governorate_rows = _read_records("governorates", source_dir, download)
        district_rows = _read_records("districts", source_dir, download)
        shiyakha_rows = _read_records("shiyakhas", source_dir, download) if options.get("include_shiyakhas") else []
        if len(governorate_rows) != 27:
            raise CommandError(f"Expected 27 governorates in source; received {len(governorate_rows)}. No import was performed.")
        if len(district_rows) != 365 or (options.get("include_shiyakhas") and len(shiyakha_rows) != 5716):
            self.stdout.write(self.style.WARNING(
                f"Source coverage differs from the published counts: governorates={len(governorate_rows)}, districts={len(district_rows)}, shiyakhas={len(shiyakha_rows)}. Importing exactly what the selected files contain."
            ))

        governorate_by_source_id = {}
        seen_gov_ids = set()
        for record in governorate_rows:
            source_id = str(record.get("id") or "").strip()
            name_ar, name_en = _local_name(record), _english_name(record)
            if not source_id or not name_ar or not name_en:
                raise CommandError("A governorate row lacks an ID or bilingual name; no import was performed.")
            obj = Governorate.objects.filter(source_code=source_id).first()
            if obj is None:
                obj = Governorate.objects.filter(Q(name_ar=name_ar) | Q(name_en__iexact=name_en)).first()
            if obj is None:
                obj = Governorate(name_ar=name_ar, name_en=name_en)
            obj.source_code = source_id
            obj.name_ar = name_ar
            obj.name_en = name_en
            obj.is_active = True
            obj.sort_order = int(record.get("level_sort") or len(governorate_by_source_id) + 1)
            obj.save()
            governorate_by_source_id[source_id] = obj
            seen_gov_ids.add(obj.pk)

        district_by_source_id = {}
        division_records = [(r, "district") for r in district_rows] + [(r, "shiyakha") for r in shiyakha_rows]
        # Some distinct sections and markaz records share the same English name in the
        # source. Disambiguate only those labels so the database's uniqueness rule cannot
        # collapse two different Arabic administrative units into one record.
        duplicate_name_counts = Counter()
        for record, level in division_records:
            raw_parent = record.get("parent") or {}
            gov_source_id = str(raw_parent.get("id") or "").strip() if level == "district" else ""
            if level == "shiyakha":
                for ancestor in record.get("ancestors") or []:
                    if int(ancestor.get("level") or 0) == 1:
                        gov_source_id = str(ancestor.get("id") or "").strip()
                        break
            duplicate_key = (gov_source_id, level, _english_name(record).casefold())
            duplicate_name_counts[duplicate_key] += 1

        # Save the whole hierarchy first, then attach parents once all source IDs are known.
        pending_parent_ids = []
        seen_division_ids = set()
        for index, (record, level) in enumerate(division_records, start=1):
            source_id = str(record.get("id") or "").strip()
            parent_info = record.get("parent") or {}
            governorate_source_id = str(parent_info.get("id") or "").strip() if level == "district" else ""
            if level == "shiyakha":
                # The source's shiyakha parent is its district. Its full governorate is carried in ancestors[].
                ancestors = record.get("ancestors") or []
                gov_ancestor = next((a for a in ancestors if int(a.get("level") or 0) == 1), None)
                if gov_ancestor:
                    governorate_source_id = str(gov_ancestor.get("id") or "").strip()
                if not governorate_source_id:
                    parent = record.get("parent") or {}
                    parent_ancestors = parent.get("ancestors") or []
                    gov_ancestor = next((a for a in parent_ancestors if int(a.get("level") or 0) == 1), None)
                    if gov_ancestor:
                        governorate_source_id = str(gov_ancestor.get("id") or "").strip()
            governorate = governorate_by_source_id.get(governorate_source_id)
            if governorate is None:
                raise CommandError(f"Could not map {level} {source_id} to a governorate (parent ID {governorate_source_id}).")
            name_ar, source_name_en = _local_name(record), _english_name(record)
            if not source_id or not name_ar or not source_name_en:
                raise CommandError(f"A {level} row lacks an ID or bilingual name; no import was performed.")
            duplicate_key = (governorate_source_id, level, source_name_en.casefold())
            name_en = source_name_en
            if duplicate_name_counts[duplicate_key] > 1:
                if name_ar.startswith("قسم"):
                    name_en = f"{source_name_en} (Section)"
                elif name_ar.startswith("مركز"):
                    name_en = f"{source_name_en} (Markaz)"
                else:
                    name_en = f"{source_name_en} ({source_id})"
            obj = District.objects.filter(source_code=source_id).first()
            if obj is None:
                # Prefer the Arabic administrative name: distinct 'قسم' and 'مركز'
                # records can legitimately share one translated English city name.
                obj = District.objects.filter(governorate=governorate, name_ar__iexact=name_ar, admin_level=level).first()
            if obj is None and duplicate_name_counts[duplicate_key] == 1:
                obj = District.objects.filter(governorate=governorate, name_en__iexact=name_en, admin_level=level).first()
            if obj is None:
                obj = District(governorate=governorate, name_ar=name_ar, name_en=name_en, admin_level=level)
            obj.governorate = governorate
            obj.name_ar = name_ar
            obj.name_en = name_en
            obj.source_code = source_id
            obj.admin_level = level
            obj.is_active = True
            if obj._state.adding:
                obj.is_deliverable = level == "district"
                obj.delivery_fee = None
            obj.sort_order = index
            # Parent is attached in the second pass after every source code has been loaded.
            obj.parent = None
            obj.save()
            district_by_source_id[source_id] = obj
            seen_division_ids.add(obj.pk)
            pending_parent_ids.append((obj.pk, (record.get("parent") or {}).get("id"), level))

        for pk, parent_source_id, level in pending_parent_ids:
            if level != "shiyakha":
                continue
            parent_obj = district_by_source_id.get(str(parent_source_id or ""))
            if parent_obj is None:
                self.stdout.write(self.style.WARNING(f"Shiyakha #{pk} had an unmapped parent; imported without a parent link."))
                continue
            District.objects.filter(pk=pk).update(parent_id=parent_obj.pk)

        if options.get("disable_missing"):
            Governorate.objects.exclude(pk__in=seen_gov_ids).update(is_active=False)
            District.objects.exclude(pk__in=seen_division_ids).update(is_active=False)

        self.stdout.write(self.style.SUCCESS(
            f"Imported/upserted {len(governorate_by_source_id)} governorates, {len(district_rows)} districts and {len(shiyakha_rows)} shiyakhas. Existing delivery flags/fees were preserved; newly imported customer-facing districts are enabled for coverage by default; the owner can mark unsupported areas outside coverage."
        ))
        self.stdout.write("Source: https://github.com/open-admin-data/egypt-administrative-divisions (CC BY 4.0; attribution retained in EGYPT_ADMIN_DIVISIONS_SOURCE.md).")
