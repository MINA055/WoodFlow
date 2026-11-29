import json
import re
import uuid
import mimetypes
from difflib import SequenceMatcher
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model, login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.forms import inlineformset_factory
from django.db.models import Q, Count, Sum, F
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse
from urllib.parse import urlencode, urlsplit
from django.views.decorators.http import require_GET, require_POST
from .forms import (
    AccountSettingsForm, CartCheckoutForm, CustomerAddressForm, CustomerPaymentMethodForm, CustomerProfileForm, CustomerRegistrationForm, SiteAccountManageForm, SiteDeliveryAreaCreateForm,
    DesignIdeaForm, EmailOrUsernameAuthenticationForm, OrderCancellationForm, OrderCreateForm,
    SiteContentForm, SiteProductForm, SiteAccountCreateForm, SiteOrderForm, StaffOrderDecisionForm,
    SiteFAQForm, SiteDesignQuestionForm, SiteDesignOptionForm, SiteLibraryImageForm, SiteOrderItemForm, SiteCategoryForm,
)
from .models import (
    AccountProfile, Category, CustomerAddress, CustomerPaymentMethod, CustomDesignOrder, DesignConceptImage,
    DesignLibraryImage, DesignOption, DesignQuestion, DesignRequest, District, Driver,
    FAQEntry, Governorate, Material, Order, OrderChangeLog, OrderItem, OrderMessage, Product, ProductStockMovement, Shipment, SiteNotification,
    SupportEvent, SupportNote, SupportTicket, TransportCompany, Vehicle, SiteContent,
)

SiteOrderItemFormSet = inlineformset_factory(Order, OrderItem, form=SiteOrderItemForm, extra=0, can_delete=True)



def _can_view_design_request(request, design_request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return True
        if request.user.is_staff and (
            request.user.has_perm("store.view_designrequest")
            or request.user.has_perm("store.view_customdesignorder")
            or request.user.has_perm("store.change_customdesignorder")
        ):
            return True
        if design_request.customer_id == request.user.pk:
            return True
        # A guest may generate an idea, then sign in when sending it to the factory.
        # Keep that same-browser preview available until it is linked to the new account.
        return (
            design_request.customer_id is None
            and request.session.get("last_design_request_id") == design_request.pk
        )
    return (
        design_request.customer_id is None
        and request.session.get("last_design_request_id") == design_request.pk
    )


@require_GET
def design_concept_image(request, pk):
    """Serve a private AI variation only to its design owner or authorized factory staff."""
    concept = get_object_or_404(DesignConceptImage.objects.select_related("design_request"), pk=pk)
    if not _can_view_design_request(request, concept.design_request):
        raise Http404("Design image not found")
    if not concept.image:
        raise Http404("Design image not found")
    content_type = mimetypes.guess_type(concept.image.name)[0] or "image/png"
    try:
        return FileResponse(concept.image.open("rb"), content_type=content_type)
    except (FileNotFoundError, OSError):
        raise Http404("Design image not found")


@require_GET
def design_preview_image(request, pk):
    """Serve the legacy first-preview image through the same ownership check."""
    design_request = get_object_or_404(DesignRequest, pk=pk)
    if not _can_view_design_request(request, design_request) or not design_request.generated_image:
        raise Http404("Design image not found")
    content_type = mimetypes.guess_type(design_request.generated_image.name)[0] or "image/png"
    try:
        return FileResponse(design_request.generated_image.open("rb"), content_type=content_type)
    except (FileNotFoundError, OSError):
        raise Http404("Design image not found")


def block_public_design_media(request, path=""):
    """Prevent generated concept images from bypassing the owner-checked view via /media/."""
    raise Http404("Design image not found")


def home(request):
    """Brand landing page: intentionally decorative and never renders live catalogue products."""
    language = _ui_language(request)
    try:
        site_content = SiteContent.current()
    except Exception:
        site_content = SiteContent()
    return render(request, "store/home.html", {"site_content": site_content, "ui_language": language})


def about_page(request):
    try:
        content = SiteContent.current()
    except Exception:
        content = SiteContent()
    return render(request, "store/content_page.html", {"page_kind": "about", "site_content": content})


def how_to_order_page(request):
    try:
        content = SiteContent.current()
    except Exception:
        content = SiteContent()
    return render(request, "store/content_page.html", {"page_kind": "how", "site_content": content})


def product_list(request):
    products = Product.objects.filter(is_active=True, is_available=True).select_related("category")
    category_slug = request.GET.get("category", "")
    query = request.GET.get("q", "").strip()
    if category_slug:
        products = products.filter(category__slug=category_slug)
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query) | Q(available_colors__icontains=query) | Q(available_wood_types__icontains=query))
    return render(request, "store/product_list.html", {
        "products": products,
        "categories": Category.objects.all(),
        "active_category": category_slug,
        "query": query,
    })


def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    ordered_order = None
    if request.user.is_authenticated and not request.user.is_staff:
        ordered_order = Order.objects.filter(customer=request.user, items__product=product).distinct().order_by("-created_at").first()
    customize_path = reverse("product_customize", args=[product.slug])
    return render(request, "store/product_detail.html", {
        "product": product, "ordered_order": ordered_order,
        "product_styles": product.style_list, "product_colors": product.color_list, "product_materials": product.wood_list,
        "product_sizes": product.standard_size_list,
        "customize_basket_url": f"{customize_path}?intent=basket",
        "customize_buy_url": f"{customize_path}?intent=buy",
    })


def product_customize(request, slug):
    """Collect options on a separate page; only signed-in customer accounts can buy."""
    product = get_object_or_404(Product, slug=slug, is_active=True, is_available=True)
    if not request.user.is_authenticated:
        messages.info(request, "Please sign in or create a customer account before adding products or placing an order.")
        next_url = request.get_full_path()
        return redirect(f"{reverse('login')}?{urlencode({'next': next_url})}")
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))
    if product.stock_quantity is None:
        messages.error(request, "The factory has not entered the stock count for this product yet.")
        return redirect("product_detail", slug=product.slug)
    if product.stock_quantity <= 0:
        messages.error(request, "This product is currently out of stock. Please contact the factory.")
        return redirect("product_detail", slug=product.slug)
    if request.method == "POST":
        try:
            quantity = int(request.POST.get("quantity", "1"))
            if not 1 <= quantity <= 50:
                raise ValueError
        except (TypeError, ValueError):
            messages.error(request, "Enter a quantity between 1 and 50.")
            return redirect("product_customize", slug=product.slug)
        if product.stock_quantity is not None and quantity > product.stock_quantity:
            messages.error(request, f"Only {product.stock_quantity} unit(s) are available in stock.")
            return redirect("product_customize", slug=product.slug)
        style = (request.POST.get("requested_style") or "").strip()
        color = (request.POST.get("requested_color") or "").strip()
        material = (request.POST.get("requested_wood_type") or "").strip()
        size = (request.POST.get("requested_size") or "").strip()
        if product.style_list and not style:
            messages.error(request, "Choose a style before continuing.")
            return redirect("product_customize", slug=product.slug)
        if style and style not in product.style_list:
            messages.error(request, "Choose a style offered by the factory.")
            return redirect("product_customize", slug=product.slug)
        if product.color_list and not color:
            messages.error(request, "Choose a colour before continuing.")
            return redirect("product_customize", slug=product.slug)
        if color and color not in product.color_list:
            messages.error(request, "Choose a colour offered by the factory.")
            return redirect("product_customize", slug=product.slug)
        if product.wood_list and not material:
            messages.error(request, "Choose a material before continuing.")
            return redirect("product_customize", slug=product.slug)
        if material and material not in product.wood_list:
            messages.error(request, "Choose a material offered by the factory.")
            return redirect("product_customize", slug=product.slug)

        size_mode = (request.POST.get("dimension_mode") or "").strip()
        length_raw = (request.POST.get("length_cm") or "").strip()
        width_raw = (request.POST.get("width_cm") or "").strip()
        factory_sizes = product.standard_size_list
        length = width = ""
        if factory_sizes and size_mode == "factory":
            if size not in factory_sizes:
                messages.error(request, "Choose one factory size before continuing.")
                return redirect("product_customize", slug=product.slug)
            if length_raw or width_raw:
                messages.error(request, "Choose either a factory size or custom dimensions, not both.")
                return redirect("product_customize", slug=product.slug)
        elif size_mode == "custom" or not factory_sizes:
            if size:
                messages.error(request, "Choose either a factory size or custom dimensions, not both.")
                return redirect("product_customize", slug=product.slug)
            if not length_raw or not width_raw:
                messages.error(request, "Enter both custom Length and Width before continuing.")
                return redirect("product_customize", slug=product.slug)
            try:
                length_value, width_value = Decimal(length_raw), Decimal(width_raw)
                if not (Decimal("0") < length_value <= Decimal("1000") and Decimal("0") < width_value <= Decimal("1000")):
                    raise ValueError
                length, width = str(length_value.normalize()), str(width_value.normalize())
            except Exception:
                messages.error(request, "Length and Width must be valid positive measurements in centimetres.")
                return redirect("product_customize", slug=product.slug)
        else:
            messages.error(request, "Choose a factory size or select custom dimensions.")
            return redirect("product_customize", slug=product.slug)

        cart_data = request.session.get(CART_SESSION_KEY, {})
        if not isinstance(cart_data, dict):
            cart_data = {}
        if any(str(line.get("product_id", "")) == str(product.pk) for line in cart_data.values() if isinstance(line, dict)):
            messages.error(request, "This product is already in your basket. You cannot add the same product twice.")
            return redirect("cart")
        line_id = uuid.uuid4().hex[:12]
        cart_data[line_id] = {
            "product_id": product.pk, "quantity": quantity, "requested_style": style, "requested_color": color,
            "requested_wood_type": material, "requested_size": size, "length_cm": length,
            "width_cm": width, "customization_notes": (request.POST.get("customization_notes") or "").strip()[:1500],
        }
        request.session[CART_SESSION_KEY] = cart_data
        request.session.modified = True
        messages.success(request, f"{product.name} was added to your basket.")
        if request.POST.get("buy_now") == "1":
            return redirect("cart_checkout")
        return redirect("cart")
    return render(request, "store/product_customize.html", {
        "product": product, "product_styles": product.style_list, "product_colors": product.color_list,
        "product_materials": product.wood_list, "product_sizes": product.standard_size_list,
        "buy_now_intent": request.GET.get("intent") == "buy",
    })


def _employee_role(user):
    """Return the single limited workspace assigned to a non-owner employee."""
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_staff", False):
        return ""
    if getattr(user, "is_superuser", False):
        return "owner"
    try:
        return user.woodflow_profile.staff_role or AccountProfile.StaffRole.ORDERS
    except AccountProfile.DoesNotExist:
        # Legacy staff accounts predate role assignment: keep them in the safest
        # operational role, never silently promote them to full administration.
        return AccountProfile.StaffRole.ORDERS


def _has_staff_role(user, role):
    return bool(
        user and getattr(user, "is_authenticated", False) and getattr(user, "is_active", False)
        and (getattr(user, "is_superuser", False) or (
            getattr(user, "is_staff", False) and _employee_role(user) == role
        ))
    )


def _default_account_destination(user):
    """Send every account type to its own workspace after authentication."""
    from django.urls import reverse
    if user.is_superuser:
        return reverse("manager_dashboard")
    if user.is_staff:
        destinations = {
            AccountProfile.StaffRole.ORDERS: "site_admin_orders",
            AccountProfile.StaffRole.SUPPORT: "support_queue",
            AccountProfile.StaffRole.CATALOGUE: "site_admin_products",
        }
        return reverse(destinations.get(_employee_role(user), "site_admin_orders"))
    return reverse("my_orders")


def _safe_next_url(request, fallback=None, user=None):
    """Honor local redirects only when the authenticated role is allowed to enter that workspace."""
    target = request.POST.get("next") or request.GET.get("next", "")
    account = user or (request.user if request.user.is_authenticated else None)
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts=set(settings.ALLOWED_HOSTS), require_https=request.is_secure()):
        path = urlsplit(target).path or "/"
        if account is not None:
            protected = path.startswith(("/manager/", "/factory/", "/support/", "/site-admin/"))
            if protected:
                if not account.is_staff:
                    return _default_account_destination(account)
                if account.is_superuser:
                    return target
                role = _employee_role(account)
                allowed = (
                    (role == AccountProfile.StaffRole.ORDERS and path.startswith("/site-admin/orders/"))
                    or (role == AccountProfile.StaffRole.SUPPORT and path.startswith("/support/"))
                    or (role == AccountProfile.StaffRole.CATALOGUE and path.startswith(("/site-admin/products/", "/site-admin/categories/")))
                )
                if not allowed:
                    return _default_account_destination(account)
        return target
    if fallback:
        return reverse(fallback)
    if account is not None:
        return _default_account_destination(account)
    return reverse("my_orders")


def customer_register(request):
    if request.user.is_authenticated:
        return redirect(_safe_next_url(request))
    form = CustomerRegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        AccountProfile.objects.update_or_create(user=user, defaults={"phone": form.cleaned_data["phone"]})
        auth_login(request, user)
        messages.success(request, "Your WoodFlow account is ready. You can now track your orders privately.")
        return redirect(_safe_next_url(request, user=user))
    return render(request, "registration/register.html", {
        "form": form, "next_url": request.POST.get("next") or request.GET.get("next", "")
    })


