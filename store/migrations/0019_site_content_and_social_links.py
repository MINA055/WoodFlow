from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("store", "0018_upgrade_design_discovery_questions")]

    operations = [
        migrations.CreateModel(
            name="SiteContent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("about_title_en", models.CharField(default="About WoodFlow", max_length=180)),
                ("about_title_ar", models.CharField(default="ماذا عن وود فلو؟", max_length=180)),
                ("about_body_en", models.TextField(blank=True, default="WoodFlow brings the factory and the customer together in one clear furniture experience. Explore the collection, choose the options the factory offers, and follow every order from your account.")),
                ("about_body_ar", models.TextField(blank=True, default="وود فلو بيجمع المصنع والعميل في تجربة واحدة واضحة لشراء الأثاث. اكتشف المنتجات، واختار المواصفات المتاحة من المصنع، وتابع طلبك من حسابك.")),
                ("how_title_en", models.CharField(default="How to place an order", max_length=180)),
                ("how_title_ar", models.CharField(default="كيفية عمل طلب", max_length=180)),
                ("how_body_en", models.TextField(blank=True, default="1. Browse the furniture collection and open the product you like.\n2. Review the product details and choose Add to basket or Buy now.\n3. Add any other pieces you need, then continue to checkout.\n4. Sign in or create an account, enter your delivery address and choose a payment method.\n5. The factory reviews your request. You can add items or edit the order while it is still waiting for confirmation.\n6. After the factory confirms the order, follow its progress and read factory messages from My Orders.")),
                ("how_body_ar", models.TextField(blank=True, default="1. تصفح مجموعة الأثاث وافتح صفحة المنتج الذي أعجبك.\n2. راجع تفاصيل المنتج واختر إضافة إلى السلة أو اشترِ الآن.\n3. أضف باقي المنتجات التي تحتاجها، ثم انتقل لإتمام الطلب.\n4. سجل الدخول أو أنشئ حسابًا، واكتب عنوان التوصيل واختر طريقة الدفع.\n5. يراجع المصنع طلبك. يمكنك إضافة منتجات أو تعديل الطلب ما دام في انتظار التأكيد.\n6. بعد تأكيد المصنع، تابع حالة الطلب واقرأ رسائل المصنع من صفحة طلباتي.")),
                ("facebook_url", models.URLField(blank=True)),
                ("instagram_url", models.URLField(blank=True)),
                ("whatsapp_url", models.URLField(blank=True)),
                ("tiktok_url", models.URLField(blank=True)),
                ("youtube_url", models.URLField(blank=True)),
                ("contact_phone", models.CharField(blank=True, max_length=40)),
                ("contact_email", models.EmailField(blank=True, max_length=254)),
                ("footer_note_en", models.CharField(blank=True, default="Thoughtfully made furniture, directly from the factory.", max_length=220)),
                ("footer_note_ar", models.CharField(blank=True, default="أثاث متصمم بعناية، مباشرة من المصنع.", max_length=220)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Website content and links", "verbose_name_plural": "Website content and links"},
        ),
    ]
