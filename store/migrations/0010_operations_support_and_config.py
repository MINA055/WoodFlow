import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


def seed_initial_data(apps, schema_editor):
    Governorate = apps.get_model("store", "Governorate")
    District = apps.get_model("store", "District")
    DesignQuestion = apps.get_model("store", "DesignQuestion")
    DesignOption = apps.get_model("store", "DesignOption")
    FAQEntry = apps.get_model("store", "FAQEntry")
    db = schema_editor.connection.alias

    locations = {
        ("القاهرة", "Cairo"): [("مدينة نصر", "Nasr City"), ("مصر الجديدة", "Heliopolis"), ("المعادي", "Maadi"), ("القاهرة الجديدة", "New Cairo"), ("المقطم", "Mokattam"), ("شبرا", "Shubra"), ("وسط البلد", "Downtown"), ("عين شمس", "Ain Shams")],
        ("الجيزة", "Giza"): [("الدقي", "Dokki"), ("المهندسين", "Mohandessin"), ("الهرم", "Haram"), ("فيصل", "Faisal"), ("مدينة 6 أكتوبر", "6th of October City"), ("الشيخ زايد", "Sheikh Zayed"), ("إمبابة", "Imbaba"), ("العجوزة", "Agouza")],
        ("الإسكندرية", "Alexandria"): [("سموحة", "Smouha"), ("سيدي جابر", "Sidi Gaber"), ("ميامي", "Miami"), ("المنتزه", "Montaza"), ("العجمي", "Agami"), ("برج العرب", "Borg El Arab"), ("جليم", "Gleem")],
        ("القليوبية", "Qalyubia"): [("بنها", "Banha"), ("شبرا الخيمة", "Shubra El Kheima"), ("قليوب", "Qalyub"), ("العبور", "Obour"), ("الخانكة", "Khanka")],
        ("المنوفية", "Monufia"): [("شبين الكوم", "Shebin El Kom"), ("منوف", "Menouf"), ("أشمون", "Ashmoun"), ("تلا", "Tala"), ("مدينة السادات", "Sadat City")],
        ("الغربية", "Gharbia"): [("طنطا", "Tanta"), ("المحلة الكبرى", "El Mahalla El Kubra"), ("زفتى", "Zefta"), ("كفر الزيات", "Kafr El Zayat")],
        ("كفر الشيخ", "Kafr El Sheikh"): [("كفر الشيخ", "Kafr El Sheikh"), ("دسوق", "Desouk"), ("بلطيم", "Baltim"), ("فوه", "Fouh")],
        ("الدقهلية", "Dakahlia"): [("المنصورة", "Mansoura"), ("ميت غمر", "Mit Ghamr"), ("طلخا", "Talkha"), ("أجا", "Aga")],
        ("دمياط", "Damietta"): [("دمياط", "Damietta"), ("دمياط الجديدة", "New Damietta"), ("فارسكور", "Faraskour"), ("كفر سعد", "Kafr Saad")],
        ("بورسعيد", "Port Said"): [("بورفؤاد", "Port Fouad"), ("العرب", "El Arab"), ("المناخ", "El Manakh"), ("الزهور", "El Zohour")],
        ("الإسماعيلية", "Ismailia"): [("الإسماعيلية", "Ismailia"), ("فايد", "Fayed"), ("التل الكبير", "Tell El Kebir"), ("القنطرة", "Qantara")],
        ("السويس", "Suez"): [("السويس", "Suez"), ("عتاقة", "Ataqa"), ("الجناين", "Ganayen"), ("فيصل", "Faisal")],
        ("شمال سيناء", "North Sinai"): [("العريش", "Arish"), ("بئر العبد", "Bir al-Abed"), ("الشيخ زويد", "Sheikh Zuweid"), ("رفح", "Rafah")],
        ("جنوب سيناء", "South Sinai"): [("شرم الشيخ", "Sharm El Sheikh"), ("دهب", "Dahab"), ("نويبع", "Nuweiba"), ("طور سيناء", "Tor Sinai"), ("طابا", "Taba")],
        ("الشرقية", "Sharqia"): [("الزقازيق", "Zagazig"), ("العاشر من رمضان", "10th of Ramadan"), ("بلبيس", "Belbeis"), ("منيا القمح", "Minya El Qamh")],
        ("البحيرة", "Beheira"): [("دمنهور", "Damanhour"), ("كفر الدوار", "Kafr El Dawwar"), ("رشيد", "Rashid"), ("إدكو", "Edko")],
        ("مطروح", "Matrouh"): [("مرسى مطروح", "Marsa Matrouh"), ("سيوة", "Siwa"), ("العلمين", "El Alamein"), ("السلوم", "Sallum")],
        ("الفيوم", "Faiyum"): [("الفيوم", "Faiyum"), ("إبشواي", "Ibshaway"), ("سنورس", "Senoures"), ("طامية", "Tamiya")],
        ("بني سويف", "Beni Suef"): [("بني سويف", "Beni Suef"), ("ناصر", "Nasser"), ("إهناسيا", "Ehnasia"), ("ببا", "Biba")],
        ("المنيا", "Minya"): [("المنيا", "Minya"), ("مغاغة", "Maghagha"), ("ملوي", "Mallawi"), ("سمالوط", "Samalut")],
        ("أسيوط", "Assiut"): [("أسيوط", "Assiut"), ("ديروط", "Dairut"), ("منفلوط", "Manfalut"), ("أبو تيج", "Abu Tig")],
        ("سوهاج", "Sohag"): [("سوهاج", "Sohag"), ("أخميم", "Akhmim"), ("جرجا", "Girga"), ("طهطا", "Tahta")],
        ("قنا", "Qena"): [("قنا", "Qena"), ("نجع حمادي", "Nag Hammadi"), ("قوص", "Qus"), ("دشنا", "Dishna")],
        ("الأقصر", "Luxor"): [("الأقصر", "Luxor"), ("إسنا", "Esna"), ("أرمنت", "Armant"), ("الطود", "Tod")],
        ("أسوان", "Aswan"): [("أسوان", "Aswan"), ("إدفو", "Edfu"), ("كوم أمبو", "Kom Ombo"), ("دراو", "Daraw")],
        ("البحر الأحمر", "Red Sea"): [("الغردقة", "Hurghada"), ("سفاجا", "Safaga"), ("القصير", "Quseir"), ("مرسى علم", "Marsa Alam"), ("رأس غارب", "Ras Gharib")],
        ("الوادي الجديد", "New Valley"): [("الخارجة", "Kharga"), ("الداخلة", "Dakhla"), ("الفرافرة", "Farafra"), ("باريس", "Paris")],
    }
    for idx, ((name_ar, name_en), districts) in enumerate(locations.items(), start=1):
        gov, _ = Governorate.objects.using(db).get_or_create(name_en=name_en, defaults={"name_ar": name_ar, "sort_order": idx})
        for d_idx, (district_ar, district_en) in enumerate(districts, start=1):
            District.objects.using(db).get_or_create(governorate=gov, name_en=district_en, defaults={"name_ar": district_ar, "sort_order": d_idx})

    questions = [
        ("furniture_type", "What furniture are you looking for?", "Choose a furniture type to load standard sizes.", "single", "furniture_type", 10),
        ("style", "Preferred style", "Choose a style or leave it open for suggestions.", "single", "style", 20),
        ("color", "Preferred color", "Choose a color or leave it open for suggestions.", "single", "color", 30),
        ("wood_type", "Wood / material preference", "The factory confirms the material available for the selected product.", "single", "wood_type", 40),
        ("budget_range", "Budget (optional)", "Select a maximum budget or enter a custom amount.", "single", "budget_range", 50),
        ("dimension_mode", "Choose your dimensions", "Choose standard or custom dimensions.", "single", "dimension_mode", 60),
        ("description", "Describe what you have in mind (optional)", "Write naturally in Arabic or English.", "text", "description", 70),
    ]
    choice_map = {
        "style": [("modern", "Modern"), ("classic", "Classic"), ("minimal", "Minimal"), ("rustic", "Rustic / Natural")],
        "color": [("beige", "Beige / Cream"), ("white", "White / Off-white"), ("brown", "Brown / Walnut"), ("oak", "Natural Oak"), ("grey", "Grey"), ("black", "Black"), ("green", "Soft Green / Sage")],
        "wood_type": [("natural_wood", "Natural wood"), ("mdf", "MDF / engineered board"), ("plywood", "Plywood"), ("mixed", "Mixed materials")],
        "budget_range": [("5000", "Up to EGP 5,000"), ("10000", "Up to EGP 10,000"), ("20000", "Up to EGP 20,000"), ("50000", "Up to EGP 50,000"), ("custom", "Enter another maximum budget")],
        "dimension_mode": [("standard", "Standard size"), ("custom", "Custom dimensions")],
    }
    for key, text, help_text, question_type, mapping, order in questions:
        q, _ = DesignQuestion.objects.using(db).get_or_create(
            field_key=key,
            defaults={"question_text": text, "help_text": help_text, "question_type": question_type, "mapping": mapping, "sort_order": order},
        )
        for value, label in choice_map.get(key, []):
            DesignOption.objects.using(db).get_or_create(question=q, value=value, defaults={"label": label})

    faqs = [
        ("How do I place an order?", "Browse the furniture catalogue, open the product you like, choose the available options, and submit the order. You can follow the order from your account.", "order,place order,طلب,اطلب,ازاي اطلب,أعمل أوردر", "Orders", 20),
        ("Can I request custom dimensions?", "Yes. Submit a custom-size or design request. The factory will review whether it can be made and confirm the final price before production.", "custom,size,dimensions,مقاس,مقاسات,تفصيل,تصميم خاص", "Design", 18),
        ("How can I track an order?", "Sign in to your WoodFlow account and use the order tracking code shown after confirmation. You can also ask me to check an order while signed in.", "track,tracking,status,where is my order,متابعة,وصل لفين,حالة الأوردر,رقم الأوردر", "Orders", 19),
        ("Are catalogue prices final?", "Catalogue prices are indicative for this prototype. The factory confirms availability, specifications and final price before production, especially for custom work.", "price,prices,cost,سعر,الأسعار,تكلفة", "Prices", 15),
        ("Can I speak to a person?", "Of course. Choose Contact the factory in this chat to submit a support request. The support team will review it and escalate it to a manager if necessary.", "person,staff,contact,complaint,help,موظف,الاستاف,المدير,شكوى,مساعدة", "Support", 20),
    ]
    for question, answer, keywords, category, priority in faqs:
        FAQEntry.objects.using(db).get_or_create(question=question, defaults={"answer": answer, "keywords": keywords, "category": category, "priority": priority, "is_active": True})