def customer_login(request):
    if request.user.is_authenticated:
        return redirect(_safe_next_url(request))
    form = EmailOrUsernameAuthenticationForm(request, data=request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        account = form.get_user()
        auth_login(request, account)
        messages.success(request, "You are signed in.")
        return redirect(_safe_next_url(request, user=account))
    return render(request, "registration/login.html", {
        "form": form, "next_url": request.POST.get("next") or request.GET.get("next", "")
    })


def staff_login(request):
    """Backward-compatible route: staff now use the unified account login form."""
    target = reverse("login")
    next_url = request.GET.get("next", "")
    return redirect(f"{target}?{urlencode({'next': next_url})}" if next_url else target)


@require_POST
def customer_logout(request):
    auth_logout(request)
    messages.success(request, "تم تسجيل الخروج بنجاح", extra_tags="logout-success")
    return redirect("home")


def _address_form_initial(address):
    return {
        "customer_name": address.recipient_name, "phone": address.phone,
        "alternative_phone": address.alternative_phone, "email": address.email,
        "address": address.street_address, "building_number": address.building_number,
        "floor_number": address.floor_number, "apartment_number": address.apartment_number,
        "governorate": address.governorate_id, "district": address.district_id,
        "delivery_area": address.area, "delivery_city": address.city,
        "delivery_instructions": address.delivery_instructions,
        "saved_address": address.pk,
    }


def _saved_addresses_payload(user):
    addresses = CustomerAddress.objects.filter(user=user).select_related("governorate", "district")
    return [{
        "id": address.pk, "recipient_name": address.recipient_name, "phone": address.phone,
        "alternative_phone": address.alternative_phone, "email": address.email, "street_address": address.street_address,
        "building_number": address.building_number, "floor_number": address.floor_number,
        "apartment_number": address.apartment_number, "area": address.area, "city": address.city,
        "delivery_instructions": address.delivery_instructions,
        "governorate": address.governorate_id, "district": address.district_id,
    } for address in addresses]


def _order_contact_and_delivery(data):
    """Use a selected address-book entry unless the browser clears it after manual edits."""
    saved = data.get("saved_address")
    if saved is not None:
        return {
            "customer_name": saved.recipient_name, "phone": saved.phone,
            "alternative_phone": saved.alternative_phone, "email": saved.email,
            "address": saved.street_address, "building_number": saved.building_number,
            "floor_number": saved.floor_number, "apartment_number": saved.apartment_number,
            "governorate": saved.governorate, "district": saved.district,
            "delivery_area": saved.area, "delivery_city": saved.city,
            "delivery_instructions": saved.delivery_instructions,
        }
    return {
        "customer_name": data["customer_name"], "phone": data["phone"],
        "alternative_phone": data.get("alternative_phone", ""), "email": data.get("email", ""),
        "address": data["address"], "building_number": data.get("building_number", ""),
        "floor_number": data.get("floor_number", ""), "apartment_number": data.get("apartment_number", ""),
        "governorate": data.get("governorate"), "district": data.get("district"),
        "delivery_area": data.get("delivery_area", ""), "delivery_city": data.get("delivery_city", ""),
        "delivery_instructions": data.get("delivery_instructions", ""),
    }


def _maybe_save_order_address(user, data, contact_delivery):
    if not data.get("save_address_book") or data.get("saved_address") is not None:
        return
    first_address = not CustomerAddress.objects.filter(user=user).exists()
    CustomerAddress.objects.create(
        user=user, label=(data.get("address_label") or "Home"),
        recipient_name=contact_delivery["customer_name"], phone=contact_delivery["phone"],
        alternative_phone=contact_delivery["alternative_phone"], email=contact_delivery["email"],
        street_address=contact_delivery["address"], building_number=contact_delivery["building_number"],
        floor_number=contact_delivery["floor_number"], apartment_number=contact_delivery["apartment_number"],
        governorate=contact_delivery.get("governorate"), district=contact_delivery.get("district"),
        area=contact_delivery["delivery_area"], city=contact_delivery["delivery_city"],
        delivery_instructions=contact_delivery["delivery_instructions"], is_default=first_address,
    )


@login_required(login_url="login")
def customer_profile(request):
    """Customer profile, private address book and non-sensitive payment preferences."""
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))

    addresses = CustomerAddress.objects.filter(user=request.user)
    payment_methods = CustomerPaymentMethod.objects.filter(user=request.user)
    edit_address_id = request.GET.get("edit_address") or request.POST.get("address_id")
    selected_address = None
    if edit_address_id and request.method == "GET":
        selected_address = get_object_or_404(CustomerAddress, pk=edit_address_id, user=request.user)

    action = request.POST.get("action", "") if request.method == "POST" else ""
    profile_form = CustomerProfileForm(request.POST if action == "save_profile" else None, instance=request.user)
    address_instance = selected_address
    payment_instance = None
    if action == "save_address" and request.POST.get("address_id"):
        address_instance = get_object_or_404(CustomerAddress, pk=request.POST.get("address_id"), user=request.user)
    if action == "save_payment":
        payment_instance = CustomerPaymentMethod.objects.filter(
            user=request.user, method=request.POST.get("method", "")
        ).first()

    address_form = CustomerAddressForm(
        request.POST if action == "save_address" else None, instance=address_instance
    )
    payment_form = CustomerPaymentMethodForm(
        request.POST if action == "save_payment" else None, instance=payment_instance
    )

    if request.method == "POST":
        if action == "save_profile" and profile_form.is_valid():
            profile_form.save()
            messages.success(request, "Your profile details have been updated.")
            return redirect("customer_profile")
        if action == "save_address" and address_form.is_valid():
            address = address_form.save(commit=False)
            address.user = request.user
            if not addresses.exists() and address_instance is None:
                address.is_default = True
            address.save()
            messages.success(request, "Your address has been saved to your account.")
            return redirect("customer_profile")
        if action == "save_payment" and payment_form.is_valid():
            payment = payment_form.save(commit=False)
            payment.user = request.user
            if not payment_methods.exists() and payment_instance is None:
                payment.is_default = True
            payment.save()
            messages.success(request, "Your payment preference has been saved. No card or bank details are stored.")
            return redirect("customer_profile")
        if action in {"default_address", "delete_address"}:
            address = get_object_or_404(CustomerAddress, pk=request.POST.get("address_id"), user=request.user)
            if action == "default_address":
                address.is_default = True
                address.save()
                messages.success(request, f"{address.label} is now your default address.")
            else:
                was_default = address.is_default
                address.delete()
                if was_default:
                    replacement = CustomerAddress.objects.filter(user=request.user).first()
                    if replacement:
                        replacement.is_default = True
                        replacement.save()
                messages.success(request, "The saved address has been removed.")
            return redirect("customer_profile")
        if action in {"default_payment", "delete_payment"}:
            payment = get_object_or_404(CustomerPaymentMethod, pk=request.POST.get("payment_id"), user=request.user)
            if action == "default_payment":
                payment.is_default = True
                payment.save()
                messages.success(request, f"{payment.nickname} is now your default payment option.")
            else:
                was_default = payment.is_default
                payment.delete()
                if was_default:
                    replacement = CustomerPaymentMethod.objects.filter(user=request.user).first()
                    if replacement:
                        replacement.is_default = True
                        replacement.save()
                messages.success(request, "The saved payment preference has been removed.")
            return redirect("customer_profile")

    return render(request, "store/customer_profile.html", {
        "profile_form": profile_form, "address_form": address_form, "payment_form": payment_form,
        "addresses": addresses, "payment_methods": payment_methods, "editing_address": address_instance,
    })


@login_required(login_url="login")
def account_settings(request):
    """Allow every account to update only its own username, display name and password."""
    form = AccountSettingsForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Your account details were updated successfully.")
        return redirect("account_settings")
    return render(request, "store/account_settings.html", {"form": form})


@login_required(login_url="login")
def my_orders(request):
    orders = Order.objects.filter(customer=request.user).prefetch_related("items__product")
    return render(request, "store/my_orders.html", {"orders": orders})


@login_required(login_url="login")
def order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.prefetch_related("items__product", "messages__author"), pk=pk, customer=request.user
    )
    if request.method == "POST" and request.POST.get("action") == "reply_message":
        body = (request.POST.get("body") or "").strip()
        if not body:
            messages.error(request, "Write your reply before sending it.")
        elif len(body) > 3000:
            messages.error(request, "Your reply must be 3,000 characters or fewer.")
        else:
            OrderMessage.objects.create(order=order, author=request.user, body=body)
            # Notify both full administrators and employees assigned to order operations.
            order_staff = Q(is_staff=True) & (
                Q(woodflow_profile__isnull=True)
                | Q(woodflow_profile__staff_role=AccountProfile.StaffRole.ORDERS)
            )
            recipients = get_user_model().objects.filter(is_active=True).filter(
                Q(is_superuser=True) | order_staff
            ).distinct()
            for recipient in recipients:
                _notify_user(
                    recipient, "Customer replied to an order",
                    f"A customer replied to order {order.order_number}.",
                    reverse("site_admin_order_detail", args=[order.pk]), "order_message",
                )
            messages.success(request, "Your reply was sent to the factory.")
        return redirect("order_detail", pk=order.pk)

    order.messages.filter(author__is_staff=True, is_read=False).update(is_read=True)
    return render(request, "store/order_detail.html", {
        "order": order, "cancellation_form": OrderCancellationForm(),
        "order_messages": order.messages.select_related("author").all(),
        "ui_language": _ui_language(request),
    })


@login_required(login_url="login")
@require_POST
def order_cancel(request, pk):
    """Cancel an order owned by the customer, only before production/physical dispatch."""
    form = OrderCancellationForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Choose a cancellation reason. If you select Other, explain it before confirming.")
        return redirect("order_detail", pk=pk)

    with transaction.atomic():
        order = get_object_or_404(Order.objects.select_for_update(), pk=pk, customer=request.user)
        shipment = Shipment.objects.select_for_update().filter(order=order).first()
        # Re-check eligibility on the server, inside the transaction, rather than trusting UI visibility.
        shipment_locked = bool(shipment and (shipment.dispatched_at or shipment.status in {
            Shipment.Status.PICKED_UP, Shipment.Status.IN_TRANSIT, Shipment.Status.OUT_FOR_DELIVERY,
            Shipment.Status.DELIVERED, Shipment.Status.FAILED, Shipment.Status.RETURNED,
        }))
        if not order.can_customer_cancel or shipment_locked:
            messages.error(request, "This order has entered a stage that cannot be cancelled directly. Contact the factory to request a review.")
            return redirect("order_detail", pk=order.pk)

        old_status = order.status
        old_payment_status = order.payment_status
        reason_code = form.cleaned_data["reason_code"]
        reason_label = dict(Order._meta.get_field("cancellation_reason_code").choices).get(reason_code, reason_code)
        reason_text = form.cleaned_data.get("other_reason", "").strip() if reason_code == "other" else reason_label
        if not reason_text:
            messages.error(request, "A cancellation reason is required.")
            return redirect("order_detail", pk=order.pk)

        order.status = Order.Status.CANCELLED
        order.cancellation_reason_code = reason_code
        order.cancellation_reason = reason_text
        order.cancelled_at = timezone.now()
        order.cancelled_by = request.user
        order.save(update_fields=[
            "status", "cancellation_reason_code", "cancellation_reason", "cancelled_at",
            "cancelled_by", "updated_at",
        ])
        if shipment and not shipment.dispatched_at and shipment.status in {Shipment.Status.PENDING, Shipment.Status.ASSIGNED}:
            shipment.status = Shipment.Status.CANCELLED
            shipment.save(update_fields=["status", "updated_at"])

        OrderChangeLog.objects.create(
            order=order, actor=request.user, change_type="customer_cancellation",
            reason=f"{reason_code}: {reason_text}",
            old_values={"status": old_status, "payment_status": old_payment_status},
            new_values={"status": Order.Status.CANCELLED, "payment_status": order.payment_status},
        )
        _notify_staff(
            f"Order cancelled: {order.order_number}",
            f"Customer {order.customer_name} cancelled the order. Reason: {reason_text}",
            reverse("factory_dashboard"),
            role=AccountProfile.StaffRole.ORDERS,
        )

    if order.payment_status == Order.PaymentStatus.PAID:
        messages.success(request, "The order was cancelled. The recorded payment was not refunded automatically; contact the factory to review the payment policy.")
    else:
        messages.success(request, "Your order was cancelled successfully. The reason and time were recorded.")
    return redirect("order_detail", pk=order.pk)


CART_SESSION_KEY = "woodflow_cart"


def _cart_lines(request):
    """Resolve the session basket against current, active catalogue records."""
    raw = request.session.get(CART_SESSION_KEY, {})
    lines = []
    cleaned = {}
    seen_product_ids = set()
    if not isinstance(raw, dict):
        raw = {}
    for line_id, data in raw.items():
        try:
            product = Product.objects.select_related("category").get(
                pk=int(data.get("product_id")), is_active=True, is_available=True
            )
            quantity = max(1, min(50, int(data.get("quantity", 1))))
        except (Product.DoesNotExist, TypeError, ValueError, AttributeError):
            continue
        if product.pk in seen_product_ids:
            # Keep the first valid line for a product; one product may appear only once per basket.
            continue
        seen_product_ids.add(product.pk)
        item = {
            "line_id": str(line_id),
            "product": product,
            "quantity": quantity,
            "requested_style": str(data.get("requested_style", ""))[:120],
            "requested_color": str(data.get("requested_color", ""))[:80],
            "requested_wood_type": str(data.get("requested_wood_type", ""))[:80],
            "requested_size": str(data.get("requested_size", ""))[:120],
            "length_cm": data.get("length_cm") or "",
            "width_cm": data.get("width_cm") or "",
            "customization_notes": str(data.get("customization_notes", ""))[:1500],
        }
        factory_sizes = product.standard_size_list
        raw_size = item["requested_size"]
        if raw_size.startswith("Standard: "):
            raw_size = raw_size.removeprefix("Standard: ").strip()
        raw_length, raw_width = item["length_cm"], item["width_cm"]
        if raw_size.startswith("Custom:") and not (raw_length and raw_width):
            import re
            match = re.search(r"(\d+(?:\.\d+)?)\s*[×xX]\s*(\d+(?:\.\d+)?)", raw_size)
            if match:
                raw_length, raw_width = match.group(1), match.group(2)
                raw_size = ""
        configuration_error = ""
        if product.stock_quantity is None:
            configuration_error = "The factory has not entered the available stock count for this product yet."
        elif product.stock_quantity < quantity:
            configuration_error = (
                f"Only {product.stock_quantity} unit(s) remain in stock. Please reduce the quantity."
                if product.stock_quantity else "This product is currently out of stock."
            )
        elif product.style_list and item["requested_style"] not in product.style_list:
            configuration_error = "Choose a style offered by the factory."
        elif item["requested_style"] and item["requested_style"] not in product.style_list:
            configuration_error = "Choose a style offered by the factory."
        elif product.color_list and item["requested_color"] not in product.color_list:
            configuration_error = "Choose a colour before continuing."
        elif item["requested_color"] and item["requested_color"] not in product.color_list:
            configuration_error = "Choose a colour offered by the factory."
        elif product.wood_list and item["requested_wood_type"] not in product.wood_list:
            configuration_error = "Choose a material before continuing."
        elif item["requested_wood_type"] and item["requested_wood_type"] not in product.wood_list:
            configuration_error = "Choose a material offered by the factory."
        elif raw_size and (raw_size not in factory_sizes or raw_length or raw_width):
            configuration_error = "Choose either a factory size or custom dimensions, not both."
        elif raw_size:
            item["requested_size"] = f"Standard: {raw_size}"
        elif raw_length and raw_width:
            try:
                length_value, width_value = Decimal(str(raw_length)), Decimal(str(raw_width))
                if not (Decimal("0") < length_value <= Decimal("1000") and Decimal("0") < width_value <= Decimal("1000")):
                    raise ValueError
                item["length_cm"] = str(length_value.normalize())
                item["width_cm"] = str(width_value.normalize())
                # Keep custom dimensions in dedicated fields; do not duplicate them
                # inside requested_size, which is reserved for a factory size label.
                item["requested_size"] = ""
            except Exception:
                configuration_error = "Length and Width must be valid positive measurements in centimetres."
        else:
            configuration_error = "Choose a factory size or enter both custom dimensions."
        item["configuration_error"] = configuration_error
        item["subtotal"] = product.price * quantity
        lines.append(item)
        cleaned[str(line_id)] = {key: value for key, value in data.items() if key in {
            "product_id", "quantity", "requested_style", "requested_color", "requested_wood_type", "requested_size",
            "length_cm", "width_cm", "customization_notes",
        }}
    if cleaned != raw:
        request.session[CART_SESSION_KEY] = cleaned
        request.session.modified = True
    return lines


