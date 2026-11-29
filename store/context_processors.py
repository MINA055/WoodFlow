"""Small, safe common context for the current user's notification badge."""

def woodflow_notifications(request):
    count = 0
    user = getattr(request, "user", None)
    if user and getattr(user, "is_authenticated", False):
        try:
            from .models import SiteNotification
            count = SiteNotification.objects.filter(user=user, is_read=False).count()
        except Exception:
            # Keep public/login pages renderable during first setup before migrations are applied.
            count = 0
    return {"woodflow_unread_notification_count": count}


def woodflow_chatbot_faqs(request):
    """Expose only active, manager-approved suggested FAQs to the customer chatbot."""
    language = (request.COOKIES.get("woodflow_language") or "en").lower()
    language = "ar" if language.startswith("ar") else "en"
    faqs = []
    remaining_faqs = []
    try:
        from .models import FAQEntry
        suggested = list(FAQEntry.objects.filter(is_active=True, show_suggested=True).order_by("-priority", "question"))
        faqs = suggested[:10]
        shown_ids = {faq.pk for faq in faqs}
        for faq in FAQEntry.objects.filter(is_active=True).exclude(pk__in=shown_ids).order_by("-priority", "question"):
            remaining_faqs.append(faq)
        for faq in faqs + remaining_faqs:
            faq.display_question = faq.display_question_for(language)
    except Exception:
        # Public pages remain usable before the new FAQ migration has been applied.
        faqs = []
        remaining_faqs = []
    return {
        "woodflow_chatbot_faqs": faqs,
        "woodflow_chatbot_remaining_faqs": remaining_faqs,
        "woodflow_server_language": language,
    }


def woodflow_cart_count(request):
    """Expose a lightweight basket quantity for the public navigation."""
    raw = getattr(request, "session", {}).get("woodflow_cart", {})
    count = 0
    if isinstance(raw, dict):
        for item in raw.values():
            try:
                count += max(0, int(item.get("quantity", 1)))
            except (AttributeError, TypeError, ValueError):
                continue
    return {"woodflow_cart_count": count}


def woodflow_site_content(request):
    """Expose editable website content/social links without blocking first-time setup."""
    try:
        from .models import SiteContent
        content = SiteContent.current()
    except Exception:
        from .models import SiteContent
        content = SiteContent()
    return {"woodflow_site_content": content}


def woodflow_staff_role(request):
    """Expose only the current employee's assigned workspace to navigation templates."""
    user = getattr(request, "user", None)
    role = ""
    if user and getattr(user, "is_authenticated", False) and getattr(user, "is_staff", False):
        if getattr(user, "is_superuser", False):
            role = "owner"
        else:
            try:
                role = user.woodflow_profile.staff_role or "orders"
            except Exception:
                role = "orders"
    return {"woodflow_staff_role": role}