def noop_reverse(apps, schema_editor):
    # Keep seeded rows on reverse so customisations and existing references are not unexpectedly lost.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("store", "0009_gemini_image_generation_labels"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Governorate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name_ar", models.CharField(max_length=100, unique=True)),
                ("name_en", models.CharField(max_length=100, unique=True)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
            ],
            options={"ordering": ["sort_order", "name_en"], "verbose_name": "Governorate", "verbose_name_plural": "Governorates"},
        ),
        migrations.CreateModel(
            name="District",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name_ar", models.CharField(max_length=120)),
                ("name_en", models.CharField(max_length=120)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                ("governorate", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="districts", to="store.governorate")),
            ],
            options={"ordering": ["governorate__sort_order", "sort_order", "name_en"]},
        ),
        migrations.CreateModel(
            name="EmployeeProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("employee_code", models.CharField(blank=True, max_length=30, unique=True)),
                ("full_name", models.CharField(max_length=140)),
                ("job_title", models.CharField(max_length=100)),
                ("department", models.CharField(blank=True, max_length=100)),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("address", models.TextField(blank=True)),
                ("hire_date", models.DateField(blank=True, null=True)),
                ("status", models.CharField(choices=[("active", "Active"), ("on_leave", "On leave"), ("inactive", "Inactive")], default="active", max_length=16)),
                ("administrative_notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="employee_profile", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["full_name"]},
        ),
        migrations.CreateModel(
            name="TransportCompany",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=160, unique=True)),
                ("contact_person", models.CharField(blank=True, max_length=140)),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("alternative_phone", models.CharField(blank=True, max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("address", models.TextField(blank=True)),
                ("notes", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Driver",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("full_name", models.CharField(max_length=140)),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("alternative_phone", models.CharField(blank=True, max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("license_number", models.CharField(blank=True, max_length=80)),
                ("allow_customer_contact", models.BooleanField(default=False, help_text="Allow customers to see this driver's contact details when a shipment is out for delivery")),
                ("is_active", models.BooleanField(default=True)),
                ("notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("company", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="drivers", to="store.transportcompany")),
            ],
            options={"ordering": ["full_name"]},
        ),
        migrations.CreateModel(
            name="Vehicle",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=40, unique=True)),
                ("plate_number", models.CharField(max_length=40, unique=True)),
                ("vehicle_type", models.CharField(choices=[("van", "Van"), ("pickup", "Pickup"), ("truck", "Truck"), ("other", "Other")], default="van", max_length=16)),
                ("capacity_notes", models.CharField(blank=True, max_length=160)),
                ("is_active", models.BooleanField(default=True)),
                ("notes", models.TextField(blank=True)),
                ("company", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="vehicles", to="store.transportcompany")),
            ],
            options={"ordering": ["code"]},
        ),
        migrations.CreateModel(
            name="Shipment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tracking_number", models.CharField(blank=True, max_length=40, unique=True)),
                ("status", models.CharField(choices=[("pending", "Pending dispatch"), ("assigned", "Assigned"), ("picked_up", "Picked up"), ("in_transit", "In transit"), ("out_for_delivery", "Out for delivery"), ("delivered", "Delivered"), ("failed", "Delivery attempt failed"), ("returned", "Returned"), ("cancelled", "Cancelled")], default="pending", max_length=24)),
                ("shipping_fee", models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ("expected_delivery", models.DateField(blank=True, null=True)),
                ("dispatched_at", models.DateTimeField(blank=True, null=True)),
                ("delivered_at", models.DateTimeField(blank=True, null=True)),
                ("show_driver_contact", models.BooleanField(default=False)),
                ("internal_notes", models.TextField(blank=True)),
                ("customer_notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("company", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="shipments", to="store.transportcompany")),
                ("driver", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="shipments", to="store.driver")),
                ("order", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="shipment", to="store.order")),
                ("vehicle", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="shipments", to="store.vehicle")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="DesignLibraryImage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=160)),
                ("image", models.ImageField(blank=True, upload_to="design_library/%Y/%m/")),
                ("image_url", models.URLField(blank=True, help_text="Optional remote URL; prefer uploading a licensed local image")),
                ("style", models.CharField(blank=True, max_length=80)),
                ("color_tags", models.CharField(blank=True, max_length=240, help_text="Comma-separated colour tags")),
                ("material_tags", models.CharField(blank=True, max_length=240, help_text="Comma-separated material tags")),
                ("tags", models.CharField(blank=True, max_length=500, help_text="Search keywords separated by commas")),
                ("description", models.TextField(blank=True)),
                ("source_name", models.CharField(blank=True, help_text="Source/photographer or supplier for attribution", max_length=160)),
                ("source_url", models.URLField(blank=True)),
                ("usage_notes", models.CharField(blank=True, help_text="License or permission notes", max_length=240)),
                ("is_featured", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("category", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="design_library_images", to="store.category")),
            ],
            options={"ordering": ["sort_order", "title"]},
        ),
        migrations.CreateModel(
            name="DesignQuestion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("field_key", models.SlugField(help_text="Stable key for saving customer answers", max_length=80, unique=True)),
                ("question_text", models.CharField(max_length=240)),
                ("help_text", models.CharField(blank=True, max_length=360)),
                ("question_type", models.CharField(choices=[("single", "Single choice"), ("multiple", "Multiple choice"), ("text", "Short text"), ("number", "Number")], default="single", max_length=16)),
                ("mapping", models.CharField(choices=[("custom", "Additional answer"), ("furniture_type", "Furniture type"), ("style", "Style"), ("color", "Color"), ("wood_type", "Material"), ("budget_range", "Budget"), ("description", "Description"), ("dimension_mode", "Dimension preference")], default="custom", max_length=24)),
                ("is_required", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["sort_order", "id"]},
        ),
        migrations.CreateModel(
            name="DesignOption",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("value", models.CharField(max_length=120)),
                ("label", models.CharField(max_length=160)),
                ("image", models.ImageField(blank=True, upload_to="design_options/%Y/%m/")),
                ("image_url", models.URLField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                ("question", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="options", to="store.designquestion")),
            ],
            options={"ordering": ["sort_order", "label"]},
        ),
        migrations.CreateModel(
            name="FAQEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("question", models.CharField(max_length=240)),
                ("answer", models.TextField()),
                ("keywords", models.CharField(blank=True, help_text="Keywords/phrases separated by commas", max_length=360)),
                ("category", models.CharField(blank=True, max_length=80)),
                ("is_active", models.BooleanField(default=True)),
                ("priority", models.PositiveSmallIntegerField(default=10)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-priority", "question"]},
        ),
        migrations.CreateModel(
            name="SupportTicket",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ticket_number", models.CharField(blank=True, editable=False, max_length=40, unique=True)),
                ("customer_name", models.CharField(max_length=140)),
                ("phone", models.CharField(max_length=30)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("order_reference", models.CharField(blank=True, max_length=40)),
                ("ticket_type", models.CharField(choices=[("general", "General enquiry"), ("order", "Order issue"), ("product", "Product/design question"), ("delivery", "Delivery issue"), ("payment", "Payment issue"), ("complaint", "Complaint"), ("other", "Other")], default="general", max_length=16)),
                ("subject", models.CharField(max_length=200)),
                ("description", models.TextField()),
                ("status", models.CharField(choices=[("new", "New"), ("assigned", "Received by staff"), ("in_progress", "In progress"), ("waiting_customer", "Waiting for customer"), ("escalated", "Escalated to manager"), ("manager_review", "Manager review"), ("resolved", "Resolved"), ("closed", "Closed")], default="new", max_length=20)),
                ("escalation_reason", models.TextField(blank=True)),
                ("escalated_at", models.DateTimeField(blank=True, null=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_support_tickets", to=settings.AUTH_USER_MODEL)),
                ("customer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="support_tickets", to=settings.AUTH_USER_MODEL)),
                ("escalated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="escalated_support_tickets", to=settings.AUTH_USER_MODEL)),
                ("order", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="support_tickets", to="store.order")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="SupportNote",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("body", models.TextField()),
                ("is_internal", models.BooleanField(default=True, help_text="Internal notes are never shown to the customer")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("author", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="support_notes", to=settings.AUTH_USER_MODEL)),
                ("ticket", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notes", to="store.supportticket")),
            ],
            options={"ordering": ["created_at"]},
        ),
        migrations.CreateModel(
            name="SupportEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(max_length=40)),
                ("description", models.TextField(blank=True)),
                ("old_status", models.CharField(blank=True, max_length=20)),
                ("new_status", models.CharField(blank=True, max_length=20)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="support_events", to=settings.AUTH_USER_MODEL)),
                ("ticket", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="events", to="store.supportticket")),
            ],
            options={"ordering": ["created_at"]},
        ),
        migrations.CreateModel(
            name="SiteNotification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=160)),
                ("message", models.CharField(max_length=360)),
                ("url", models.CharField(blank=True, max_length=300)),
                ("kind", models.CharField(default="info", max_length=40)),
                ("is_read", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="woodflow_notifications", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddField(model_name="order", name="governorate", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="orders", to="store.governorate")),
        migrations.AddField(model_name="order", name="district", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="orders", to="store.district")),
        migrations.AddField(model_name="customeraddress", name="governorate", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="saved_addresses", to="store.governorate")),
        migrations.AddField(model_name="customeraddress", name="district", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="saved_addresses", to="store.district")),
        migrations.AddField(model_name="designrequest", name="answers", field=models.JSONField(blank=True, default=dict, help_text="Answers to admin-configured design questions")),
        migrations.AddConstraint(model_name="district", constraint=models.UniqueConstraint(fields=("governorate", "name_en"), name="unique_district_per_governorate")),
        migrations.AddConstraint(model_name="designoption", constraint=models.UniqueConstraint(fields=("question", "value"), name="unique_design_option_value")),
        migrations.RunPython(seed_initial_data, noop_reverse),
    ]