def cart(request):
    if not request.user.is_authenticated:
        messages.info(request, "Your basket is private to your account. Sign in or create a customer account to view it and place an order.")
        return redirect(f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}")
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))
    lines = _cart_lines(request)
    total = sum((line["subtotal"] for line in lines), start=Decimal("0.00"))
    pending_orders = []
    if request.user.is_authenticated and not request.user.is_staff:
        pending_orders = Order.objects.filter(customer=request.user, status=Order.Status.PENDING).prefetch_related("items")[:10]
    return render(request, "store/cart.html", {
        "cart_lines": lines, "cart_total": total, "pending_orders": pending_orders,
    })


@require_POST
def cart_add(request, product_id):
    if not request.user.is_authenticated:
        messages.info(request, "Please sign in or create a customer account before adding products to your basket.")
        product_for_login = get_object_or_404(Product, pk=product_id)
        options_url = reverse('product_customize', args=[product_for_login.slug])
        return redirect(f"{reverse('login')}?{urlencode({'next': options_url})}")
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))
    product = get_object_or_404(Product, pk=product_id, is_active=True, is_available=True)
    try:
        quantity = int(request.POST.get("quantity", "1"))
        if not 1 <= quantity <= 50:
            raise ValueError
    except (TypeError, ValueError):
        messages.error(request, "Enter a quantity between 1 and 50.")
        return redirect("product_customize", slug=product.slug)

    if product.stock_quantity is None:
        messages.error(request, "The factory has not entered the stock count for this product yet.")
        return redirect("product_detail", slug=product.slug)
    if product.stock_quantity <= 0:
        messages.error(request, "This product is currently out of stock. Please contact the factory.")
        return redirect("product_detail", slug=product.slug)
    if product.stock_quantity is not None and quantity > product.stock_quantity:
        messages.error(request, f"Only {product.stock_quantity} unit(s) are available in stock.")
        return redirect("product_customize", slug=product.slug)

    style = (request.POST.get("requested_style") or "").strip()
    color = (request.POST.get("requested_color") or "").strip()
    material = (request.POST.get("requested_wood_type") or "").strip()
    if product.style_list and not style:
        messages.error(request, "Choose a style before continuing.")
        return redirect("product_customize", slug=product.slug)
    if style and style not in product.style_list:
        messages.error(request, "Choose a style offered by the factory.")
        return redirect("product_customize", slug=product.slug)
    if product.color_list and not color:
        messages.error(request, "Choose a colour before continuing.")
        return redirect("product_customize", slug=product.slug)
    if color and color not in product.color_list:
        messages.error(request, "Choose a colour from the options provided by the factory.")
        return redirect("product_customize", slug=product.slug)
    if product.wood_list and not material:
        messages.error(request, "Choose a material before continuing.")
        return redirect("product_customize", slug=product.slug)
    if material and material not in product.wood_list:
        messages.error(request, "Choose a material from the options provided by the factory.")
        return redirect("product_customize", slug=product.slug)

    requested_size = (request.POST.get("requested_size") or "").strip()
    factory_sizes = product.standard_size_list
    if requested_size and requested_size not in factory_sizes:
        messages.error(request, "Choose a standard size entered by the factory.")
        return redirect("product_customize", slug=product.slug)
    length_raw = (request.POST.get("length_cm") or "").strip()
    width_raw = (request.POST.get("width_cm") or "").strip()
    length = width = ""
    # The legacy endpoint follows the same exclusive sizing rule as the current
    if requested_size and (length_raw or width_raw):
        messages.error(request, "Choose either a factory size or custom dimensions, not both.")
        return redirect("product_customize", slug=product.slug)
    if factory_sizes and not requested_size and not (length_raw and width_raw):
        messages.error(request, "Choose a factory size or enter both custom dimensions.")
        return redirect("product_customize", slug=product.slug)
    if not factory_sizes and not (length_raw and width_raw):
        messages.error(request, "Enter both custom dimensions before continuing.")
        return redirect("product_customize", slug=product.slug)
    if bool(length_raw) != bool(width_raw):
        messages.error(request, "Enter both Length and Width, or choose a factory size.")
        return redirect("product_customize", slug=product.slug)
    if length_raw and width_raw:
        try:
            length_value, width_value = Decimal(length_raw), Decimal(width_raw)
            if length_value <= 0 or width_value <= 0 or length_value > 1000 or width_value > 1000:
                raise ValueError
            length, width = str(length_value.normalize()), str(width_value.normalize())
        except Exception:
            messages.error(request, "Length and Width must be valid positive measurements in centimetres.")
            return redirect("product_customize", slug=product.slug)

    cart_data = request.session.get(CART_SESSION_KEY, {})
    if not isinstance(cart_data, dict):
        cart_data = {}
    if any(str(line.get("product_id", "")) == str(product.pk) for line in cart_data.values() if isinstance(line, dict)):
        messages.error(request, "This product is already in your basket. You cannot add the same product twice.")
        return redirect("cart")
    line_id = uuid.uuid4().hex[:12]
    cart_data[line_id] = {
        "product_id": product.pk, "quantity": quantity, "requested_style": style,
        "requested_color": color, "requested_wood_type": material, "requested_size": requested_size,
        "length_cm": length, "width_cm": width,
        "customization_notes": (request.POST.get("customization_notes") or "").strip()[:1500],
    }
    request.session[CART_SESSION_KEY] = cart_data
    request.session.modified = True
    messages.success(request, f"{product.name} was added to your basket.")
    if request.POST.get("buy_now") == "1":
        return redirect("cart_checkout")
    return redirect("cart")


@login_required(login_url="login")
@require_POST
def cart_update(request, line_id):
    cart_data = request.session.get(CART_SESSION_KEY, {})
    if str(line_id) not in cart_data:
        raise Http404("Basket item not found")
    try:
        quantity = int(request.POST.get("quantity", "1"))
        if not 1 <= quantity <= 50:
            raise ValueError
    except (TypeError, ValueError):
        messages.error(request, "Enter a quantity between 1 and 50.")
        return redirect("cart")
    line = cart_data[str(line_id)]
    product = get_object_or_404(Product, pk=line.get("product_id"), is_active=True, is_available=True)
    if product.stock_quantity is None or quantity > product.stock_quantity:
        messages.error(request, f"Only {product.stock_quantity or 0} unit(s) are available for {product.name}.")
        return redirect("cart")
    line["quantity"] = quantity
    request.session[CART_SESSION_KEY] = cart_data
    request.session.modified = True
    return redirect("cart")


@login_required(login_url="login")
@require_POST
def cart_remove(request, line_id):
    cart_data = request.session.get(CART_SESSION_KEY, {})
    cart_data.pop(str(line_id), None)
    request.session[CART_SESSION_KEY] = cart_data
    request.session.modified = True
    return redirect("cart")


@login_required(login_url="login")
def cart_checkout(request):
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))
    lines = _cart_lines(request)
    if not lines:
        messages.info(request, "Your basket is empty. Add a product before checkout.")
        return redirect("product_list")
    if any(line.get("configuration_error") for line in lines):
        messages.error(request, "Review the product details in your basket before continuing to checkout.")
        return redirect("cart")
    profile_phone = AccountProfile.objects.filter(user=request.user).values_list("phone", flat=True).first()
    initial = {
        "customer_name": request.user.get_full_name().strip() or request.user.get_username(),
        "phone": profile_phone or "",
        "email": request.user.email,
    }
    form = CartCheckoutForm(request.POST if request.method == "POST" else None, customer=request.user, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        contact = _order_contact_and_delivery(data)
        try:
            with transaction.atomic():
                order = Order.objects.create(
                    customer=request.user, governorate=contact.get("governorate"), district=contact.get("district"),
                    customer_name=contact["customer_name"], phone=contact["phone"],
                    alternative_phone=contact["alternative_phone"], email=contact["email"],
                    address=contact["address"], building_number=contact["building_number"],
                    floor_number=contact["floor_number"], apartment_number=contact["apartment_number"],
                    delivery_area=contact["delivery_area"], delivery_city=contact["delivery_city"],
                    delivery_instructions=contact["delivery_instructions"], payment_method=data["payment_method"],
                    payment_status=Order.PaymentStatus.UNPAID,
                    shipping_fee=(contact.get("district").delivery_fee if contact.get("district") and contact["district"].is_deliverable else None),
                )
                for line in lines:
                    OrderItem.objects.create(
                        order=order, product=line["product"], quantity=line["quantity"],
                        unit_price=line["product"].price, requested_style=line["requested_style"], requested_color=line["requested_color"],
                        requested_wood_type=line["requested_wood_type"], requested_size=line["requested_size"],
                        requested_length_cm=Decimal(line["length_cm"]) if line["length_cm"] else None,
                        requested_width_cm=Decimal(line["width_cm"]) if line["width_cm"] else None,
                        customization_notes=line["customization_notes"],
                    )
                _maybe_save_order_address(request.user, data, contact)
                request.session[CART_SESSION_KEY] = {}
                request.session.modified = True
        except ValidationError as exc:
            detail = "; ".join(str(value) for value in getattr(exc, "messages", [str(exc)]))
            messages.error(request, detail or "Stock changed during checkout. Please review your basket.")
            return redirect("cart")
        _notify_staff(
            f"New order received: {order.order_number}",
            f"{len(lines)} item line(s) submitted by {order.customer_name}.",
            reverse("factory_dashboard"),
            role=AccountProfile.StaffRole.ORDERS,
        )
        return redirect("order_success", token=order.public_token)
    return render(request, "store/cart_checkout.html", {
        "form": form, "cart_lines": lines,
        "cart_total": sum((line["subtotal"] for line in lines), start=Decimal("0.00")),
        "saved_addresses_data": _saved_addresses_payload(request.user),
        "delivery_window_days": 10,
    })


@login_required(login_url="login")
@require_POST
def cart_attach_to_order(request):
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))
    order_id = request.POST.get("order_id")
    lines = _cart_lines(request)
    if not lines:
        messages.info(request, "Your basket is empty.")
        return redirect("cart")
    if any(line.get("configuration_error") for line in lines):
        messages.error(request, "Review the product details in your basket before adding them to an order.")
        return redirect("cart")
    try:
        with transaction.atomic():
            order = get_object_or_404(Order.objects.select_for_update(), pk=order_id, customer=request.user)
            if not order.can_customer_edit:
                messages.error(request, "The factory has confirmed this order. New products must be placed in a separate order.")
                return redirect("cart")
            existing_product_ids = set(order.items.values_list("product_id", flat=True))
            duplicate_products = [line["product"].name for line in lines if line["product"].pk in existing_product_ids]
            if duplicate_products:
                messages.error(request, "This order already contains: " + ", ".join(duplicate_products) + ". Remove the duplicate from your basket or use a separate order.")
                return redirect("cart")
            for line in lines:
                OrderItem.objects.create(
                    order=order, product=line["product"], quantity=line["quantity"],
                    unit_price=line["product"].price, requested_style=line["requested_style"], requested_color=line["requested_color"],
                    requested_wood_type=line["requested_wood_type"], requested_size=line["requested_size"],
                    requested_length_cm=Decimal(line["length_cm"]) if line["length_cm"] else None,
                    requested_width_cm=Decimal(line["width_cm"]) if line["width_cm"] else None,
                    customization_notes=line["customization_notes"],
                )
            request.session[CART_SESSION_KEY] = {}
            request.session.modified = True
    except ValidationError as exc:
        detail = "; ".join(str(value) for value in getattr(exc, "messages", [str(exc)]))
        messages.error(request, detail or "Stock changed. Please review your basket.")
        return redirect("cart")
    _notify_staff(
        f"Order updated: {order.order_number}",
        f"Customer {order.customer_name} added {len(lines)} basket item line(s) before factory confirmation.",
        reverse("factory_dashboard"),
        role=AccountProfile.StaffRole.ORDERS,
    )
    messages.success(request, f"Basket items were added to {order.order_number}. The factory has not confirmed it yet.")
    return redirect("order_detail", pk=order.pk)


@login_required(login_url="login")
def order_create(request, slug):
    # Backward-compatible URL: send customers through the account gate and the
    # dedicated product-options step instead of creating a one-product order.
    product = get_object_or_404(Product, slug=slug, is_active=True, is_available=True)
    options_url = reverse("product_customize", kwargs={"slug": product.slug})
    if not request.user.is_authenticated:
        messages.info(request, "Please sign in or create a customer account before adding products or placing an order.")
        return redirect(f"{reverse('login')}?{urlencode({'next': options_url})}")
    return redirect(options_url)


@login_required(login_url="login")
def order_edit(request, pk):
    """Let the order owner edit a request only while it is still new/awaiting staff review."""
    order = get_object_or_404(
        Order.objects.prefetch_related("items__product"), pk=pk, customer=request.user
    )
    if not order.can_customer_edit:
        messages.info(request, "This order can no longer be edited because the factory has reviewed or started processing it.")
        return redirect("order_detail", pk=order.pk)

    item = order.items.select_related("product", "product__category").first()
    if item is None:
        raise Http404("This order has no editable items.")
    if not item.product.is_active or not item.product.is_available:
        messages.warning(request, "The product is currently unavailable for new requests. Contact the factory about this order.")
        return redirect("order_detail", pk=order.pk)

    initial = {
        "customer_name": order.customer_name,
        "phone": order.phone,
        "alternative_phone": order.alternative_phone,
        "email": order.email,
        "address": order.address,
        "building_number": order.building_number,
        "floor_number": order.floor_number,
        "apartment_number": order.apartment_number,
        "governorate": order.governorate_id,
        "district": order.district_id,
        "delivery_area": order.delivery_area,
        "delivery_city": order.delivery_city,
        "delivery_instructions": order.delivery_instructions,
        "quantity": item.quantity,
        "requested_style": item.requested_style,
        "requested_color": item.requested_color,
        "requested_wood_type": item.requested_wood_type,
        "customization_notes": order.customer_notes or item.customization_notes,
        "payment_method": order.payment_method,
    }
    length = item.requested_length_cm
    width = item.requested_width_cm
    if length is None or width is None:
        import re
        match = re.search(r"(\d+(?:\.\d+)?)\s*[×xX]\s*(\d+(?:\.\d+)?)", item.requested_size or "")
        if match:
            from decimal import Decimal
            length = length or Decimal(match.group(1))
            width = width or Decimal(match.group(2))

    standard_label = (item.requested_size or "").removeprefix("Standard: ")
    size_options = item.product.standard_size_list
    if item.requested_size.startswith("Standard:") and standard_label in size_options:
        initial.update({"dimension_mode": "standard", "standard_size": standard_label})
    elif length is not None and width is not None:
        initial.update({"dimension_mode": "custom", "length_cm": length, "width_cm": width})
    else:
        # Older orders without measurements require the customer to choose a size before saving edits.
        initial.update({"dimension_mode": "standard", "standard_size": ""})

    if request.method == "POST":
        form = OrderCreateForm(request.POST, product=item.product, customer=request.user)
        if form.is_valid():
            data = form.cleaned_data
            try:
                with transaction.atomic():
                    locked_order = get_object_or_404(
                        Order.objects.select_for_update(), pk=order.pk, customer=request.user
                    )
                    if not locked_order.can_customer_edit:
                        messages.info(request, "The factory has started reviewing this order, so editing is now closed.")
                        return redirect("order_detail", pk=locked_order.pk)
                    locked_item = get_object_or_404(
                        OrderItem.objects.select_for_update(), order=locked_order, pk=item.pk
                    )
                    contact_delivery = _order_contact_and_delivery(data)
                    locked_order.customer_name = contact_delivery["customer_name"]
                    locked_order.phone = contact_delivery["phone"]
                    locked_order.alternative_phone = contact_delivery["alternative_phone"]
                    locked_order.email = contact_delivery["email"]
                    locked_order.address = contact_delivery["address"]
                    locked_order.building_number = contact_delivery["building_number"]
                    locked_order.floor_number = contact_delivery["floor_number"]
                    locked_order.apartment_number = contact_delivery["apartment_number"]
                    locked_order.governorate = contact_delivery.get("governorate")
                    locked_order.district = contact_delivery.get("district")
                    locked_order.delivery_area = contact_delivery["delivery_area"]
                    locked_order.delivery_city = contact_delivery["delivery_city"]
                    locked_order.delivery_instructions = contact_delivery["delivery_instructions"]
                    locked_order.customer_notes = data["customization_notes"]
                    locked_order.payment_method = data["payment_method"]
                    # Selecting a card method is not a settlement; both methods remain unpaid here.
                    locked_order.payment_status = Order.PaymentStatus.UNPAID
                    locked_order.save()
                    locked_item.quantity = data["quantity"]
                    locked_item.requested_style = data.get("requested_style", "")
                    locked_item.requested_color = data["requested_color"]
                    locked_item.requested_wood_type = data["requested_wood_type"]
                    locked_item.requested_size = data["requested_size"]
                    locked_item.requested_length_cm = data.get("length_cm")
                    locked_item.requested_width_cm = data.get("width_cm")
                    locked_item.customization_notes = data["customization_notes"]
                    locked_item.save()
                    _maybe_save_order_address(request.user, data, contact_delivery)
            except ValidationError as exc:
                detail = "; ".join(str(value) for value in getattr(exc, "messages", [str(exc)]))
                messages.error(request, detail or "The available stock changed. Review the quantity and try again.")
                return redirect("order_detail", pk=order.pk)
            messages.success(request, "Your order changes have been saved. The factory has not started processing it yet.")
            return redirect("order_detail", pk=order.pk)
    else:
        form = OrderCreateForm(product=item.product, customer=request.user, initial=initial)
    return render(request, "store/order_create.html", {
        "product": item.product, "form": form, "editing_order": order, "order_item": item,
        "saved_addresses_data": _saved_addresses_payload(request.user),
    })


