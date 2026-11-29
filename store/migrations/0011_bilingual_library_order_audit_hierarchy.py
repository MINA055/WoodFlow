import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def seed_bilingual_faqs(apps, schema_editor):
    FAQEntry = apps.get_model("store", "FAQEntry")
    db = schema_editor.connection.alias
    defaults = [
        {
            "question_en": "How do I place an order?",
            "question_ar": "إزاي أطلب منتج؟",
            "answer_en": "Choose an available product from the catalogue, select its available options, enter your delivery details, and submit the order. The factory confirms availability and final specifications before production.",
            "answer_ar": "اختار منتج متاح من الكتالوج، وحدد الاختيارات المتاحة، واكتب بيانات التوصيل، وبعدها ابعت الطلب. المصنع بيأكد التوافر والمواصفات النهائية قبل بدء التصنيع.",
            "keywords": "place an order, order product, buy, اطلب, اعمل اوردر, طلب منتج",
            "category": "orders", "priority": 100,
        },
        {
            "question_en": "How can I track my order?",
            "question_ar": "إزاي أتابع حالة الأوردر؟",
            "answer_en": "Sign in with the customer account that owns the order and open My Orders. You can also send your order code in the chatbot to see the latest status recorded by WoodFlow.",
            "answer_ar": "سجّل دخولك بحساب العميل المرتبط بالأوردر وافتح طلباتي. وتقدر تبعت كود الأوردر في الشات بوت علشان تعرف آخر حالة مسجلة في وود فلو.",
            "keywords": "track order, order status, tracking, تتبع, حالة الاوردر, كود الاوردر, وصل لفين",
            "category": "orders", "priority": 90,
        },
        {
            "question_en": "Can I edit my order after confirmation?",
            "question_ar": "هل أقدر أعدل الأوردر بعد تأكيده؟",
            "answer_en": "Customer edits are available only while the order is still eligible, unpaid, and before production or dispatch begins. If editing is closed, submit a support request and the factory will review whether a change is possible.",
            "answer_ar": "تعديل العميل متاح بس طول ما الأوردر لسه مسموح بتعديله، وغير مدفوع، وقبل بدء التصنيع أو تسليمه للنقل. لو التعديل اتقفل، ابعت طلب دعم والمصنع هيراجع إمكانية التغيير.",
            "keywords": "edit order, change order, modify, تعديل, اعدل الاوردر, اغير الطلب",
            "category": "orders", "priority": 80,
        },
        {
            "question_en": "What are the production stages?",
            "question_ar": "إيه مراحل تصنيع المنتج؟",
            "answer_en": "WoodFlow records the order stages: received, confirmed, in production, quality check, ready for delivery, out for delivery, delivered, or cancelled. The page shows the state saved by factory staff.",
            "answer_ar": "وود فلو بيسجل مراحل الطلب: تم الاستلام، مؤكد، قيد التصنيع، فحص الجودة، جاهز للتوصيل، خرج للتوصيل، تم التسليم، أو ملغي. الصفحة بتعرض الحالة اللي سجلها فريق المصنع.",
            "keywords": "production stages, manufacturing, order stage, مراحل التصنيع, مرحلة الاوردر, المصنع",
            "category": "production", "priority": 70,
        },
        {
            "question_en": "Which payment methods are available?",
            "question_ar": "إيه طرق الدفع المتاحة؟",
            "answer_en": "The current academic prototype supports cash and a simulated Visa flow. The demo Visa option is not a real bank transaction. Check the order page for the options available to your order.",
            "answer_ar": "النموذج الأكاديمي الحالي بيدعم الدفع النقدي وتجربة Visa تجريبية. اختيار Visa التجريبي مش معاملة بنكية حقيقية. راجع صفحة الأوردر لمعرفة الاختيارات المتاحة لطلبك.",
            "keywords": "payment method, pay, visa, cash, الدفع, طرق الدفع, فيزا, كاش",
            "category": "payment", "priority": 60,
        },
        {
            "question_en": "How is delivery cost confirmed?",
            "question_ar": "إزاي أعرف تكلفة التوصيل؟",
            "answer_en": "The factory confirms delivery charges using the delivery details and the current shipping record. If no confirmed amount is shown in your order, contact the factory before assuming a price.",
            "answer_ar": "المصنع بيأكد تكلفة التوصيل بناءً على بيانات العنوان وسجل الشحن الحالي. لو مفيش مبلغ مؤكد ظاهر في الأوردر، تواصل مع المصنع قبل ما تعتمد أي سعر.",
            "keywords": "delivery fee, shipping cost, cost delivery, تكلفة التوصيل, الشحن بكام, مصاريف التوصيل",
            "category": "delivery", "priority": 50,
        },
        {
            "question_en": "What should I do if there is a problem with my order?",
            "question_ar": "أعمل إيه لو عندي مشكلة في الأوردر؟",
            "answer_en": "Choose Contact the factory in the chatbot and submit your details. WoodFlow saves a support reference number so the team can review and follow up on the issue.",
            "answer_ar": "اختار التواصل مع المصنع من الشات بوت وابعت بياناتك. وود فلو بيحفظ رقم مرجعي لطلب الدعم علشان الفريق يراجع المشكلة ويتابعها.",
            "keywords": "problem order, complaint, issue, شكوى, مشكلة في الاوردر, مشكله الطلب",
            "category": "support", "priority": 40,
        },
        {
            "question_en": "How do I contact the factory?",
            "question_ar": "إزاي أتواصل مع المصنع؟",
            "answer_en": "Open the WoodFlow assistant and choose Contact the factory. Complete the form and keep the reference number shown after submission.",
            "answer_ar": "افتح مساعد وود فلو واختار التواصل مع المصنع. املى النموذج واحتفظ بالرقم المرجعي اللي هيظهر بعد الإرسال.",
            "keywords": "contact factory, talk to staff, support, اتواصل, اكلم المصنع, خدمة العملاء",
            "category": "support", "priority": 30,
        },
    ]
    # Preserve existing records and fill translation fields only where empty.
    for entry in FAQEntry.objects.using(db).all():
        updates = {}
        if not getattr(entry, "question_en", ""):
            updates["question_en"] = entry.question
        if not getattr(entry, "answer_en", ""):
            updates["answer_en"] = entry.answer
        if updates:
            FAQEntry.objects.using(db).filter(pk=entry.pk).update(**updates)
    for item in defaults:
        FAQEntry.objects.using(db).get_or_create(
            question=item["question_en"],
            defaults={**item, "question": item["question_en"], "answer": item["answer_en"], "is_active": True, "show_suggested": True},
        )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("store", "0010_operations_support_and_config")]

    operations = [
        migrations.CreateModel(
            name="OrderChangeLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("change_type", models.CharField(default="admin_edit", max_length=40)),
                ("reason", models.TextField(blank=True)),
                ("old_values", models.JSONField(blank=True, default=dict)),
                ("new_values", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="woodflow_order_change_logs", to=settings.AUTH_USER_MODEL)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="change_logs", to="store.order")),
            ],
            options={"ordering": ["-created_at"], "verbose_name": "Order change log", "verbose_name_plural": "Order change logs"},
        ),
        migrations.AddField("governorate", "source_code", models.CharField(blank=True, help_text="Source ID from the administrative-division dataset", max_length=30)),
        migrations.AddField("district", "parent", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="children", to="store.district")),
        migrations.AddField("district", "source_code", models.CharField(blank=True, help_text="Source ID for safe repeatable imports", max_length=30)),
        migrations.AddField("district", "admin_level", models.CharField(choices=[("district", "District / Markaz / City / حي أو مركز"), ("shiyakha", "Shiyakha / Subdistrict"), ("area", "Other area")], default="district", max_length=16)),
        migrations.RemoveConstraint("district", "unique_district_per_governorate"),
        migrations.AddConstraint("district", models.UniqueConstraint(fields=("governorate", "name_en", "admin_level"), name="unique_district_per_governorate_level")),
        migrations.AddField("designlibraryimage", "title_en", models.CharField(blank=True, max_length=160)),
        migrations.AddField("designlibraryimage", "title_ar", models.CharField(blank=True, max_length=160)),
        migrations.AddField("designlibraryimage", "product_type", models.CharField(blank=True, help_text="Furniture type if no category is linked", max_length=100)),
        migrations.AddField("designlibraryimage", "size_tags", models.CharField(blank=True, help_text="Comma-separated size/range tags", max_length=240)),
        migrations.AddField("designlibraryimage", "description_en", models.TextField(blank=True)),
        migrations.AddField("designlibraryimage", "description_ar", models.TextField(blank=True)),
        migrations.AddField("designquestion", "question_text_en", models.CharField(blank=True, max_length=240)),
        migrations.AddField("designquestion", "question_text_ar", models.CharField(blank=True, max_length=240)),
        migrations.AddField("designquestion", "help_text_en", models.CharField(blank=True, max_length=360)),
        migrations.AddField("designquestion", "help_text_ar", models.CharField(blank=True, max_length=360)),
        migrations.AddField("designoption", "label_en", models.CharField(blank=True, max_length=160)),
        migrations.AddField("designoption", "label_ar", models.CharField(blank=True, max_length=160)),
        migrations.AddField("faqentry", "question_en", models.CharField(blank=True, max_length=240)),
        migrations.AddField("faqentry", "question_ar", models.CharField(blank=True, max_length=240)),
        migrations.AddField("faqentry", "answer_en", models.TextField(blank=True)),
        migrations.AddField("faqentry", "answer_ar", models.TextField(blank=True)),
        migrations.AddField("faqentry", "show_suggested", models.BooleanField(default=True, help_text="Show as a suggested question in the customer chatbot")),
        migrations.AddField("customdesignorder", "selected_library_image", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="selected_for_custom_requests", to="store.designlibraryimage")),
        migrations.AlterField("designrequest", "status", models.CharField(choices=[("pending", "Pending"), ("generated", "Image generated"), ("unavailable", "Image generation not connected"), ("failed", "Legacy image generation failed"), ("library_matched", "Matched from local image library"), ("no_library_match", "No matching local design found")], default="pending", max_length=20)),
        migrations.RunPython(seed_bilingual_faqs, noop),
    ]
