from django.db import migrations


def upgrade_questions(apps, schema_editor):
    DesignQuestion = apps.get_model("store", "DesignQuestion")
    DesignOption = apps.get_model("store", "DesignOption")
    db = schema_editor.connection.alias

    updated_defaults = {
        "furniture_type": ("Which furniture piece are you planning for?", "بتدور على قطعة أثاث إيه؟", "Choose the product type you want us to match.", "اختار نوع القطعة اللي عايز نرشحلك منتجات مناسبة ليها."),
        "style": ("Which interior style feels right for your space?", "أنهي ستايل أقرب لذوقك؟", "Only styles currently used by the factory catalogue are shown.", "هنعرض الأنماط المتاحة فعلًا في منتجات المصنع."),
        "color": ("Which colours would you like to see?", "تحب تشوف ألوان إيه؟", "Choose from colours currently available for factory products.", "اختار من الألوان المتاحة حاليًا في منتجات المصنع."),
        "wood_type": ("Which material would you prefer?", "تفضل خامة إيه؟", "Options come from the materials recorded for available products.", "الاختيارات من الخامات المسجلة للمنتجات المتاحة."),
        "budget_range": ("What budget would you like to stay within?", "حابب تكون في حدود ميزانية كام؟", "Choose a range or enter your own maximum amount.", "اختار نطاق مناسب أو اكتب الحد الأقصى بنفسك."),
        "dimension_mode": ("What size would work for your space?", "أنهي مقاس يناسب المساحة عندك؟", "Choose a factory-listed size or enter the length and width you need.", "اختار مقاس مسجل من المصنع أو اكتب الطول والعرض المطلوبين."),
        "description": ("Is there anything else we should consider?", "فيه تفاصيل تانية تحب نراعيها؟", "Mention room constraints, storage needs, preferred details or anything important.", "اكتب أي تفاصيل عن مساحة المكان أو التخزين أو الاستخدام أو أي حاجة مهمة."),
    }
    for key, values in updated_defaults.items():
        question = DesignQuestion.objects.using(db).filter(field_key=key).first()
        if question:
            question.question_text_en, question.question_text_ar, question.help_text_en, question.help_text_ar = values
            question.question_text = values[0]
            question.help_text = values[2]
            question.save(update_fields=["question_text", "question_text_en", "question_text_ar", "help_text", "help_text_en", "help_text_ar"])

    additional_questions = [
        {
            "field_key": "room_size_feel", "question_text_en": "How much space do you have?", "question_text_ar": "المساحة المتاحة عندك قد إيه؟",
            "help_text_en": "A rough estimate is enough. We will not assume exact room measurements.", "help_text_ar": "تقدير تقريبي كفاية، مش هنفترض أبعاد دقيقة للغرفة.",
            "question_type": "single", "sort_order": 80,
            "options": [("compact", "Compact room", "مساحة صغيرة"), ("medium", "Medium-sized room", "مساحة متوسطة"), ("open", "Large / open space", "مساحة كبيرة أو مفتوحة"), ("unsure", "I am not sure", "مش متأكد")],
        },
        {
            "field_key": "main_priority", "question_text_en": "What matters most in this piece?", "question_text_ar": "إيه أهم حاجة بالنسبة لك في القطعة دي؟",
            "help_text_en": "Choose the priorities that matter most to your everyday use.", "help_text_ar": "اختار أهم أولوياتك في الاستخدام اليومي.",
            "question_type": "multiple", "sort_order": 90,
            "options": [("storage", "Extra storage", "مساحة تخزين إضافية"), ("space_saving", "Space-saving design", "تصميم موفر للمساحة"), ("durability", "Durability for everyday use", "متانة للاستخدام اليومي"), ("easy_care", "Easy to clean and maintain", "سهل التنظيف والصيانة"), ("comfort", "Comfort", "الراحة"), ("appearance", "A distinctive look", "شكل مميز")],
        },
        {
            "field_key": "home_mood", "question_text_en": "Which mood feels most like your home?", "question_text_ar": "أنهي إحساس تحب يكون موجود في بيتك؟",
            "help_text_en": "Pick the atmosphere you want the furniture to create.", "help_text_ar": "اختار الجو العام اللي تحب الأثاث يضيفه للمكان.",
            "question_type": "single", "sort_order": 100,
            "options": [("warm_natural", "Warm and natural", "دافئ وطبيعي"), ("calm_minimal", "Calm and minimal", "هادي وبسيط"), ("classic_elegant", "Classic and elegant", "كلاسيكي وأنيق"), ("modern_bold", "Modern and bold", "مودرن وجريء"), ("not_sure", "I would like suggestions", "عايز اقتراحات")],
        },
        {
            "field_key": "usage_context", "question_text_en": "How will you use this furniture most often?", "question_text_ar": "هتستخدم قطعة الأثاث دي غالبًا إزاي؟",
            "help_text_en": "This helps us prioritise suitable products and practical features.", "help_text_ar": "إجابتك هتساعدنا نرشح منتجات مناسبة وطبيعة استخدامك.",
            "question_type": "single", "sort_order": 110,
            "options": [("daily_family", "Daily family use", "استخدام يومي للأسرة"), ("hosting", "Hosting guests", "استقبال الضيوف"), ("occasional", "Occasional use", "استخدام من وقت للتاني"), ("work_study", "Work or study", "شغل أو مذاكرة"), ("display", "Mostly decorative", "للشكل والديكور بشكل أساسي")],
        },
    ]
    for data in additional_questions:
        options = data.pop("options")
        question, created = DesignQuestion.objects.using(db).get_or_create(
            field_key=data["field_key"],
            defaults={**data, "question_text": data["question_text_en"], "mapping": "custom", "is_active": True, "is_required": False},
        )
        if created:
            for index, (value, label_en, label_ar) in enumerate(options, start=1):
                DesignOption.objects.using(db).create(
                    question=question, value=value, label=label_en, label_en=label_en,
                    label_ar=label_ar, sort_order=index, is_active=True,
                )

    FAQEntry = apps.get_model("store", "FAQEntry")
    for faq in FAQEntry.objects.using(db).all():
        question_text = " ".join([faq.question or "", faq.question_en or "", faq.question_ar or ""]).lower()
        keyword_text = (faq.keywords or "").lower()
        if any(term in question_text + " " + keyword_text for term in ("payment", "visa", "دفع", "فيزا")):
            faq.answer_ar = "اختار كاش أو فيزا / بطاقة بنكية عند إتمام الطلب. اختيار البطاقة لا يعني تنفيذ عملية دفع؛ الدفع الإلكتروني لن يكتمل إلا بعد ربط بوابة دفع آمنة بالموقع."
            if "visa" in question_text or "card" in question_text or "payment" in question_text or any(term in keyword_text for term in ("visa", "card", "payment")):
                faq.answer_en = "Choose Cash or Visa / bank card at checkout. Selecting a card is not a completed payment; online transactions will only be processed after a secure payment provider is connected."
            faq.save(update_fields=["answer_en", "answer_ar"])


class Migration(migrations.Migration):
    dependencies = [("store", "0017_simplify_order_workflow_and_catalog")]
    operations = [migrations.RunPython(upgrade_questions, migrations.RunPython.noop)]