@login_required(login_url="login")
def order_success(request, token):
    # The UUID is not authorization: the logged-in user must own this order too.
    order = get_object_or_404(
        Order.objects.prefetch_related("items__product"), public_token=token, customer=request.user
    )
    return render(request, "store/order_success.html", {"order": order, "ui_language": _ui_language(request)})


@login_required(login_url="login")
@require_POST
def simulate_visa_payment(request, token):
    """Legacy URL retained only to prevent old bookmarks from simulating card settlement."""
    raise Http404("Card payments require a connected payment provider.")


# Keyword groups let the catalogue search understand common English and Arabic wording.
CATEGORY_TERMS = {
    "bedroom": ("bedroom", "bed", "غرفة نوم", "غرفه نوم", "سرير", "اوضة نوم", "اوضه نوم"),
    "living": ("living", "sofa", "sofas", "couch", "انتريه", "انترية", "كنبة", "كنب", "صالون", "معيشة"),
    "dining": ("dining", "dining set", "سفرة", "طاولة طعام", "ترابيزة سفرة", "كراسي سفرة"),
    "wardrobe": ("wardrobe", "closet", "دولاب", "خزانة", "دولاب ملابس"),
    "table": ("table", "tables", "coffee table", "ترابيزة", "ترابيزه", "طاولة", "كرسي", "كراسي"),
}
STYLE_TERMS = {
    "modern": ("modern", "مودرن", "عصري", "حديث", "معاصر"),
    "classic": ("classic", "كلاسيك", "كلاسيكي", "ملكي", "مزخرف"),
    "minimal": ("minimal", "simple", "بسيط", "مينيمال", "هادئ"),
    "rustic": ("rustic", "country", "ريفي", "ريفية", "ستايل ريفي"),
}
COLOR_TERMS = {
    "beige": ("beige", "cream", "بيج", "كريمي", "كريمي", "سكري"),
    "white": ("white", "أبيض", "ابيض", "أوف وايت", "off white"),
    "brown": ("brown", "walnut", "بني", "جوز", "بندق"),
    "oak": ("oak", "natural", "بلوط", "خشب طبيعي", "لون خشب"),
    "grey": ("grey", "gray", "رمادي", "رصاصي"),
    "black": ("black", "أسود", "اسود", "أسود مطفي"),
    "green": ("green", "أخضر", "اخضر", "زيتي", "sage"),
}
MATERIAL_TERMS = {
    "natural_wood": ("natural wood", "solid wood", "wood veneer", "oak", "beech", "walnut", "pine", "teak", "mahogany", "خشب طبيعي", "زان", "بلوط", "جوز", "خشب زان"),
    "mdf": ("mdf", "engineered board", "خشب مصنع", "خشب مضغوط", "ام دي اف"),
    "plywood": ("plywood", "كونتر", "خشب معاكس"),
    "mixed": ("mixed", "mixed materials", "مختلط", "قماش وخشب"),
}
STOP_WORDS = {"i", "want", "need", "with", "and", "for", "the", "a", "an", "to", "in", "my", "of", "please", "عايز", "عايزة", "محتاج", "محتاجة", "يكون", "تكون", "من", "على", "في", "و", "ب", "اللي", "عندي", "لو", "ممكن", "عاوز"}


def _normalise(text):
    text = (text or "").casefold()
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    text = re.sub(r"[\u064b-\u065f\u0670]", "", text)
    return text


def _contains_any(text, terms):
    return any(_normalise(term) in _normalise(text) for term in terms)


def find_similar_products(description, budget=None, limit=5, preferences=None):
    """Rank existing factory catalogue products against text and optional structured choices."""
    preferences = preferences or {}
    products = Product.objects.filter(is_active=True, is_available=True).select_related("category")
    description_norm = _normalise(description)
    tokens = set(re.findall(r"[a-z0-9]+|[\u0600-\u06ff]+", description_norm)) - STOP_WORDS
    ranked = []
    for product in products:
        score = 0.0
        reasons = []
        category_name = product.category.name
        full_text = " ".join([
            product.name, product.description, category_name, product.available_colors, ", ".join(product.wood_list),
            product.style, product.wood_type, product.dimensions,
        ])
        text_norm = _normalise(full_text)
        product_tokens = set(re.findall(r"[a-z0-9]+|[\u0600-\u06ff]+", text_norm)) - STOP_WORDS
        overlap = tokens & product_tokens
        if overlap:
            score += min(len(overlap) * 1.2, 5)
            reasons.append("Some words match the product details")

        requested_category = preferences.get("category_id")
        if requested_category:
            if str(product.category_id) == str(requested_category):
                score += 6
                reasons.append("Matches the selected furniture type")
            else:
                score -= 1.5

        requested_style = preferences.get("style")
        if requested_style:
            if any(_normalise(requested_style) == _normalise(value) for value in product.style_list):
                score += 3.5
                reasons.append("Matches the preferred style")
            else:
                score -= 1

        requested_color = preferences.get("color")
        if requested_color:
            color_terms = COLOR_TERMS.get(requested_color, (requested_color,))
            if _contains_any(product.available_colors, color_terms) or _contains_any(product.name + " " + product.description, color_terms):
                score += 3
                reasons.append("A preferred color is available")
            else:
                score -= 0.75

        requested_wood = preferences.get("wood_type")
        if requested_wood:
            requested_terms = MATERIAL_TERMS.get(requested_wood, (requested_wood,))
            available_woods_text = " ".join(product.wood_list)
            if _contains_any(available_woods_text, requested_terms):
                score += 3.5
                reasons.append("Matches an available wood/material option")
            else:
                score -= 0.75

        # Natural-language clues still help when the customer types additional details.
        for key, terms in CATEGORY_TERMS.items():
            if _contains_any(description_norm, terms):
                product_category_text = _normalise(category_name + " " + product.name)
                if _contains_any(product_category_text, terms):
                    score += 2
                    reasons.append("Matches the requested furniture type")
                break
        for style_key, terms in STYLE_TERMS.items():
            if _contains_any(description_norm, terms):
                if any(_normalise(value) == _normalise(style_key) for value in product.style_list) and not requested_style:
                    score += 2
                    reasons.append("Matches the style in the description")
                break
        if not requested_color:
            for color_key, terms in COLOR_TERMS.items():
                if _contains_any(description_norm, terms):
                    if _contains_any(product.available_colors, terms):
                        score += 2
                        reasons.append("A requested color may be available")
                    break
        if not requested_wood:
            for material_key, terms in MATERIAL_TERMS.items():
                if _contains_any(description_norm, terms):
                    if _contains_any(" ".join(product.wood_list), terms):
                        score += 2
                        reasons.append("Matches an available material in the description")
                    break

        if budget is not None:
            if product.price <= budget:
                score += 3
                reasons.append("Within the selected maximum budget")
            else:
                score -= 2

        if score > 0:
            ranked.append({"product": product, "score": score, "reasons": list(dict.fromkeys(reasons))})

    ranked.sort(key=lambda result: (result["score"], -float(result["product"].price)), reverse=True)
    if ranked:
        return ranked[:limit]

    # When the customer only gives broad details (e.g. room dimensions), still show
    # a few real catalogue items, clearly labelled as general suggestions.
    fallback = products.order_by("category__name", "price")[:limit]
    return [{
        "product": product,
        "score": 0,
        "reasons": ["General catalogue suggestion; not an exact match"],
    } for product in fallback]


def _ui_language(request):
    """Resolve the visual language without translating or changing stored customer data."""
    language = (request.COOKIES.get("woodflow_language") or request.session.get("woodflow_language") or "en").lower()
    return "ar" if language.startswith("ar") else "en"


def _match_design_library_images(description, preferences=None, dimensions="", limit=12):
    """Rank real, active library photos using their stored metadata; never generate image assets."""
    preferences = preferences or {}
    wanted_category = str(preferences.get("category_id") or "").strip()
    wanted_type = _normalise_bot_text(preferences.get("category_label") or "")
    wanted_style = _normalise_bot_text(preferences.get("style") or "")
    wanted_color = _normalise_bot_text(preferences.get("color") or "")
    wanted_material = _normalise_bot_text(preferences.get("wood_type") or "")
    wanted_size = _normalise_bot_text(dimensions or preferences.get("dimensions") or "")
    wanted_text = _normalise_bot_text(" ".join([description or "", wanted_type, wanted_style, wanted_color, wanted_material, wanted_size]))
    ranked = []
    photos = DesignLibraryImage.objects.filter(is_active=True).exclude(Q(image="") & Q(image_url="")).select_related("category")
    for photo in photos:
        score = 0
        reasons = []
        if wanted_category and photo.category_id and str(photo.category_id) == wanted_category:
            score += 7; reasons.append("category")
        category_text = _normalise_bot_text(" ".join([photo.product_type, photo.category.name if photo.category else ""]))
        if wanted_type and category_text and (wanted_type in category_text or category_text in wanted_type):
            score += 5; reasons.append("type")
        style_text = _normalise_bot_text(photo.style)
        if wanted_style and style_text and (wanted_style in style_text or style_text in wanted_style):
            score += 4; reasons.append("style")
        colour_text = _normalise_bot_text(photo.color_tags)
        if wanted_color and colour_text and (wanted_color in colour_text or any(t and t in colour_text for t in wanted_color.split())):
            score += 3; reasons.append("colour")
        material_text = _normalise_bot_text(photo.material_tags)
        if wanted_material and material_text and (wanted_material in material_text or any(t and t in material_text for t in wanted_material.split())):
            score += 3; reasons.append("material")
        size_text = _normalise_bot_text(photo.size_tags)
        if wanted_size and size_text and any(t and t in size_text for t in wanted_size.replace("cm", " ").split()):
            score += 2; reasons.append("size")
        tags_text = _normalise_bot_text(" ".join([photo.tags, photo.title, photo.title_ar, photo.title_en, photo.description, photo.description_ar, photo.description_en]))
        terms = [term for term in wanted_text.split() if len(term) >= 3]
        tag_hits = sum(1 for term in set(terms) if term in tags_text)
        if tag_hits:
            score += min(tag_hits, 4)
            reasons.append("keywords")
        if score > 0:
            ranked.append({"image": photo, "score": score, "reasons": reasons})
    ranked.sort(key=lambda result: (-result["score"], not result["image"].is_featured, result["image"].sort_order, result["image"].title.lower()))
    return ranked[:limit]


def _collect_extra_design_answers(post_data, questions):
    answers, errors = {}, []
    for question in questions:
        field_name = f"extra_{question.field_key}"
        options = list(question.options.filter(is_active=True))
        if question.question_type == DesignQuestion.QuestionType.MULTIPLE:
            raw_values = [value.strip() for value in post_data.getlist(field_name) if value.strip()]
            allowed = {option.value: getattr(option, "display_label", option.label) for option in options}
            if question.is_required and not raw_values:
                errors.append(f"Answer the required question: {getattr(question, "display_question_text", question.question_text)}.")
                continue
            if any(value not in allowed for value in raw_values):
                errors.append(f"Choose valid options for: {getattr(question, "display_question_text", question.question_text)}.")
                continue
            if raw_values:
                answers[question.field_key] = {"question": getattr(question, "display_question_text", question.question_text), "answer": [allowed[value] for value in raw_values], "values": raw_values}
        elif question.question_type == DesignQuestion.QuestionType.SINGLE and options:
            raw = (post_data.get(field_name) or "").strip()
            allowed = {option.value: getattr(option, "display_label", option.label) for option in options}
            if question.is_required and not raw:
                errors.append(f"Answer the required question: {getattr(question, "display_question_text", question.question_text)}.")
                continue
            if raw and raw not in allowed:
                errors.append(f"Choose a valid option for: {getattr(question, "display_question_text", question.question_text)}.")
                continue
            if raw:
                answers[question.field_key] = {"question": getattr(question, "display_question_text", question.question_text), "answer": allowed[raw], "value": raw}
        else:
            raw = (post_data.get(field_name) or "").strip()
            if question.is_required and not raw:
                errors.append(f"Answer the required question: {getattr(question, "display_question_text", question.question_text)}.")
                continue
            if len(raw) > 1200:
                errors.append(f"Your answer to {getattr(question, 'display_question_text', question.question_text)} is too long.")
                continue
            if question.question_type == DesignQuestion.QuestionType.NUMBER and raw:
                try:
                    Decimal(raw)
                except Exception:
                    errors.append(f"Enter a valid number for: {getattr(question, "display_question_text", question.question_text)}.")
                    continue
            if raw:
                answers[question.field_key] = {"question": getattr(question, "display_question_text", question.question_text), "answer": raw}
    return answers, errors


