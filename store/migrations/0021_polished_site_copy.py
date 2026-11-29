from django.db import migrations


OLD_AND_NEW = {
    "about_body_en": (
        "WoodFlow brings the factory and the customer together in one clear furniture experience. Explore the collection, choose the options the factory offers, and follow every order from your account.",
        "WoodFlow is the direct digital connection between a furniture factory and the people who live with its work. Explore a carefully presented collection, review the materials and colours actually offered by the factory, and submit clear product specifications in one place. From your first inspiration to delivery, WoodFlow is designed to make furniture selection, factory communication and order tracking more transparent and straightforward.",
    ),
    "about_body_ar": (
        "وود فلو بيجمع المصنع والعميل في تجربة واحدة واضحة لشراء الأثاث. اكتشف المنتجات، واختار المواصفات المتاحة من المصنع، وتابع طلبك من حسابك.",
        "وود فلو هي حلقة الوصل الرقمية بين مصنع الأثاث والعميل. من خلال الموقع تقدر تستكشف المنتجات، وتشوف الخامات والألوان والمقاسات اللي المصنع موفرها فعلًا، وتحدد مواصفات طلبك بوضوح. هدفنا نخلي رحلة اختيار الأثاث والتواصل مع المصنع ومتابعة الطلب أكثر سهولة وشفافية، من أول فكرة لحد استلام المنتج.",
    ),
    "how_body_en": (
        "1. Browse the furniture collection and open the product you like.\n2. Review the product details and choose Add to basket or Buy now.\n3. Add any other pieces you need, then continue to checkout.\n4. Sign in or create an account, enter your delivery address and choose a payment method.\n5. The factory reviews your request. You can add items or edit the order while it is still waiting for confirmation.\n6. After the factory confirms the order, follow its progress and read factory messages from My Orders.",
        "1. Explore the collection and open a product to review its photos, description and price.\n2. Select Add to basket to continue shopping, or Buy now to proceed directly with this item.\n3. On the options page, choose the quantity and any colours, materials or standard sizes listed by the factory. For a custom piece, enter both length and width.\n4. Sign in or create a customer account. Orders can only be placed from an account.\n5. Enter your delivery details carefully, including governorate, area and street address, then select Cash or Card as your payment method.\n6. Submit your request for factory review. While it is waiting for confirmation, you can edit it or add more products. Once the factory confirms it, customer edits and cancellation are closed.\n7. Track the latest order status and read private factory messages from My Orders.",
    ),
    "how_body_ar": (
        "1. تصفح مجموعة الأثاث وافتح صفحة المنتج الذي أعجبك.\n2. راجع تفاصيل المنتج واختر إضافة إلى السلة أو اشترِ الآن.\n3. أضف باقي المنتجات التي تحتاجها، ثم انتقل لإتمام الطلب.\n4. سجل الدخول أو أنشئ حسابًا، واكتب عنوان التوصيل واختر طريقة الدفع.\n5. يراجع المصنع طلبك. يمكنك إضافة منتجات أو تعديل الطلب ما دام في انتظار التأكيد.\n6. بعد تأكيد المصنع، تابع حالة الطلب واقرأ رسائل المصنع من صفحة طلباتي.",
        "1. استكشف مجموعة الأثاث وافتح المنتج لمراجعة الصور والوصف والسعر.\n2. اختر «أضف إلى السلة» لو هتكمل تسوق، أو «اشترِ الآن» لو هتطلب المنتج مباشرة.\n3. في صفحة المواصفات، حدد الكمية واختر من الألوان والخامات والمقاسات اللي المصنع مسجلها. ولو محتاج مقاس خاص، اكتب الطول والعرض معًا.\n4. سجل الدخول أو أنشئ حساب عميل؛ لا يمكن إرسال طلب شراء من غير حساب.\n5. اكتب عنوان التوصيل بدقة، بما فيه المحافظة والمنطقة والشارع، ثم اختر الدفع كاش أو بالبطاقة.\n6. ابعت الطلب للمصنع للمراجعة. تقدر تعدل الطلب أو تضيف منتجات طالما حالته في انتظار تأكيد المصنع. بمجرد تأكيد الطلب، بيتوقف التعديل والإلغاء من حساب العميل.\n7. تابع حالة الطلب واقرأ رسائل المصنع الخاصة من صفحة «طلباتي».",
    ),
}


def upgrade_default_copy(apps, schema_editor):
    SiteContent = apps.get_model("store", "SiteContent")
    try:
        content = SiteContent.objects.using(schema_editor.connection.alias).get(pk=1)
    except SiteContent.DoesNotExist:
        return
    changed = []
    for field, (old_text, new_text) in OLD_AND_NEW.items():
        if getattr(content, field) in ("", old_text):
            setattr(content, field, new_text)
            changed.append(field)
    if changed:
        content.save(using=schema_editor.connection.alias, update_fields=changed)


class Migration(migrations.Migration):
    dependencies = [("store", "0020_accountprofile_staff_role")]

    operations = [migrations.RunPython(upgrade_default_copy, migrations.RunPython.noop)]