def design_assistant(request):
    """Customer design studio: match preferences to real factory library photos."""
    language = _ui_language(request)
    initial = request.session.get("design_form_data", {})
    form = DesignIdeaForm(initial=initial)
    design_questions = list(DesignQuestion.objects.filter(is_active=True).prefetch_related("options"))
    for question in design_questions:
        question.display_question_text = question.display_question_for(language)
        question.display_help_text = question.display_help_for(language)
        for option in question.options.all():
            option.display_label = option.display_label_for(language)
    extra_questions = [question for question in design_questions if question.mapping == DesignQuestion.Mapping.CUSTOM]
    extra_answer_values = {}
    saved_extra_answers = initial.get("extra_answers", {})
    for question in extra_questions:
        key = question.field_key
        if request.method == "POST":
            values = request.POST.getlist(f"extra_{key}")
            current = values if question.question_type == DesignQuestion.QuestionType.MULTIPLE else (values[0] if values else "")
        else:
            saved = saved_extra_answers.get(key, {}) if isinstance(saved_extra_answers, dict) else {}
            current = saved.get("values", []) if question.question_type == DesignQuestion.QuestionType.MULTIPLE else saved.get("value", saved.get("answer", ""))
        question.current_value = current
        extra_answer_values[key] = current

    if request.method == "POST":
        action = request.POST.get("action", "search")
        if action == "submit_custom":
            if not request.user.is_authenticated:
                messages.info(request, "Sign in or create a customer account to send your custom design to the factory.")
                return redirect(f"{reverse('login')}?{urlencode({'next': reverse('design_assistant')})}")
            if request.user.is_staff:
                messages.error(request, "Factory staff accounts cannot submit customer design requests.")
                return redirect("factory_dashboard")
            request_id = request.session.get("last_design_request_id")
            design_request = get_object_or_404(DesignRequest, pk=request_id) if request_id else None
            if design_request is None:
                messages.warning(request, "Choose your preferences and review the suggested looks before sending a design request.")
                return redirect("design_assistant")
            if design_request.customer_id and design_request.customer_id != request.user.pk:
                raise Http404("This design belongs to another account.")
            existing_custom_request = CustomDesignOrder.objects.filter(
                customer=request.user, design_request=design_request
            ).first()
            if existing_custom_request:
                messages.info(request, "This design has already been sent to the factory. You can track its quote status in My custom designs.")
                return redirect("my_custom_designs")
            # New custom requests can select only a currently active, matched library photo.
            # Legacy generated/concept-image rows remain readable for historical requests,
            # but are never attached to new requests by a submitted ID or fallback.
            selected_image = None
            selected_library_image = None
            selected_library_image_id = request.POST.get("selected_library_image_id", "").strip()
            if selected_library_image_id:
                allowed_ids = request.session.get("design_library_match_ids", [])
                if str(selected_library_image_id) not in {str(value) for value in allowed_ids}:
                    raise Http404("This design is not one of the current library matches.")
                selected_library_image = get_object_or_404(DesignLibraryImage, pk=selected_library_image_id, is_active=True)
            if design_request.customer_id is None:
                design_request.customer = request.user
                design_request.save(update_fields=["customer"])
            custom_request = CustomDesignOrder.objects.create(
                customer=request.user,
                design_request=design_request,
                selected_image=selected_image,
                selected_library_image=selected_library_image,
                prompt=design_request.prompt,
                category_label=design_request.category_label,
                requested_style=design_request.requested_style,
                requested_color=design_request.requested_color,
                requested_wood_type=design_request.requested_wood_type,
                dimensions=design_request.dimensions,
                budget=design_request.budget,
                status=CustomDesignOrder.Status.SUBMITTED,
            )
            request.session["last_custom_design_order_id"] = custom_request.pk
            request.session.modified = True
            messages.success(request, "Your custom design request was sent. The factory will review feasibility and provide a quote before any production begins.")
            return redirect("my_custom_designs")
        elif action == "search":
            form = DesignIdeaForm(request.POST)
            if form.is_valid():
                extra_answers, extra_errors = _collect_extra_design_answers(request.POST, extra_questions)
                for error in extra_errors:
                    form.add_error(None, error)
                if not extra_errors:
                    data = form.cleaned_data
                    has_core_answer = any([
                        data.get("description"), data.get("furniture_type"), data.get("style"),
                        data.get("color"), data.get("wood_type"), form.budget_value() is not None,
                        data.get("dimensions"),
                    ])
                    if not has_core_answer and not extra_answers:
                        form.add_error(None, "Choose at least one preference, answer an additional question, or describe your idea.")
                        extra_errors.append("no-preferences")
                if not extra_errors:
                    data = form.cleaned_data
                    description = form.build_request_summary()
                    for answer in extra_answers.values():
                        value = answer.get("answer")
                        if isinstance(value, list):
                            value = ", ".join(value)
                        description += f"\n{answer['question']}: {value}"
                    description = description[:1800]
                    budget = form.budget_value()
                    category = data.get("furniture_type")
                    preferences = {
                        "category_id": category.pk if category else "",
                        "category_label": category.name if category else "",
                        "style": data.get("style", ""),
                        "color": data.get("color", ""),
                        "wood_type": data.get("wood_type", ""),
                    }
                    matches = find_similar_products(description, budget, preferences=preferences)
                    session_data = {
                        "description": data.get("description", ""),
                        "furniture_type": str(category.pk) if category else "",
                        "style": data.get("style", ""),
                        "color": data.get("color", ""),
                        "wood_type": data.get("wood_type", ""),
                        "budget_range": data.get("budget_range", ""),
                        "custom_budget": str(data.get("custom_budget")) if data.get("custom_budget") else "",
                        "dimension_mode": data.get("dimension_mode", ""),
                        "dimensions": data.get("dimensions", ""),
                        "standard_size": data.get("standard_size", ""),
                        "length_cm": str(data.get("length_cm")) if data.get("length_cm") is not None else "",
                        "width_cm": str(data.get("width_cm")) if data.get("width_cm") is not None else "",
                        "extra_answers": extra_answers,
                    }
                    request.session["design_form_data"] = session_data
                    request.session["design_idea"] = description
                    request.session["design_budget"] = str(budget) if budget is not None else ""
                    request.session["design_preferences"] = preferences
                    request.session["design_match_ids"] = [result["product"].pk for result in matches if result.get("score", 0) > 0]
                    local_matches = _match_design_library_images(description, preferences, data.get("dimensions") or data.get("standard_size"))
                    request.session["design_library_match_ids"] = [result["image"].pk for result in local_matches]
                    design_request = DesignRequest.objects.create(
                        customer=request.user if request.user.is_authenticated and not request.user.is_staff else None,
                        prompt=description,
                        budget=budget,
                        category_label=preferences.get("category_label", ""),
                        requested_style=preferences.get("style", ""),
                        requested_color=preferences.get("color", ""),
                        requested_wood_type=preferences.get("wood_type", ""),
                        dimensions=data.get("dimensions") or data.get("standard_size") or "",
                        answers=session_data.get("extra_answers", {}),
                        generation_prompt="",  # No image-generation provider is called or configured.
                        status=DesignRequest.Status.LIBRARY_MATCHED if local_matches else DesignRequest.Status.NO_LIBRARY_MATCH,
                    )
                    design_request.matched_products.set([result["product"] for result in matches if result.get("score", 0) > 0])
                    request.session["last_design_request_id"] = design_request.pk
                    request.session.modified = True
                    exact_match_count = sum(1 for result in matches if result.get("score", 0) > 0)
                    if local_matches:
                        messages.success(request, f"Found {len(local_matches)} looks that match your preferences. Review them before sending a custom request.")
                    else:
                        messages.info(request, "No close visual match is available yet. Your preferences were saved; you can still contact the factory for a custom review.")
                    if exact_match_count:
                        messages.info(request, f"Also found {exact_match_count} matching products in the factory catalogue.")
                    return redirect("design_assistant")
        # The old generate action is intentionally unsupported: WoodFlow uses the local design library only.
        elif action == "generate":
            messages.info(request, "Choose your preferences to explore matching catalogue products and style ideas.")
            return redirect("design_assistant")

    description = request.session.get("design_idea", "")
    budget_raw = request.session.get("design_budget", "")
    budget = Decimal(budget_raw) if budget_raw else None
    preferences = request.session.get("design_preferences", {})
    recommendations = find_similar_products(description, budget, preferences=preferences) if description else []
    has_exact_matches = any(result.get("score", 0) > 0 for result in recommendations)
    design_request = None
    library_matches = []
    already_submitted = False
    request_id = request.session.get("last_design_request_id")
    if request_id:
        design_request = DesignRequest.objects.filter(pk=request_id).first()
        if design_request and design_request.customer_id and (
            not request.user.is_authenticated or design_request.customer_id != request.user.pk
        ):
            design_request = None
        if design_request:
            match_ids = request.session.get("design_library_match_ids", [])
            rank = {str(pk): index for index, pk in enumerate(match_ids)}
            images_by_id = {str(image.pk): image for image in DesignLibraryImage.objects.filter(pk__in=match_ids, is_active=True).select_related("category")}
            for image_id in match_ids:
                image = images_by_id.get(str(image_id))
                if image:
                    image.display_title = image.display_title_for(language)
                    image.display_description = image.display_description_for(language)
                    library_matches.append(image)
            if request.user.is_authenticated and not request.user.is_staff:
                already_submitted = CustomDesignOrder.objects.filter(
                    customer=request.user, design_request=design_request
                ).exists()
    context = {
        "form": form,
        "recommendations": recommendations,
        "has_exact_matches": has_exact_matches,
        "catalogue_has_products": Product.objects.filter(is_active=True, is_available=True).exists(),
        "submitted": bool(description),
        "design_request": design_request,
        "library_matches": library_matches,
        "custom_request_already_submitted": already_submitted,
        "design_description": description,
        "ui_language": language,
        "size_options_by_category": form.size_options_by_category,
        "extra_questions": extra_questions,
        "design_questions": design_questions,
        "extra_answer_values": extra_answer_values,
    }
    return render(request, "store/design_assistant.html", context)


@login_required(login_url="login")
def my_custom_designs(request):
    """Private list of custom concept requests and the factory's quote responses."""
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))
    if request.method == "POST":
        request_id = request.POST.get("request_id")
        action = request.POST.get("action", "")
        custom_request = get_object_or_404(CustomDesignOrder, pk=request_id, customer=request.user)
        if custom_request.status != CustomDesignOrder.Status.QUOTED or custom_request.quoted_price is None:
            messages.error(request, "This request does not have a factory quote ready to respond to yet.")
            return redirect("my_custom_designs")
        if action == "accept_quote":
            custom_request.status = CustomDesignOrder.Status.ACCEPTED
            custom_request.save(update_fields=["status", "updated_at"])
            messages.success(request, "You accepted the factory quote. The factory can now coordinate the next step with you.")
        elif action == "decline_quote":
            custom_request.status = CustomDesignOrder.Status.DECLINED
            custom_request.save(update_fields=["status", "updated_at"])
            messages.info(request, "You declined the quote. The request remains in your history.")
        else:
            raise Http404("Unknown quote action")
        return redirect("my_custom_designs")

    custom_requests = CustomDesignOrder.objects.filter(customer=request.user).select_related(
        "design_request", "selected_image"
    ).order_by("-created_at")
    return render(request, "store/my_custom_designs.html", {"custom_requests": custom_requests})


@user_passes_test(lambda user: user.is_staff and user.is_active, login_url="/staff/login/")
def factory_dashboard(request):
    # Keep employees inside the one workspace assigned to their account.
    return redirect(_default_account_destination(request.user))


# ---------------------------------------------------------------------------
# Location lists, design inspiration gallery, notifications and customer support
# ---------------------------------------------------------------------------

@require_GET
def location_districts(request):
    """Return all top-level administrative areas, even when the factory does not deliver there."""
    governorate_id = request.GET.get("governorate_id", "").strip()
    if not governorate_id.isdigit():
        return JsonResponse({"results": []})
    districts = District.objects.filter(
        governorate_id=int(governorate_id), governorate__is_active=True,
        is_active=True, admin_level=District.AdminLevel.DISTRICT,
    ).select_related("parent").order_by("sort_order", "name_ar")
    language = _ui_language(request)
    return JsonResponse({"results": [
        {
            "id": item.pk, "name_ar": item.name_ar, "name_en": item.name_en,
            "admin_level": item.admin_level, "parent_id": item.parent_id,
            "parent_name_ar": item.parent.name_ar if item.parent_id else "",
            "parent_name_en": item.parent.name_en if item.parent_id else "",
            "display_name": (item.name_ar if language == "ar" else item.name_en),
            "is_deliverable": item.is_deliverable,
            "delivery_fee": str(item.delivery_fee) if item.delivery_fee is not None else None,
        } for item in districts
    ]})


def design_library(request):
    """Customer-facing inspiration gallery of real uploaded or approved remote photos."""
    language = _ui_language(request)
    images = DesignLibraryImage.objects.filter(is_active=True).exclude(Q(image="") & Q(image_url="")).select_related("category")
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "").strip()
    if query:
        images = images.filter(
            Q(title__icontains=query) | Q(title_en__icontains=query) | Q(title_ar__icontains=query)
            | Q(description__icontains=query) | Q(description_en__icontains=query) | Q(description_ar__icontains=query)
            | Q(tags__icontains=query) | Q(style__icontains=query) | Q(color_tags__icontains=query)
            | Q(material_tags__icontains=query) | Q(product_type__icontains=query)
        )
    if category_id.isdigit():
        images = images.filter(category_id=int(category_id))
    images = list(images)
    for item in images:
        item.display_title = item.display_title_for(language)
        item.display_description = item.display_description_for(language)
        item.display_image_url = item.display_image
    return render(request, "store/design_library.html", {
        "images": images, "categories": Category.objects.order_by("name"),
        "query": query, "active_category": category_id, "ui_language": language,
    })


def _notify_user(user, title, message, url="", kind="info"):
    if user and getattr(user, "is_active", True):
        return SiteNotification.objects.create(user=user, title=title, message=message, url=url, kind=kind)
    return None


def _notify_staff(title, message, url, *, managers_only=False, role=None):
    users = get_user_model().objects.filter(is_active=True, is_staff=True)
    if managers_only:
        users = users.filter(is_superuser=True)
    elif role:
        users = users.filter(Q(is_superuser=True) | Q(woodflow_profile__staff_role=role)).distinct()
    for user in users.iterator():
        _notify_user(user, title, message, url, "support")


def _is_staff_user(user):
    return bool(user and user.is_authenticated and user.is_staff and user.is_active)


def _is_manager_user(user):
    return bool(user and user.is_authenticated and user.is_superuser and user.is_active)


def _require_staff(request):
    if not _is_staff_user(request.user):
        raise PermissionDenied("Staff access is required.")


def _require_support_access(request):
    if not _has_staff_role(request.user, AccountProfile.StaffRole.SUPPORT):
        raise PermissionDenied("Customer support employee access is required.")


def _require_order_access(request):
    if not _has_staff_role(request.user, AccountProfile.StaffRole.ORDERS):
        raise PermissionDenied("Order operations employee access is required.")


def _require_catalogue_access(request):
    if not _has_staff_role(request.user, AccountProfile.StaffRole.CATALOGUE):
        raise PermissionDenied("Product catalogue employee access is required.")


def _ticket_visible_to_staff(user, ticket):
    if _is_manager_user(user):
        return True
    if not _has_staff_role(user, AccountProfile.StaffRole.SUPPORT):
        return False
    # Once escalated, the case belongs to the manager until it is explicitly returned.
    if ticket.status in {SupportTicket.Status.ESCALATED, SupportTicket.Status.MANAGER_REVIEW}:
        return False
    return ticket.assigned_to_id is None or ticket.assigned_to_id == user.pk


def _record_ticket_event(ticket, actor, event_type, description="", old_status="", new_status=""):
    return SupportEvent.objects.create(
        ticket=ticket, actor=actor if getattr(actor, "is_authenticated", False) else None,
        event_type=event_type, description=description, old_status=old_status, new_status=new_status,
    )


def _ticket_status_customer_message(status):
    return {
        SupportTicket.Status.NEW: "تم تسجيل طلب الدعم وجارٍ مراجعته.",
        SupportTicket.Status.ASSIGNED: "تم استلام طلب الدعم بواسطة فريق المصنع.",
        SupportTicket.Status.IN_PROGRESS: "فريق الدعم يعمل حاليًا على طلبك.",
        SupportTicket.Status.WAITING_CUSTOMER: "فريق الدعم يحتاج ردًا أو معلومات إضافية منك.",
        SupportTicket.Status.ESCALATED: "تم تصعيد طلبك للمراجعة الإدارية.",
        SupportTicket.Status.MANAGER_REVIEW: "المدير يراجع طلب الدعم الخاص بك.",
        SupportTicket.Status.RESOLVED: "تم حل طلب الدعم. شكرًا لتواصلك مع WoodFlow.",
        SupportTicket.Status.CLOSED: "تم إغلاق طلب الدعم.",
    }.get(status, "تم تحديث حالة طلب الدعم.")


def _bot_message(language, english, arabic):
    return arabic if language == "ar" else english


def support_create_ticket(request):
    """Create a persistent support ticket from the chatbot support form."""
    language = _ui_language(request)
    if request.method != "POST":
        return JsonResponse({"ok": False, "message": _bot_message(language, "Use the support form to submit a request.", "استخدم نموذج الدعم لإرسال الطلب.")}, status=405)
    if _is_staff_user(request.user):
        return JsonResponse({"ok": False, "message": _bot_message(language, "Please use the internal support queue for staff accounts.", "استخدم لوحة الدعم الداخلية لحسابات الموظفين.")}, status=403)

    def val(name):
        return (request.POST.get(name) or "").strip()

    name = val("customer_name")
    phone = val("phone")
    email = val("email")
    subject = val("subject") or val("ticket_type") or "طلب تواصل من الشات بوت"
    description = val("description")
    ticket_type = val("ticket_type") or SupportTicket.TicketType.GENERAL
    order_reference = val("order_reference").upper()
    if not name or not phone or not description:
        return JsonResponse({"ok": False, "message": _bot_message(language, "Enter your name, mobile number and issue details so we can register the request.", "اكتب الاسم ورقم الموبايل وتفاصيل المشكلة علشان نسجل طلبك.")}, status=400)
    if ticket_type not in SupportTicket.TicketType.values:
        ticket_type = SupportTicket.TicketType.OTHER

    customer = request.user if request.user.is_authenticated else None
    order = None
    if customer and order_reference:
        # Link the ticket only to an order owned by the signed-in customer. Never confirm if a code belongs elsewhere.
        order = Order.objects.filter(customer=customer, order_number__iexact=order_reference).first()

    ticket = SupportTicket.objects.create(
        customer=customer, customer_name=name, phone=phone, email=email,
        order=order, order_reference=order_reference, ticket_type=ticket_type,
        subject=subject[:200], description=description,
    )
    _record_ticket_event(ticket, customer, "created", "Created via customer chatbot", "", ticket.status)
    _notify_staff(
        "طلب دعم جديد", f"طلب {ticket.ticket_number} من {ticket.customer_name} يحتاج مراجعة.",
        reverse("support_queue"),
        role=AccountProfile.StaffRole.SUPPORT,
    )
    receipt = _bot_message(
        language,
        f"Your request was saved successfully. Reference number: {ticket.ticket_number}. The factory team will review it and follow up.",
        f"تم تسجيل طلبك بنجاح. الرقم المرجعي هو {ticket.ticket_number}. فريق المصنع هيراجع الطلب ويتواصل معاك.",
    )
    return JsonResponse({"ok": True, "ticket_number": ticket.ticket_number, "message": receipt})


def _normalise_bot_text(value):
    value = (value or "").lower().strip()
    value = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", value)
    value = value.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه"}))
    return re.sub(r"[^\w\s-]", " ", value).strip()


def _order_status_for_customer(order, language="ar"):
    labels = {
        Order.Status.PENDING: ("Your order has been received and is waiting for factory confirmation.", "تم استلام طلبك وهو في انتظار تأكيد المصنع."),
        Order.Status.CONFIRMED: ("The factory confirmed your order and it is in the production workflow.", "المصنع أكد طلبك وبدأ إدخاله في دورة التصنيع."),
        Order.Status.DELIVERED: ("Your order has been marked as delivered.", "تم تسجيل تسليم طلبك."),
        Order.Status.CANCELLED: ("Your order has been cancelled.", "تم إلغاء طلبك."),
    }
    result = labels.get(order.status, labels[Order.Status.PENDING])[0 if language == "en" else 1]
    if order.estimated_delivery:
        delivery_line = (f"Confirmed delivery date: {order.estimated_delivery:%d %b %Y}." if language == "en" else f"موعد التوصيل المحدد من المصنع: {order.estimated_delivery:%d/%m/%Y}.")
    elif order.status == Order.Status.PENDING:
        delivery_line = ("Expected delivery is within 10 days from order submission. The factory will send the exact date when it confirms the order." if language == "en" else "التوصيل المتوقع خلال 10 أيام من إرسال الطلب. المصنع هيحدد لك اليوم بالضبط ويبعتلك الموعد لما يؤكد الطلب.")
    else:
        delivery_line = ("The factory will update the delivery date if it has not been set yet." if language == "en" else "المصنع هيحدث موعد التوصيل المحدد لو لسه ما اتسجلش.")
    result = f"{result} {delivery_line}"
    payment_labels = {
        Order.PaymentStatus.UNPAID: ("Payment status: no completed payment is recorded yet.", "حالة الدفع: لم يتم تسجيل تحصيل مكتمل حتى الآن."),
        Order.PaymentStatus.PAID: ("Payment status: payment has been recorded by the factory.", "حالة الدفع: المصنع سجل التحصيل."),
    }
    payment_line = payment_labels.get(order.payment_status, payment_labels[Order.PaymentStatus.UNPAID])[0 if language == "en" else 1]
    return f"{result} {payment_line}"


def _partial_term_hit(left, right, minimum=3):
    left, right = _normalise_bot_text(left), _normalise_bot_text(right)
    if not left or not right:
        return False
    if left == right:
        return True
    if min(len(left), len(right)) >= minimum and (left in right or right in left):
        return True
    if min(len(left), len(right)) >= 4 and SequenceMatcher(None, left, right).ratio() >= 0.78:
        return True
    return False


def _match_delivery_area(message_normalised):
    """Match a full or partially typed Egyptian district/area name without trusting guesses."""
    ignored = {"في", "من", "الى", "عندكم", "بتوصل", "بتوصلوا", "توصيل", "شحن", "منطقه", "منطقة", "محافظه", "محافظة", "مركز", "قسم", "حي", "مدينه", "مدينة", "هل", "يوجد", "فيه", "عند", "the", "delivery", "shipping", "deliver", "ship", "to", "in", "do", "you", "cover", "area", "district"}
    query_tokens = [t for t in message_normalised.split() if len(t) >= 3 and t not in ignored]
    if not query_tokens:
        return None
    best, best_score = None, 0
    areas = District.objects.filter(is_active=True, admin_level=District.AdminLevel.DISTRICT).select_related("governorate")
    for area in areas.iterator():
        names = [area.name_ar, area.name_en, area.governorate.name_ar, area.governorate.name_en]
        score = 0
        for name in names[:2]:
            normal = _normalise_bot_text(name)
            if len(normal) >= 3 and normal in message_normalised:
                score = max(score, 100 + min(len(normal), 25))
            for name_token in normal.split():
                if len(name_token) < 3:
                    continue
                for query_token in query_tokens:
                    if query_token == name_token:
                        score = max(score, 75 + min(len(query_token), 12))
                    elif min(len(query_token), len(name_token)) >= 3 and (query_token in name_token or name_token in query_token):
                        score = max(score, 55 + min(len(query_token), 12))
                    elif min(len(query_token), len(name_token)) >= 4 and SequenceMatcher(None, query_token, name_token).ratio() >= 0.80:
                        score = max(score, 45 + int(SequenceMatcher(None, query_token, name_token).ratio() * 10))
        if score > best_score:
            best, best_score = area, score
    return best if best_score >= 55 else None


@require_POST
def chatbot_message(request):
    """FAQ-first, data-aware customer chatbot. It deliberately does not invent answers."""
    language = _ui_language(request)
    message_text = (request.POST.get("message") or "").strip()
    if not message_text and request.body:
        try:
            payload = json.loads(request.body.decode("utf-8"))
            message_text = (payload.get("message") or "").strip()
        except (ValueError, UnicodeDecodeError, AttributeError):
            message_text = ""
    if not message_text:
        return JsonResponse({"ok": False, "message": _bot_message(language, "Type your question first.", "اكتب سؤالك الأول.")}, status=400)
    normalised = _normalise_bot_text(message_text)
    tracking_intent = any(term in normalised for term in [
        "tracking", "track", "order status", "order tracking", "where is my order", "my order status",
        "وصل لفين", "حاله الاوردر", "حاله الطلب", "متابعه الاوردر", "متابعه الطلب", "رقم الاوردر",
        "كود الاوردر", "اوردر بتاعي", "الطلب بتاعي", "تتبع الاوردر", "تتبع الطلب",
    ])
    match = re.search(r"\bWF-\d{6}-[A-Z0-9]{4,8}\b", message_text, flags=re.I)
    order_related = tracking_intent or bool(match)
    if order_related or match:
        order_code = match.group(0).upper() if match else ""
        if not order_code:
            message = _bot_message(language, "Enter the order code shown in your confirmation so I can check the recorded status.", "اكتب كود الأوردر الموجود في تأكيد الطلب علشان أراجع حالته الفعلية.")
            if not request.user.is_authenticated:
                message += _bot_message(language, " Sign in to the customer account that owns the order to protect its privacy.", " لازم تسجل دخول بحساب العميل الأول لحماية بيانات طلبك.")
            return JsonResponse({"ok": True, "message": message, "needs_order_code": True})
        if not request.user.is_authenticated or request.user.is_staff:
            return JsonResponse({"ok": True, "message": _bot_message(language, "To protect order privacy, sign in to the customer account linked to the order, then send the code again.", "علشان أحافظ على خصوصية الطلبات، سجّل دخولك بحساب العميل المرتبط بالأوردر وبعدها ابعت كود الأوردر مرة تانية.")})
        order = Order.objects.filter(order_number__iexact=order_code, customer=request.user).select_related("governorate", "district").first()
        if not order:
            return JsonResponse({"ok": True, "message": _bot_message(language, "I could not find that order code in your account. Check the code or contact support if you need help.", "مش لاقي أوردر بالكود ده داخل حسابك. راجع الكود أو افتح طلب دعم لو محتاج مساعدة.")})
        prefix = (f"Order {order.order_number}: " if language == "en" else f"الأوردر {order.order_number}: ")
        return JsonResponse({"ok": True, "message": prefix + _order_status_for_customer(order, language), "order_number": order.order_number})

    delivery_terms = {"shipping", "delivery", "ship", "deliver", "transport", "شحن", "توصيل", "الشحن", "التوصيل", "يوصل", "وصل", "بنوصّل", "بنوصل"}
    area_match = _match_delivery_area(normalised)
    if area_match:
        area_name = area_match.name_en if language == "en" else area_match.name_ar
        gov_name = area_match.governorate.name_en if language == "en" else area_match.governorate.name_ar
        if area_match.is_deliverable:
            fee_line = (f" The delivery fee recorded for this area is EGP {area_match.delivery_fee}." if language == "en" and area_match.delivery_fee is not None else (f" رسوم التوصيل المسجلة للمنطقة دي {area_match.delivery_fee} جنيه." if language == "ar" and area_match.delivery_fee is not None else (" The factory has not entered a delivery fee for this area yet." if language == "en" else " المصنع لسه ما سجلش رسوم التوصيل للمنطقة دي.")))
            answer = (f"Yes, WoodFlow currently delivers to {area_name}, {gov_name}. Expected delivery is within 10 days; the factory will confirm the exact date when it accepts your order." if language == "en" else f"أيوه، وود فلو بيوصل حاليًا لـ {area_name} في محافظة {gov_name}. التوصيل المتوقع خلال 10 أيام، والمصنع هيحدد اليوم بالضبط لما يؤكد طلبك.") + fee_line
        else:
            answer = (f"{area_name}, {gov_name} is currently outside WoodFlow delivery coverage. Please choose another area or contact the factory." if language == "en" else f"منطقة {area_name} في محافظة {gov_name} خارج نطاق توصيل وود فلو حاليًا. اختار منطقة تانية أو تواصل مع المصنع.")
        return JsonResponse({"ok": True, "message": answer, "area_id": area_match.pk, "is_deliverable": area_match.is_deliverable})

    # If the customer typed only a governorate, ask for its city / markaz instead of guessing.
    governorate_match = None
    query_tokens = [token for token in normalised.split() if len(token) >= 3]
    for governorate in Governorate.objects.filter(is_active=True):
        governorate_names = [governorate.name_ar, governorate.name_en]
        if any(
            _partial_term_hit(token, _normalise_bot_text(name), minimum=3)
            for token in query_tokens for name in governorate_names if name
        ):
            governorate_match = governorate
            break
    if governorate_match and not area_match:
        gov_label = governorate_match.name_en if language == "en" else governorate_match.name_ar
        prompt = (
            f"I have the governorate {gov_label}. Please type the city, district or markaz so I can check delivery coverage accurately."
            if language == "en" else
            f"تمام، عندي محافظة {gov_label}. اكتب اسم المدينة أو المركز أو المنطقة داخل المحافظة علشان أراجع التغطية بدقة."
        )
        return JsonResponse({"ok": True, "message": prompt, "needs_delivery_area": True, "governorate_id": governorate_match.pk})

    # A generic shipping question should prompt for the exact area before stating coverage.
    if any(_partial_term_hit(token, term) for token in normalised.split() for term in delivery_terms):
        generic_shipping = ("Tell me the governorate and city/area name so I can check whether WoodFlow delivers there." if language == "en" else "اكتبلي اسم المحافظة والمنطقة أو المركز، وأنا أقولك وود فلو بيوصل هناك ولا خارج نطاق التوصيل.")
    else:
        generic_shipping = None

    best = None
    best_score = 0
    synonym_groups = [
        {"shipping", "delivery", "ship", "deliver", "transport", "شحن", "توصيل", "الشحن", "التوصيل", "يوصل", "وصل"},
        {"price", "cost", "fees", "سعر", "اسعار", "تكلفة", "التكلفه", "فلوس"},
        {"payment", "visa", "card", "cash", "دفع", "فيزا", "كاش", "بطاقه", "البطاقة"},
        {"return", "refund", "exchange", "استرجاع", "استبدال", "ارجاع", "ترجيع"},
        {"warranty", "guarantee", "ضمان", "مضمون"},
        {"address", "location", "منطقة", "عنوان", "محافظه", "محافظة", "حي"},
    ]
    message_tokens = set(normalised.split())
    expanded_tokens = set(message_tokens)
    for group in synonym_groups:
        if message_tokens & group:
            expanded_tokens.update(group)
    for faq in FAQEntry.objects.filter(is_active=True):
        candidates = [faq.question, faq.question_en, faq.question_ar, *[part.strip() for part in faq.keywords.split(",") if part.strip()]]
        score = 0
        for term in candidates:
            term_normal = _normalise_bot_text(term)
            if len(term_normal) < 2:
                continue
            if term_normal in normalised:
                score = max(score, 30 + len(term_normal))
                continue
            term_tokens = set(term_normal.split())
            overlap = term_tokens & expanded_tokens
            if overlap:
                score = max(score, 8 * len(overlap) + len(" ".join(overlap)))
            else:
                partial_hits = [(a, b) for a in term_tokens for b in expanded_tokens if _partial_term_hit(a, b, minimum=3)]
                if partial_hits:
                    score = max(score, 12 + 6 * len(partial_hits))
        if score and (score, faq.priority) > (best_score, getattr(best, "priority", -1)):
            best, best_score = faq, score
    if best:
        return JsonResponse({
            "ok": True, "message": best.display_answer_for(language),
            "faq_question": best.display_question_for(language), "faq_id": best.pk,
        })
    if generic_shipping:
        return JsonResponse({"ok": True, "message": generic_shipping, "needs_delivery_area": True})
    fallback = ("I could not verify a reliable answer from the information currently recorded. I can help you contact the factory team." if language == "en" else "مش قادر أتأكد من إجابة موثوقة من المعلومات المسجلة عندي. أقدر أساعدك تسجل طلب تواصل مع فريق المصنع.")
    return JsonResponse({"ok": True, "message": fallback, "offer_support": True})


@login_required(login_url="login")
def my_support_tickets(request):
    if request.user.is_staff:
        return redirect(_default_account_destination(request.user))
    tickets = SupportTicket.objects.filter(customer=request.user).select_related("order").prefetch_related("events")
    return render(request, "store/my_support_tickets.html", {"tickets": tickets})


@login_required(login_url="login")
def support_queue(request):
    _require_support_access(request)
    tickets = SupportTicket.objects.select_related("customer", "assigned_to", "order")
    if not _is_manager_user(request.user):
        tickets = tickets.filter(Q(assigned_to=request.user) | Q(assigned_to__isnull=True)).exclude(
            status__in=[SupportTicket.Status.ESCALATED, SupportTicket.Status.MANAGER_REVIEW]
        )
    tickets = tickets.exclude(status__in=[SupportTicket.Status.CLOSED, SupportTicket.Status.RESOLVED])
    return render(request, "store/support_queue.html", {"tickets": tickets, "is_manager": _is_manager_user(request.user)})


@login_required(login_url="login")
def support_ticket_detail(request, pk):
    _require_support_access(request)
    ticket = get_object_or_404(SupportTicket.objects.select_related("customer", "assigned_to", "order", "escalated_by").prefetch_related("notes", "events"), pk=pk)
    if not _ticket_visible_to_staff(request.user, ticket):
        raise PermissionDenied("This ticket is assigned to another employee.")
    manager = _is_manager_user(request.user)
    allowed_statuses = SupportTicket.Status.choices if manager else [
        choice for choice in SupportTicket.Status.choices
        if choice[0] not in {SupportTicket.Status.ESCALATED, SupportTicket.Status.MANAGER_REVIEW, SupportTicket.Status.CLOSED}
    ]
    return render(request, "store/support_ticket_detail.html", {
        "ticket": ticket, "is_manager": manager,
        "can_return_to_staff": manager and ticket.status in {SupportTicket.Status.ESCALATED, SupportTicket.Status.MANAGER_REVIEW},
        "staff_users": get_user_model().objects.filter(
            is_active=True, is_staff=True, is_superuser=False,
            woodflow_profile__staff_role=AccountProfile.StaffRole.SUPPORT,
        ).order_by("username"),
        "status_choices": allowed_statuses,
    })


@login_required(login_url="login")
@require_POST
def support_claim_ticket(request, pk):
    _require_support_access(request)
    ticket = get_object_or_404(SupportTicket, pk=pk)
    if not _is_manager_user(request.user) and ticket.assigned_to_id not in (None, request.user.pk):
        raise PermissionDenied("This ticket is already assigned to another employee.")
    if ticket.status in {SupportTicket.Status.CLOSED, SupportTicket.Status.RESOLVED}:
        messages.info(request, "الطلب ده مقفول بالفعل.")
    elif ticket.status in {SupportTicket.Status.ESCALATED, SupportTicket.Status.MANAGER_REVIEW} and not _is_manager_user(request.user):
        messages.error(request, "الطلب متصعّد للمدير حاليًا، ومش متاح استلامه من الاستاف قبل ما المدير يرجعه.")
    else:
        old_status = ticket.status
        ticket.assigned_to = request.user
        if ticket.status == SupportTicket.Status.NEW:
            ticket.status = SupportTicket.Status.ASSIGNED
        ticket.save(update_fields=["assigned_to", "status", "updated_at"])
        _record_ticket_event(ticket, request.user, "claimed", "Ticket claimed by staff", old_status, ticket.status)
        messages.success(request, "تم استلام طلب الدعم وتعيينك مسؤولًا عنه.")
    return redirect("support_ticket_detail", pk=ticket.pk)


@login_required(login_url="login")
@require_POST
def support_update_ticket(request, pk):
    _require_support_access(request)
    ticket = get_object_or_404(SupportTicket, pk=pk)
    if not _ticket_visible_to_staff(request.user, ticket):
        raise PermissionDenied("This ticket is assigned to another employee.")
    manager = _is_manager_user(request.user)
    if not manager and ticket.assigned_to_id != request.user.pk:
        messages.error(request, "استلم الطلب الأول قبل ما تعدل حالته.")
        return redirect("support_ticket_detail", pk=ticket.pk)
    new_status = request.POST.get("status", ticket.status)
    valid_statuses = {value for value, _label in SupportTicket.Status.choices}
    if new_status not in valid_statuses or (not manager and new_status in {SupportTicket.Status.ESCALATED, SupportTicket.Status.MANAGER_REVIEW, SupportTicket.Status.CLOSED}):
        raise PermissionDenied("This status change is not allowed for your role.")
    old_status = ticket.status
    note_text = (request.POST.get("internal_note") or "").strip()
    if manager and "assigned_to" in request.POST:
        assigned_id = request.POST.get("assigned_to") or None
        if assigned_id is None:
            ticket.assigned_to = None
        else:
            ticket.assigned_to = get_object_or_404(
                get_user_model(), pk=assigned_id, is_staff=True, is_active=True, is_superuser=False,
                woodflow_profile__staff_role=AccountProfile.StaffRole.SUPPORT,
            )
    ticket.status = new_status
    if new_status == SupportTicket.Status.RESOLVED and ticket.resolved_at is None:
        ticket.resolved_at = timezone.now()
    ticket.save()
    if note_text:
        SupportNote.objects.create(ticket=ticket, author=request.user, body=note_text, is_internal=True)
    if old_status != ticket.status:
        _record_ticket_event(ticket, request.user, "status_changed", "Ticket status updated", old_status, ticket.status)
        if ticket.customer:
            _notify_user(ticket.customer, "تحديث طلب الدعم", f"{ticket.ticket_number}: {_ticket_status_customer_message(ticket.status)}", reverse("my_support_tickets"), "support")
    elif note_text:
        _record_ticket_event(ticket, request.user, "internal_note", "An internal note was added")
    messages.success(request, "تم تحديث طلب الدعم.")
    return redirect("support_ticket_detail", pk=ticket.pk)


@login_required(login_url="login")
@require_POST
def support_escalate_ticket(request, pk):
    _require_support_access(request)
    ticket = get_object_or_404(SupportTicket, pk=pk)
    if not _ticket_visible_to_staff(request.user, ticket):
        raise PermissionDenied("This ticket is assigned to another employee.")
    if ticket.assigned_to_id != request.user.pk and not _is_manager_user(request.user):
        messages.error(request, "استلم الطلب الأول قبل تصعيده للمدير.")
        return redirect("support_ticket_detail", pk=ticket.pk)
    if ticket.status in {SupportTicket.Status.CLOSED, SupportTicket.Status.RESOLVED}:
        messages.error(request, "لا يمكن تصعيد طلب دعم مغلق أو تم حله.")
        return redirect("support_ticket_detail", pk=ticket.pk)
    reason = (request.POST.get("escalation_reason") or "").strip()
    if not reason:
        messages.error(request, "اكتب سبب التصعيد وملخص المحاولات السابقة.")
        return redirect("support_ticket_detail", pk=ticket.pk)
    old_status = ticket.status
    ticket.status = SupportTicket.Status.ESCALATED
    ticket.escalation_reason = reason
    ticket.escalated_by = request.user
    ticket.escalated_at = timezone.now()
    ticket.save()
    _record_ticket_event(ticket, request.user, "escalated", reason, old_status, ticket.status)
    _notify_staff("طلب دعم تم تصعيده", f"{ticket.ticket_number} محتاج مراجعة إدارية.", reverse("manager_dashboard"), managers_only=True)
    if ticket.customer:
        _notify_user(ticket.customer, "تحديث طلب الدعم", f"{ticket.ticket_number}: تم تصعيد الطلب للمراجعة الإدارية.", reverse("my_support_tickets"), "support")
    messages.success(request, "تم تصعيد الطلب للمدير بنجاح.")
    return redirect("support_ticket_detail", pk=ticket.pk)


@login_required(login_url="login")
def notifications_list(request):
    if request.method == "POST":
        SiteNotification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        messages.success(request, "تم وضع الإشعارات كمقروءة.")
        return redirect("notifications")
    notifications = SiteNotification.objects.filter(user=request.user)
    return render(request, "store/notifications.html", {"notifications": notifications})


@login_required(login_url="login")
def manager_dashboard(request):
    _require_manager(request)
    open_tickets = SupportTicket.objects.exclude(status__in=[SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED])
    return render(request, "store/manager_dashboard.html", {
        "open_ticket_count": open_tickets.count(),
        "new_order_count": Order.objects.filter(status=Order.Status.PENDING).count(),
        "confirmed_order_count": Order.objects.filter(status=Order.Status.CONFIRMED).count(),
        "customer_count": get_user_model().objects.filter(is_staff=False, is_superuser=False).count(),
        "product_count": Product.objects.count(),
        "unread_notifications": SiteNotification.objects.filter(user=request.user, is_read=False).count(),
        "recent_orders": Order.objects.select_related("customer").prefetch_related("items")[:8],
        "delivery_area_count": District.objects.filter(is_active=True, admin_level=District.AdminLevel.DISTRICT).count(),
        "covered_area_count": District.objects.filter(is_active=True, admin_level=District.AdminLevel.DISTRICT, is_deliverable=True).count(),
    })


def _require_manager(request):
    if not request.user.is_authenticated or not request.user.is_superuser or not request.user.is_active:
        raise PermissionDenied("Website administrator access is required.")


@login_required(login_url="login")
def site_admin_orders(request):
    _require_order_access(request)
    orders = Order.objects.select_related("customer", "governorate", "district").prefetch_related("items")
    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()
    if status in {value for value, _label in Order.Status.choices}:
        orders = orders.filter(status=status)
    if query:
        orders = orders.filter(Q(order_number__icontains=query) | Q(customer_name__icontains=query) | Q(phone__icontains=query) | Q(customer__username__icontains=query))
    return render(request, "store/site_admin_orders.html", {"orders": orders[:100], "status_filter": status, "query": query, "can_admin": request.user.is_superuser, "status_choices": Order.Status.choices})


@login_required(login_url="login")
def site_admin_order_detail(request, pk):
    _require_order_access(request)
    order = get_object_or_404(Order.objects.select_related("customer", "governorate", "district").prefetch_related("items__product", "messages__author"), pk=pk)
    order.messages.filter(is_read=False).exclude(author__is_staff=True).update(is_read=True)
    if request.method == "POST" and request.POST.get("action") == "message":
        body = (request.POST.get("body") or "").strip()
        if not body:
            messages.error(request, "Write a message before sending it.")
        elif len(body) > 3000:
            messages.error(request, "The message must be 3,000 characters or fewer.")
        else:
            OrderMessage.objects.create(order=order, author=request.user, body=body)
            if order.customer_id:
                _notify_user(order.customer, "رسالة جديدة من المصنع", f"وصلتك رسالة جديدة بخصوص الطلب {order.order_number}.", reverse("order_detail", args=[order.pk]), "order_message")
            messages.success(request, "The message was sent to the customer's account.")
        return redirect("site_admin_order_detail", pk=order.pk)
    if request.method == "POST" and request.POST.get("action") == "decision":
        decision_form = StaffOrderDecisionForm(request.POST, order=order)
        if not request.user.is_superuser and _employee_role(request.user) != AccountProfile.StaffRole.ORDERS:
            raise PermissionDenied("Only order operations staff can update a factory decision.")
        if decision_form.is_valid() and not decision_form.fields["status"].disabled:
            old_status = order.status
            old_delivery_date = order.estimated_delivery
            new_status = decision_form.cleaned_data["status"]
            order.status = new_status
            if new_status == Order.Status.CONFIRMED:
                order.estimated_delivery = decision_form.cleaned_data["estimated_delivery"]
            if new_status == Order.Status.CANCELLED:
                order.cancelled_at = timezone.now()
                order.cancelled_by = request.user
                order.cancellation_reason = "Cancelled by the factory team."
            update_fields = ["status", "cancelled_at", "cancelled_by", "cancellation_reason", "updated_at"]
            if new_status == Order.Status.CONFIRMED:
                update_fields.append("estimated_delivery")
            order.save(update_fields=update_fields)
            OrderChangeLog.objects.create(
                order=order, actor=request.user, change_type="factory_decision",
                reason="Factory decision updated from the WoodFlow website workspace.",
                old_values={"status": old_status, "estimated_delivery": str(old_delivery_date or "")},
                new_values={"status": new_status, "estimated_delivery": str(order.estimated_delivery or "")},
            )
            if order.customer_id:
                _notify_user(
                    order.customer, "تحديث حالة طلبك",
                    (f"تم تأكيد الطلب {order.order_number}. موعد التوصيل المحدد: {order.estimated_delivery:%d/%m/%Y}." if new_status == Order.Status.CONFIRMED else f"تم تحديث حالة الطلب {order.order_number} إلى: {order.get_status_display()}."),
                    reverse("order_detail", args=[order.pk]), "order_status",
                )
            messages.success(request, "Factory decision updated. The customer has been notified.")
            return redirect("site_admin_order_detail", pk=order.pk)
        messages.error(request, "This order cannot receive that factory decision.")
        return redirect("site_admin_order_detail", pk=order.pk)

    is_owner = request.user.is_superuser
    can_change_status = is_owner or _employee_role(request.user) == AccountProfile.StaffRole.ORDERS
    form = SiteOrderForm(request.POST if request.method == "POST" else None, instance=order) if is_owner else None
    item_formset = SiteOrderItemFormSet(request.POST if request.method == "POST" else None, instance=order, prefix="items") if is_owner else None
    if request.method == "POST" and request.POST.get("action") == "update":
        if not is_owner:
            raise PermissionDenied("Only one of the two full administrators can edit all order details.")
        old = {
            "status": order.status,
            "payment_method": order.payment_method,
            "payment_status": order.payment_status,
            "estimated_delivery": str(order.estimated_delivery or ""),
        }
        if form.is_valid() and item_formset.is_valid():
            try:
                with transaction.atomic():
                    updated = form.save(commit=False)
                    updated.save()
                    item_formset.save()
                    OrderChangeLog.objects.create(
                        order=order, actor=request.user, change_type="site_admin_edit",
                        reason="Updated from the WoodFlow website workspace.",
                        old_values=old,
                        new_values={
                            "status": updated.status,
                            "payment_method": updated.payment_method,
                            "payment_status": updated.payment_status,
                            "estimated_delivery": str(updated.estimated_delivery or ""),
                        },
                    )
            except ValidationError as exc:
                detail = "; ".join(str(value) for value in getattr(exc, "messages", [str(exc)]))
                messages.error(request, detail or "The available stock changed. Review the order quantities.")
                return redirect("site_admin_order_detail", pk=order.pk)
            delivery_changed = old["estimated_delivery"] != str(updated.estimated_delivery or "")
            if order.customer_id and (old["status"] != updated.status or delivery_changed):
                if updated.status == Order.Status.CONFIRMED and updated.estimated_delivery:
                    customer_message = (
                        f"تم تأكيد الطلب {order.order_number}. موعد التوصيل المحدد من المصنع: "
                        f"{updated.estimated_delivery:%d/%m/%Y}."
                    )
                else:
                    customer_message = f"تم تحديث حالة الطلب {order.order_number} إلى: {updated.get_status_display()}."
                _notify_user(
                    order.customer, "تحديث حالة طلبك", customer_message,
                    reverse("order_detail", args=[order.pk]), "order_status",
                )
            messages.success(request, "Order details were updated.")
            return redirect("site_admin_order_detail", pk=order.pk)
    order_messages = order.messages.select_related("author").all()
    decision_form = StaffOrderDecisionForm(order=order) if can_change_status else None
    return render(request, "store/site_admin_order_detail.html", {
        "order": order, "form": form, "item_formset": item_formset,
        "order_messages": order_messages, "can_change_status": can_change_status,
        "can_edit_full_order": is_owner, "is_owner": is_owner,
        "decision_form": decision_form,
    })


@login_required(login_url="login")
def site_admin_products(request):
    _require_catalogue_access(request)
    products = Product.objects.select_related("category").order_by("category__name", "name")
    return render(request, "store/site_admin_products.html", {"products": products})


@login_required(login_url="login")
def site_admin_product_form(request, pk=None):
    _require_catalogue_access(request)
    instance = get_object_or_404(Product, pk=pk) if pk else None
    previous_stock = instance.stock_quantity if instance else None
    form = SiteProductForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            product = form.save()
            new_stock = product.stock_quantity
            if previous_stock is None:
                movement_type = ProductStockMovement.MovementType.OPENING
                delta = new_stock
                reason = "Initial finished-product stock count entered by factory"
            else:
                delta = new_stock - previous_stock
                movement_type = ProductStockMovement.MovementType.ADJUSTMENT
                reason = "Finished-product stock adjusted by factory"
            if delta:
                ProductStockMovement.objects.create(
                    product=product, movement_type=movement_type,
                    quantity_change=delta, balance_after=new_stock,
                    reason=reason, performed_by=request.user,
                )
        messages.success(request, "Product and stock quantity saved successfully.")
        return redirect("site_admin_products")
    return render(request, "store/site_admin_product_form.html", {"form": form, "product": instance})


@login_required(login_url="login")
def site_admin_product_delete(request, pk):
    _require_catalogue_access(request)
    if request.method != "POST":
        raise Http404
    product = get_object_or_404(Product, pk=pk)
    product.is_active = False
    product.is_available = False
    product.save(update_fields=["is_active", "is_available"])
    messages.success(request, "The product was hidden from the public catalogue. Existing orders were preserved.")
    return redirect("site_admin_products")


@login_required(login_url="login")
def site_admin_categories(request):
    _require_catalogue_access(request)
    form = SiteCategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Product category saved.")
        return redirect("site_admin_categories")
    return render(request, "store/site_admin_categories.html", {"form": form, "categories": Category.objects.order_by("name")})


@login_required(login_url="login")
def site_admin_category_delete(request, pk):
    _require_catalogue_access(request)
    if request.method != "POST":
        raise Http404
    category = get_object_or_404(Category, pk=pk)
    if category.products.exists():
        messages.error(request, "This category is used by products. Move those products to another category before deleting it.")
    else:
        category.delete()
        messages.success(request, "Category deleted.")
    return redirect("site_admin_categories")


@login_required(login_url="login")
def site_admin_delivery_areas(request):
    """Owner-only coverage matrix: every imported area is listed, fees remain blank until entered."""
    _require_manager(request)
    create_form = SiteDeliveryAreaCreateForm()
    if request.method == "POST":
        action = request.POST.get("action", "update")
        if action == "add":
            create_form = SiteDeliveryAreaCreateForm(request.POST)
            if create_form.is_valid():
                area = create_form.save()
                messages.success(request, f"Area {area.name_ar} was added.")
                return redirect("site_admin_delivery_areas")
            messages.error(request, "Please review the new-area fields.")
        elif action == "bulk_delete":
            selected_ids = [value for value in request.POST.getlist("area_ids") if value.isdigit()]
            if not selected_ids:
                messages.error(request, "Select at least one area to remove.")
            else:
                removed = District.objects.filter(
                    pk__in=selected_ids, is_active=True,
                    admin_level=District.AdminLevel.DISTRICT,
                ).update(is_active=False, is_deliverable=False, delivery_fee=None)
                messages.success(request, f"{removed} area(s) were removed from new delivery selections. Existing orders and addresses were preserved.")
                return redirect("site_admin_delivery_areas")
        elif action == "bulk_update":
            area_ids = [value for value in request.POST.getlist("area_ids") if value.isdigit()]
            rows = list(District.objects.filter(
                pk__in=area_ids, is_active=True, admin_level=District.AdminLevel.DISTRICT,
            ))
            updates = []
            invalid_fee = False
            for area in rows:
                raw_fee = (request.POST.get(f"fee_{area.pk}") or "").strip()
                try:
                    fee = Decimal(raw_fee) if raw_fee else None
                    if fee is not None and fee < 0:
                        raise ValueError
                except Exception:
                    invalid_fee = True
                    break
                is_deliverable = request.POST.get(f"coverage_{area.pk}", "no") == "yes"
                updates.append((area, is_deliverable, fee))
            if invalid_fee:
                messages.error(request, "One or more delivery fees are invalid. Enter a non-negative amount or leave the field blank. No changes were saved.")
            elif not updates:
                messages.info(request, "There are no visible areas to update.")
            else:
                with transaction.atomic():
                    for area, is_deliverable, fee in updates:
                        area.is_deliverable = is_deliverable
                        area.delivery_fee = fee
                        area.save(update_fields=["is_deliverable", "delivery_fee"])
                messages.success(request, f"Saved delivery coverage and fees for {len(updates)} area(s).")
                return redirect("site_admin_delivery_areas")
        else:
            area = get_object_or_404(District, pk=request.POST.get("area_id"), admin_level=District.AdminLevel.DISTRICT)
            fee_raw = (request.POST.get("delivery_fee") or "").strip()
            try:
                fee = Decimal(fee_raw) if fee_raw else None
                if fee is not None and fee < 0:
                    raise ValueError
                area.is_deliverable = request.POST.get("is_deliverable") == "yes"
                area.delivery_fee = fee
                area.save(update_fields=["is_deliverable", "delivery_fee"])
                messages.success(request, f"Delivery coverage for {area.name_ar} was saved.")
                return redirect("site_admin_delivery_areas")
            except Exception:
                messages.error(request, "Enter a valid non-negative delivery fee, or leave it blank.")
                create_form = SiteDeliveryAreaCreateForm()
    else:
        create_form = SiteDeliveryAreaCreateForm()
    current_language = _ui_language(request)
    create_form.fields["governorate"].label_from_instance = (
        (lambda item: item.name_ar) if current_language == "ar" else (lambda item: item.name_en)
    )
    governorate_id = (request.GET.get("governorate") or "").strip()
    query = (request.GET.get("q") or "").strip()
    areas = District.objects.filter(is_active=True, admin_level=District.AdminLevel.DISTRICT).select_related("governorate").order_by("governorate__sort_order", "governorate__name_ar", "name_ar")
    if governorate_id.isdigit():
        areas = areas.filter(governorate_id=int(governorate_id))
    if query:
        areas = areas.filter(Q(name_ar__icontains=query) | Q(name_en__icontains=query) | Q(governorate__name_ar__icontains=query) | Q(governorate__name_en__icontains=query))
    return render(request, "store/site_admin_delivery_areas.html", {
        "areas": areas, "governorates": Governorate.objects.filter(is_active=True),
        "selected_governorate": governorate_id, "query": query, "create_form": create_form,
        "deliverable_count": areas.filter(is_deliverable=True).count(), "total_area_count": areas.count(),
        "ui_language": _ui_language(request),
    })


@login_required(login_url="login")
def site_admin_accounts(request):
    _require_manager(request)
    form = SiteAccountCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user = form.save()
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, f"Account {user.username} was created.")
            return redirect("site_admin_accounts")
    accounts = get_user_model().objects.select_related("woodflow_profile").order_by("-date_joined")[:100]
    return render(request, "store/site_admin_accounts.html", {
        "form": form, "accounts": accounts,
        "full_admin_count": get_user_model().objects.filter(is_superuser=True).count(),
        "full_admin_limit": 2,
    })


@login_required(login_url="login")
def site_admin_account_edit(request, user_id):
    _require_manager(request)
    account = get_object_or_404(get_user_model(), pk=user_id)
    if account.is_superuser and account.pk != request.user.pk:
        raise PermissionDenied("A full administrator manages their own login details from Account Settings.")
    form = SiteAccountManageForm(request.POST or None, instance=account)
    if request.method == "POST" and form.is_valid():
        updated = form.save()
        messages.success(request, f"Account {updated.username} was updated. Its existing access level was preserved.")
        return redirect("site_admin_accounts")
    return render(request, "store/site_admin_account_edit.html", {"form": form, "account": account})


@login_required(login_url="login")
def site_admin_account_toggle(request, user_id):
    _require_manager(request)
    if request.method != "POST":
        raise Http404
    account = get_object_or_404(get_user_model(), pk=user_id)
    if account.pk == request.user.pk:
        messages.error(request, "You cannot disable the account you are currently using.")
    elif account.is_superuser:
        messages.error(request, "Another administrator account cannot be disabled from this shortcut.")
    else:
        account.is_active = not account.is_active
        account.save(update_fields=["is_active"])
        messages.success(request, "Account status updated.")
    return redirect("site_admin_accounts")


@login_required(login_url="login")
@require_POST
def site_admin_account_role(request, user_id):
    """Let one of the two full administrators reassign an employee's single workspace."""
    _require_manager(request)
    account = get_object_or_404(get_user_model(), pk=user_id, is_staff=True, is_superuser=False)
    role = (request.POST.get("staff_role") or "").strip()
    if role not in AccountProfile.StaffRole.values:
        messages.error(request, "Choose a valid employee workspace.")
        return redirect("site_admin_accounts")
    profile, _created = AccountProfile.objects.get_or_create(user=account)
    profile.staff_role = role
    profile.save(update_fields=["staff_role", "updated_at"])
    messages.success(request, f"Employee access for {account.username} was updated.")
    return redirect("site_admin_accounts")


@login_required(login_url="login")
def site_admin_content(request):
    _require_manager(request)
    content = SiteContent.current()
    if request.method == "POST":
        field_name = (request.POST.get("save_field") or "").strip()
        if field_name:
            form = SiteContentForm(instance=content)
            if field_name not in form.fields:
                messages.error(request, "The selected website field could not be found.")
            else:
                model_field = SiteContent._meta.get_field(field_name)
                try:
                    value = model_field.clean(request.POST.get(field_name, ""), content)
                    setattr(content, field_name, value)
                    content.save(update_fields=[field_name, "updated_at"])
                    messages.success(request, f"Saved: {form.fields[field_name].label}.")
                except ValidationError as exc:
                    for error in getattr(exc, "messages", [str(exc)]):
                        messages.error(request, error)
            return redirect("site_admin_content")
        form = SiteContentForm(request.POST, instance=content)
        if form.is_valid():
            form.save()
            messages.success(request, "All website content and social links were saved.")
            return redirect("site_admin_content")
    else:
        form = SiteContentForm(instance=content)
    return render(request, "store/site_admin_content.html", {"form": form})


@login_required(login_url="login")
def site_admin_faqs(request, pk=None):
    _require_manager(request)
    instance = get_object_or_404(FAQEntry, pk=pk) if pk else None
    form = SiteFAQForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Chatbot answer saved.")
        return redirect("site_admin_faqs")
    return render(request, "store/site_admin_faqs.html", {"form": form, "editing_faq": instance, "faqs": FAQEntry.objects.order_by("-priority", "question")})


@login_required(login_url="login")
def site_admin_faq_delete(request, pk):
    _require_manager(request)
    if request.method != "POST":
        raise Http404
    get_object_or_404(FAQEntry, pk=pk).delete()
    messages.success(request, "Chatbot answer removed.")
    return redirect("site_admin_faqs")


@login_required(login_url="login")
def site_admin_design_questions(request, pk=None):
    _require_manager(request)
    editing_question = get_object_or_404(DesignQuestion, pk=pk) if pk else None
    question_form = SiteDesignQuestionForm(request.POST or None, instance=editing_question, prefix="question")
    option_form = SiteDesignOptionForm(request.POST or None, request.FILES or None, prefix="option")
    if request.method == "POST" and request.POST.get("action") == "question" and question_form.is_valid():
        question_form.save()
        messages.success(request, "Design question saved.")
        return redirect("site_admin_design_questions")
    if request.method == "POST" and request.POST.get("action") == "option" and option_form.is_valid():
        option_form.save()
        messages.success(request, "Answer choice saved.")
        return redirect("site_admin_design_questions")
    questions = DesignQuestion.objects.prefetch_related("options").order_by("sort_order", "id")
    return render(request, "store/site_admin_design_questions.html", {"question_form": question_form, "option_form": option_form, "questions": questions, "editing_question": editing_question})


@login_required(login_url="login")
def site_admin_library(request, pk=None):
    _require_manager(request)
    instance = get_object_or_404(DesignLibraryImage, pk=pk) if pk else None
    form = SiteLibraryImageForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Design-library item saved.")
        return redirect("site_admin_library")
    images = DesignLibraryImage.objects.select_related("category").order_by("sort_order", "title")
    return render(request, "store/site_admin_library.html", {"form": form, "editing_image": instance, "images": images})


