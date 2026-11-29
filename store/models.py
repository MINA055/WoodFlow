import re
import secrets
import uuid
from datetime import date
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    description = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    class Style(models.TextChoices):
        MODERN = "modern", "Modern"
        CLASSIC = "classic", "Classic"
        MINIMAL = "minimal", "Minimal"
        RUSTIC = "rustic", "Rustic / Natural"

    class WoodType(models.TextChoices):
        NATURAL = "natural_wood", "Natural wood"
        MDF = "mdf", "MDF / engineered board"
        PLYWOOD = "plywood", "Plywood"
        MIXED = "mixed", "Mixed materials"

    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=140)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    description = models.TextField(blank=True)
    # Factory-entered labels. The catalogue must not impose a built-in style/material list.
    style = models.CharField(max_length=600, blank=True, help_text="Comma-separated style options entered by the factory")
    wood_type = models.CharField(max_length=80, blank=True, help_text="Enter the main material offered by the factory")
    available_colors = models.CharField(max_length=240, blank=True, help_text="Comma-separated options the factory actually offers, e.g. Beige, Oak, Brown")
    available_wood_types = models.CharField(max_length=240, blank=True, help_text="Comma-separated wood/material options this product can be made in, e.g. Beech, Oak, MDF, Plywood")
    price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Product price in EGP")
    dimensions = models.CharField(max_length=120, blank=True, help_text="Optional size or available size range")
    standard_sizes = models.CharField(max_length=600, blank=True, help_text="Comma-separated standard Length × Width presets in cm, e.g. 120x80, 140x80, 160x90")
    # None means legacy products have not had their finished-goods stock counted yet.
    # New products created through the site admin must provide a non-negative quantity.
    stock_quantity = models.PositiveIntegerField(null=True, blank=True, default=None, help_text="Available finished-product units. Leave unset only for legacy items awaiting a stock count.")
    is_customizable = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    image = models.ImageField(upload_to="products/", blank=True, help_text="Upload a product photo from your computer")
    image_url = models.URLField(blank=True, help_text="Optional external image URL (used only when no uploaded image exists)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category__name", "name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or "product"
            candidate = base_slug
            counter = 2
            while Product.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base_slug}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def stock_is_tracked(self):
        return self.stock_quantity is not None

    @property
    def is_in_stock(self):
        # Unknown legacy stock is not sellable until the factory enters a real count.
        return self.stock_quantity is not None and self.stock_quantity > 0

    @property
    def style_list(self):
        """Factory-defined style choices; old single style values remain valid."""
        return [value.strip() for value in self.style.split(",") if value.strip()]

    @property
    def color_list(self):
        return [color.strip() for color in self.available_colors.split(",") if color.strip()]

    @property
    def wood_list(self):
        """Factory-approved materials for this product; fall back to its primary type for older records."""
        options = [wood.strip() for wood in self.available_wood_types.split(",") if wood.strip()]
        if options:
            return options
        return [self.wood_type.strip()] if self.wood_type.strip() else []

    @property
    def standard_size_list(self):
        """Return only size presets explicitly entered by the factory."""
        if not self.standard_sizes.strip():
            return []
        options = []
        for raw in self.standard_sizes.split(","):
            value = raw.strip()
            if not value:
                continue
            value = value.replace("×", "x").replace("X", "x")
            match = re.search(r"(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)", value)
            if match:
                options.append(f"{match.group(1)} × {match.group(2)} cm")
            else:
                options.append(value)
        return options

    def __str__(self):
        return self.name


class Material(models.Model):
    name = models.CharField(max_length=120, unique=True)
    unit = models.CharField(max_length=30, default="piece")
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reorder_level = models.DecimalField(max_digits=12, decimal_places=2, default=5)
    supplier_name = models.CharField(max_length=140, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    @property
    def is_low_stock(self):
        return self.quantity <= self.reorder_level

    def __str__(self):
        return f"{self.name} ({self.quantity} {self.unit})"


class Order(models.Model):
    class Status:
        # Pending is the internal initial state. The factory dropdown intentionally exposes
        # only the three requested decisions: Confirmed, Cancelled and Delivered.
        PENDING = "pending"
        NEW = PENDING  # Backwards-compatible name used by older views and records.
        CONFIRMED = "confirmed"
        IN_PRODUCTION = CONFIRMED
        QUALITY_CHECK = CONFIRMED
        READY = CONFIRMED
        OUT_FOR_DELIVERY = CONFIRMED
        DELIVERED = "delivered"
        CANCELLED = "cancelled"
        choices = [
            (PENDING, "New — waiting for factory"),
            (CONFIRMED, "Confirmed"),
            (CANCELLED, "Cancelled"),
            (DELIVERED, "Delivered"),
        ]

    class PaymentMethod:
        CASH = "cash"
        CARD = "card"
        VISA_DEMO = CARD  # Legacy code alias; no simulated payment is performed.
        choices = [(CASH, "Cash"), (CARD, "Visa / bank card")]

    class PaymentStatus:
        UNPAID = "unpaid"
        PAID = "paid"
        DEMO_PENDING = UNPAID  # Legacy code alias for non-gateway card selections.
        DEMO_PAID = UNPAID
        choices = [(UNPAID, "Unpaid"), (PAID, "Paid")]

    order_number = models.CharField(max_length=32, unique=True, blank=True, editable=False)
    public_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    # Null for legacy orders created before customer accounts existed.
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="woodflow_orders", help_text="Customer account that owns this order."
    )
    governorate = models.ForeignKey("Governorate", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    district = models.ForeignKey("District", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    customer_name = models.CharField(max_length=140)
    phone = models.CharField(max_length=30)
    alternative_phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(help_text="Street address or address line")
    building_number = models.CharField(max_length=100, blank=True, help_text="Building or house number")
    floor_number = models.CharField(max_length=30, blank=True)
    apartment_number = models.CharField(max_length=30, blank=True)
    delivery_area = models.CharField(max_length=100, blank=True)
    delivery_city = models.CharField(max_length=100, blank=True)
    delivery_instructions = models.TextField(blank=True, help_text="Gate code, landmark or delivery directions")
    customer_notes = models.TextField(blank=True, help_text="Product customization notes")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    estimated_delivery = models.DateField(null=True, blank=True)
    # Delivery amount is deliberately nullable: the factory may leave it unset until confirmed.
    shipping_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, default=None)
    cancellation_reason_code = models.CharField(max_length=40, blank=True, choices=[
        ("mistake", "Ordered by mistake"),
        ("change_design", "Want to change design or specifications"),
        ("change_quantity", "Want to change quantity"),
        ("delivery_time", "Delivery time is not suitable"),
        ("payment_issue", "Payment issue"),
        ("changed_mind", "Changed my mind"),
        ("other", "Other reason"),
    ])
    cancellation_reason = models.TextField(blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="woodflow_cancelled_orders",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        if self.governorate_id and self.district_id and self.district.governorate_id != self.governorate_id:
            raise ValidationError({"district": "The selected district must belong to the selected governorate."})

    def get_status_display(self):
        if self.status == self.Status.PENDING:
            return "New — waiting for factory"
        return dict(self.Status.choices).get(self.status, self.status.replace("_", " ").title())

    def save(self, *args, **kwargs):
        old_status = None
        if self.pk:
            old_status = Order.objects.filter(pk=self.pk).values_list("status", flat=True).first()
        if not self.order_number:
            # Short display ID for receipts; the UUID token is used for the customer's tracking link.
            for _ in range(5):
                candidate = f"WF-{date.today():%y%m%d}-{secrets.token_hex(2).upper()}"
                if not Order.objects.filter(order_number=candidate).exists():
                    self.order_number = candidate
                    break
            if not self.order_number:
                self.order_number = f"WF-{date.today():%y%m%d}-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)
        # A pending order reserves stock immediately. If it is cancelled before factory
        # confirmation, release every reservation exactly once.
        if old_status in {self.Status.PENDING, self.Status.CONFIRMED} and self.status == self.Status.CANCELLED:
            # Any cancelled, unfulfilled order releases its reserved finished units.
            for item in self.items.all():
                item.release_stock_reservation(reason="Order cancelled")

    @property
    def total(self):
        return sum((item.subtotal for item in self.items.all()), start=0)

    @property
    def total_with_shipping(self):
        return self.total + (self.shipping_fee or 0)

    @property
    def delivery_window_end(self):
        """The customer-facing initial promise is a 10-day window, not an exact factory date."""
        if not self.created_at:
            return None
        from datetime import timedelta
        return self.created_at.date() + timedelta(days=10)

    @property
    def can_customer_edit(self):
        """Allow edits before production/closure, completed payment, or carrier hand-off."""
        if self.status != self.Status.PENDING:
            return False
        if self.payment_status == self.PaymentStatus.PAID:
            return False
        # Shipment milestones are kept separate from payment and production status.
        # A carrier assignment alone does not close edits; physical hand-off does.
        try:
            shipment_status = self.shipment.status
        except (Shipment.DoesNotExist, AttributeError):
            shipment_status = None
        try:
            shipment_dispatched_at = self.shipment.dispatched_at
        except (Shipment.DoesNotExist, AttributeError):
            shipment_dispatched_at = None
        if shipment_dispatched_at:
            return False
        return shipment_status not in {
            Shipment.Status.PICKED_UP, Shipment.Status.IN_TRANSIT,
            Shipment.Status.OUT_FOR_DELIVERY, Shipment.Status.DELIVERED,
            Shipment.Status.FAILED, Shipment.Status.RETURNED,
        }

    @property
    def can_customer_cancel(self):
        """Cancellation is allowed before production and physical carrier hand-off.

        Payment is deliberately not the eligibility gate: if money has been recorded,
        cancelling the order does not itself issue a refund.
        """
        if self.status != self.Status.PENDING:
            return False
        try:
            shipment = self.shipment
        except (Shipment.DoesNotExist, AttributeError):
            shipment = None
        if not shipment:
            return True
        if shipment.dispatched_at:
            return False
        return shipment.status not in {
            Shipment.Status.PICKED_UP, Shipment.Status.IN_TRANSIT,
            Shipment.Status.OUT_FOR_DELIVERY, Shipment.Status.DELIVERED,
            Shipment.Status.FAILED, Shipment.Status.RETURNED,
        }

    def __str__(self):
        return self.order_number or f"Order {self.pk}"


class OrderChangeLog(models.Model):
    """Audit trail for administrative edits to protected or already-processed orders."""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="change_logs")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="woodflow_order_change_logs",
    )
    change_type = models.CharField(max_length=40, default="admin_edit")
    reason = models.TextField(blank=True)
    old_values = models.JSONField(default=dict, blank=True)
    new_values = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Order change log"
        verbose_name_plural = "Order change logs"

    def __str__(self):
        return f"{self.order.order_number} — {self.change_type} — {self.created_at:%Y-%m-%d %H:%M}"


class CustomerAddress(models.Model):
    """A private customer address-book entry; never shared with other accounts."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer_addresses")
    label = models.CharField(max_length=40, default="Home", help_text="For example: Home, Work or Parents")
    recipient_name = models.CharField(max_length=140)
    phone = models.CharField(max_length=30)
    alternative_phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    governorate = models.ForeignKey("Governorate", null=True, blank=True, on_delete=models.SET_NULL, related_name="saved_addresses")
    district = models.ForeignKey("District", null=True, blank=True, on_delete=models.SET_NULL, related_name="saved_addresses")
    street_address = models.TextField(help_text="Street name, house or street number")
    building_number = models.CharField(max_length=100, blank=True, help_text="Building or house number")
    floor_number = models.CharField(max_length=30, blank=True)
    apartment_number = models.CharField(max_length=30, blank=True)
    area = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    delivery_instructions = models.TextField(blank=True, help_text="Landmark or delivery instructions")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "label", "id"]

    def clean(self):
        if self.governorate_id and self.district_id and self.district.governorate_id != self.governorate_id:
            raise ValidationError({"district": "The selected district must belong to the selected governorate."})

    def save(self, *args, **kwargs):
        if self.is_default:
            CustomerAddress.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(is_default=False)
        elif not self.pk and not CustomerAddress.objects.filter(user=self.user).exists():
            self.is_default = True
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.label} — {self.city or self.street_address[:35]}"


class CustomerPaymentMethod(models.Model):
    """Stores a payment preference only; deliberately does not store card numbers or banking secrets."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer_payment_methods")
    method = models.CharField(max_length=20, choices=Order.PaymentMethod.choices)
    nickname = models.CharField(max_length=60, blank=True, help_text="For example: Cash on delivery or Visa / bank card")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "method"], name="unique_customer_payment_method"),
        ]

    def save(self, *args, **kwargs):
        if self.is_default:
            CustomerPaymentMethod.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(is_default=False)
        elif not self.pk and not CustomerPaymentMethod.objects.filter(user=self.user).exists():
            self.is_default = True
        if not self.nickname:
            self.nickname = dict(Order.PaymentMethod.choices).get(self.method, self.method)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nickname or dict(Order.PaymentMethod.choices).get(self.method, self.method)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="order_items")
    quantity = models.PositiveIntegerField(default=1)
    # Number of units currently reserved/deducted from the finished-goods stock.
    # This makes edits and cancellations idempotent and protects against double deductions.
    stock_reserved_quantity = models.PositiveIntegerField(default=0, editable=False)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    requested_style = models.CharField(max_length=120, blank=True)
    requested_color = models.CharField(max_length=80, blank=True)
    requested_wood_type = models.CharField(max_length=80, blank=True)
    requested_size = models.CharField(max_length=120, blank=True)
    requested_length_cm = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    requested_width_cm = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    customization_notes = models.TextField(blank=True)

    def save(self, *args, **kwargs):
        from django.db import router, transaction
        using = kwargs.get("using") or router.db_for_write(type(self), instance=self)
        movements = []
        out_of_stock_product_ids = []
        with transaction.atomic(using=using):
            previous = None
            if self.pk:
                previous = OrderItem.objects.using(using).select_for_update().filter(pk=self.pk).first()
            order = Order.objects.using(using).select_for_update().get(pk=self.order_id)
            old_reserved = previous.stock_reserved_quantity if previous else 0
            old_product_id = previous.product_id if previous else None
            should_reserve = order.status in {Order.Status.PENDING, Order.Status.CONFIRMED}

            def change_stock(product_id, delta, movement_type, reason):
                if not delta:
                    return
                from django.db.models import F
                product = Product.objects.using(using).get(pk=product_id)
                if product.stock_quantity is None:
                    raise ValidationError({
                        "product": f"The factory must enter a stock count for {product.name} before it can be ordered."
                    })
                if delta < 0:
                    # Conditional SQL decrement prevents two customers reserving the same last units.
                    changed = Product.objects.using(using).filter(
                        pk=product_id, stock_quantity__gte=-delta,
                    ).update(stock_quantity=F("stock_quantity") + delta)
                    if not changed:
                        available = Product.objects.using(using).filter(pk=product_id).values_list("stock_quantity", flat=True).first() or 0
                        raise ValidationError({
                            "quantity": f"Not enough stock for {product.name}. Only {available} unit(s) are available."
                        })
                else:
                    Product.objects.using(using).filter(pk=product_id).update(
                        stock_quantity=F("stock_quantity") + delta,
                    )
                product.refresh_from_db(using=using, fields=["stock_quantity"])
                new_balance = product.stock_quantity
                movements.append((product, delta, movement_type, reason, new_balance))
                if delta < 0 and new_balance == 0:
                    out_of_stock_product_ids.append(product.pk)

            target_reserved = old_reserved
            if should_reserve:
                if previous and old_product_id != self.product_id:
                    if old_reserved:
                        change_stock(old_product_id, old_reserved, ProductStockMovement.MovementType.RELEASE, "Order item product changed before factory confirmation")
                    old_reserved = 0
                product = Product.objects.using(using).select_for_update().get(pk=self.product_id)
                if product.stock_quantity is None:
                    raise ValidationError({"product": f"The factory must enter a stock count for {product.name} before it can be ordered."})
                delta = self.quantity - old_reserved
                if delta > 0:
                    change_stock(self.product_id, -delta, ProductStockMovement.MovementType.ORDER, "Stock reserved for customer order")
                elif delta < 0:
                    change_stock(self.product_id, -delta, ProductStockMovement.MovementType.RELEASE, "Quantity reduced on an order before fulfilment")
                target_reserved = self.quantity
            self.stock_reserved_quantity = target_reserved
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "stock_reserved_quantity" not in update_fields:
                kwargs["update_fields"] = set(update_fields) | {"stock_reserved_quantity"}
            super().save(*args, **kwargs)
            for product, delta, movement_type, reason, balance in movements:
                ProductStockMovement.objects.using(using).create(
                    product=product, order_id=self.order_id, order_item_id=self.pk,
                    movement_type=movement_type, quantity_change=delta,
                    balance_after=balance, reason=reason,
                )
            if out_of_stock_product_ids:
                from django.db import transaction as db_transaction
                order_number = order.order_number
                for product_id in set(out_of_stock_product_ids):
                    db_transaction.on_commit(
                        lambda pid=product_id, number=order_number: _notify_factory_product_out_of_stock(pid, number),
                        using=using,
                    )

    def release_stock_reservation(self, reason="Order cancelled", actor=None):
        from django.db import router, transaction
        using = router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=using):
            item = OrderItem.objects.using(using).select_for_update().filter(pk=self.pk).first()
            if not item or not item.stock_reserved_quantity:
                self.stock_reserved_quantity = 0
                return
            product = Product.objects.using(using).select_for_update().get(pk=item.product_id)
            reserved = item.stock_reserved_quantity
            if product.stock_quantity is not None:
                from django.db.models import F
                Product.objects.using(using).filter(pk=product.pk).update(
                    stock_quantity=F("stock_quantity") + reserved,
                )
                product.refresh_from_db(using=using, fields=["stock_quantity"])
                ProductStockMovement.objects.using(using).create(
                    product=product, order_id=item.order_id, order_item_id=item.pk,
                    movement_type=ProductStockMovement.MovementType.RELEASE,
                    quantity_change=reserved, balance_after=product.stock_quantity,
                    reason=reason, performed_by=actor,
                )
            item.stock_reserved_quantity = 0
            models.Model.save(item, using=using, update_fields=["stock_reserved_quantity"])
            self.stock_reserved_quantity = 0

    def delete(self, *args, **kwargs):
        if self.order.status in {Order.Status.PENDING, Order.Status.CONFIRMED}:
            self.release_stock_reservation(reason="Unfulfilled order item removed")
        return super().delete(*args, **kwargs)

    @property
    def subtotal(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return f"{self.quantity} × {self.product.name} ({self.order.order_number})"


class ProductStockMovement(models.Model):
    class MovementType(models.TextChoices):
        OPENING = "opening", "Opening stock"
        ADJUSTMENT = "adjustment", "Stock adjustment"
        ORDER = "order", "Order reservation"
        RELEASE = "release", "Order cancellation / release"

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="stock_movements")
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.SET_NULL, related_name="product_stock_movements")
    order_item = models.ForeignKey(OrderItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_movements")
    movement_type = models.CharField(max_length=16, choices=MovementType.choices)
    quantity_change = models.IntegerField(help_text="Positive adds stock; negative reserves/removes stock")
    balance_after = models.PositiveIntegerField(null=True, blank=True)
    reason = models.CharField(max_length=240, blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="woodflow_product_stock_movements")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Finished product stock movement"
        verbose_name_plural = "Finished product stock movements"

    def __str__(self):
        return f"{self.product.name}: {self.quantity_change:+d} → {self.balance_after}"


def _notify_factory_product_out_of_stock(product_id, order_number=""):
    """Create an in-site alert for the owner accounts and catalogue team after commit."""
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    from django.urls import reverse
    product = Product.objects.filter(pk=product_id).first()
    if not product:
        return
    users = get_user_model().objects.filter(is_active=True, is_staff=True).filter(
        Q(is_superuser=True) | Q(woodflow_profile__staff_role=AccountProfile.StaffRole.CATALOGUE)
    ).distinct()
    order_note = f" بعد الطلب {order_number}" if order_number else ""
    for user in users.iterator():
        SiteNotification.objects.create(
            user=user,
            title=f"نفد المخزون / Out of stock: {product.name}",
            message=f"وصل الرصيد المتاح من {product.name} إلى صفر{order_note}. راجع المنتج وأعد تزويد المخزون.",
            url=reverse("site_admin_product_edit", args=[product.pk]),
            kind="stock",
        )


class DesignRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        GENERATED = "generated", "Legacy generated image retained"
        UNAVAILABLE = "unavailable", "Legacy generation unavailable record"
        FAILED = "failed", "Legacy failed-generation record"
        LIBRARY_MATCHED = "library_matched", "Matched from local image library"
        NO_LIBRARY_MATCH = "no_library_match", "No matching local design found"

    # Historical design requests may have legacy generated previews. New requests use the local photo library.
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="woodflow_design_requests",
    )
    prompt = models.TextField(max_length=1800, help_text="Combined description and selected furniture preferences")
    budget = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    category_label = models.CharField(max_length=80, blank=True)
    requested_style = models.CharField(max_length=80, blank=True)
    requested_color = models.CharField(max_length=80, blank=True)
    requested_wood_type = models.CharField(max_length=80, blank=True)
    dimensions = models.CharField(max_length=160, blank=True)
    extra_notes = models.TextField(max_length=1200, blank=True)
    answers = models.JSONField(default=dict, blank=True, help_text="Answers to admin-configured design questions")
    generation_prompt = models.TextField(blank=True, help_text="Legacy metadata retained for historical records; no image-generation service is used.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    generated_image = models.ImageField(upload_to="private_designs/previews/%Y/%m/", blank=True)
    error_message = models.CharField(max_length=240, blank=True)
    matched_products = models.ManyToManyField(Product, blank=True, related_name="design_requests")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Design request #{self.pk} — {self.get_status_display()}"


class DesignConceptImage(models.Model):
    """Legacy saved concept image retained for historical requests; new suggestions use the curated local library."""
    design_request = models.ForeignKey(DesignRequest, on_delete=models.CASCADE, related_name="concept_images")
    image = models.ImageField(upload_to="private_designs/concepts/%Y/%m/")
    variation_number = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["variation_number", "id"]
        constraints = [
            models.UniqueConstraint(fields=["design_request", "variation_number"], name="unique_design_concept_variation"),
        ]

    def __str__(self):
        return f"Design #{self.design_request_id} — concept {self.variation_number}"


class CustomDesignOrder(models.Model):
    """Customer's request to manufacture an original concept; price remains unset until factory review."""
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted — awaiting factory review"
        REVIEWING = "reviewing", "Under factory review"
        NEEDS_INFO = "needs_info", "Factory needs more information"
        QUOTED = "quoted", "Price quote ready"
        ACCEPTED = "accepted", "Quote accepted by customer"
        DECLINED = "declined", "Quote declined by customer"

    request_number = models.CharField(max_length=32, unique=True, blank=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="custom_design_orders")
    design_request = models.ForeignKey(DesignRequest, null=True, blank=True, on_delete=models.SET_NULL, related_name="factory_requests")
    selected_image = models.ForeignKey(
        DesignConceptImage, null=True, blank=True, on_delete=models.SET_NULL, related_name="selected_for_requests",
    )
    selected_library_image = models.ForeignKey(
        "DesignLibraryImage", null=True, blank=True, on_delete=models.SET_NULL, related_name="selected_for_custom_requests",
    )
    prompt = models.TextField(max_length=1800)
    category_label = models.CharField(max_length=80, blank=True)
    requested_style = models.CharField(max_length=80, blank=True)
    requested_color = models.CharField(max_length=80, blank=True)
    requested_wood_type = models.CharField(max_length=80, blank=True)
    dimensions = models.CharField(max_length=160, blank=True)
    budget = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Customer's target budget, not the factory's quote")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    quoted_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, help_text="Final/custom quote supplied by the factory after review")
    factory_notes = models.TextField(blank=True, help_text="Customer-facing note or clarification shown with the quote")
    internal_notes = models.TextField(blank=True, help_text="Private factory team notes; never shown to the customer")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Custom design quote request"
        verbose_name_plural = "Custom design quote requests"

    def save(self, *args, **kwargs):
        if not self.request_number:
            for _ in range(5):
                candidate = f"WFC-{date.today():%y%m%d}-{secrets.token_hex(2).upper()}"
                if not CustomDesignOrder.objects.filter(request_number=candidate).exists():
                    self.request_number = candidate
                    break
            if not self.request_number:
                self.request_number = f"WFC-{date.today():%y%m%d}-{uuid.uuid4().hex[:8].upper()}"
        if self.status not in (self.Status.QUOTED, self.Status.ACCEPTED, self.Status.DECLINED):
            # Keep prices from looking like a confirmed quote before the factory completes review.
            self.quoted_price = None
        elif self.status in (self.Status.QUOTED, self.Status.ACCEPTED) and self.quoted_price is None:
            # A request cannot be quoted/accepted without a real factory-entered amount.
            self.status = self.Status.REVIEWING
        super().save(*args, **kwargs)

    @property
    def color_label(self):
        labels = {
            "beige": "Beige / Cream", "white": "White / Off-white", "brown": "Brown / Walnut",
            "oak": "Natural Oak", "grey": "Grey", "black": "Black", "green": "Soft Green / Sage",
        }
        return labels.get(self.requested_color, self.requested_color or "Open to recommendation")

    @property
    def can_customer_respond_to_quote(self):
        return self.status == self.Status.QUOTED and self.quoted_price is not None

    def __str__(self):
        return f"{self.request_number} — {self.customer.get_username()}"


class Governorate(models.Model):
    name_ar = models.CharField(max_length=100, unique=True)
    name_en = models.CharField(max_length=100, unique=True)
    source_code = models.CharField(max_length=30, blank=True, help_text="Source ID from the administrative-division dataset")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name_en"]
        verbose_name = "Governorate"
        verbose_name_plural = "Governorates"

    def __str__(self):
        return f"{self.name_ar} / {self.name_en}"


class District(models.Model):
    class AdminLevel(models.TextChoices):
        DISTRICT = "district", "District / Markaz / City / حي أو مركز"
        SHIYAKHA = "shiyakha", "Shiyakha / Subdistrict"
        AREA = "area", "Other area"

    governorate = models.ForeignKey(Governorate, on_delete=models.PROTECT, related_name="districts")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    name_ar = models.CharField(max_length=120)
    name_en = models.CharField(max_length=120)
    source_code = models.CharField(max_length=30, blank=True, help_text="Source ID for safe repeatable imports")
    admin_level = models.CharField(max_length=16, choices=AdminLevel.choices, default=AdminLevel.DISTRICT)
    is_active = models.BooleanField(default=True)
    # All regions are visible in checkout; the factory marks unsupported areas as out of coverage.
    is_deliverable = models.BooleanField(default=True)
    # Empty until the factory sets a real area-specific delivery price.
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, default=None)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["governorate__sort_order", "parent__name_en", "sort_order", "name_en"]
        constraints = [models.UniqueConstraint(fields=["governorate", "name_en", "admin_level"], name="unique_district_per_governorate_level")]
        verbose_name = "City / District / Shiyakha"
        verbose_name_plural = "Cities, districts and shiyakhas"

    def clean(self):
        if self.parent_id and self.parent and self.parent.governorate_id != self.governorate_id:
            raise ValidationError({"parent": "The parent area must belong to the same governorate."})
        if self.parent_id and self.parent_id == self.pk:
            raise ValidationError({"parent": "An area cannot be its own parent."})

    def __str__(self):
        parent = f" — {self.parent.name_ar}" if self.parent_id else ""
        return f"{self.name_ar}{parent} / {self.name_en} ({self.governorate.name_en})"


class EmployeeProfile(models.Model):
    """Factory personnel records, independent from driver/carrier records."""
    class EmploymentStatus(models.TextChoices):
        ACTIVE = "active", "Active"
        ON_LEAVE = "on_leave", "On leave"
        INACTIVE = "inactive", "Inactive"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="employee_profile")
    employee_code = models.CharField(max_length=30, unique=True, blank=True)
    full_name = models.CharField(max_length=140)
    job_title = models.CharField(max_length=100)
    department = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    hire_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=EmploymentStatus.choices, default=EmploymentStatus.ACTIVE)
    administrative_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]

    def save(self, *args, **kwargs):
        if not self.employee_code:
            self.employee_code = f"EMP-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} — {self.job_title}"


class TransportCompany(models.Model):
    name = models.CharField(max_length=160, unique=True)
    contact_person = models.CharField(max_length=140, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    alternative_phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Driver(models.Model):
    full_name = models.CharField(max_length=140)
    company = models.ForeignKey(TransportCompany, null=True, blank=True, on_delete=models.SET_NULL, related_name="drivers")
    phone = models.CharField(max_length=30, blank=True)
    alternative_phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    license_number = models.CharField(max_length=80, blank=True)
    allow_customer_contact = models.BooleanField(default=False, help_text="Allow customers to see this driver's contact details when a shipment is out for delivery")
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class Vehicle(models.Model):
    class VehicleType(models.TextChoices):
        VAN = "van", "Van"
        PICKUP = "pickup", "Pickup"
        TRUCK = "truck", "Truck"
        OTHER = "other", "Other"

    company = models.ForeignKey(TransportCompany, null=True, blank=True, on_delete=models.SET_NULL, related_name="vehicles")
    code = models.CharField(max_length=40, unique=True)
    plate_number = models.CharField(max_length=40, unique=True)
    vehicle_type = models.CharField(max_length=16, choices=VehicleType.choices, default=VehicleType.VAN)
    capacity_notes = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} — {self.plate_number}"


class Shipment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending dispatch"
        ASSIGNED = "assigned", "Assigned"
        PICKED_UP = "picked_up", "Picked up"
        IN_TRANSIT = "in_transit", "In transit"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for delivery"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Delivery attempt failed"
        RETURNED = "returned", "Returned"
        CANCELLED = "cancelled", "Cancelled"

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="shipment")
    tracking_number = models.CharField(max_length=40, unique=True, blank=True)
    company = models.ForeignKey(TransportCompany, null=True, blank=True, on_delete=models.SET_NULL, related_name="shipments")
    driver = models.ForeignKey(Driver, null=True, blank=True, on_delete=models.SET_NULL, related_name="shipments")
    vehicle = models.ForeignKey(Vehicle, null=True, blank=True, on_delete=models.SET_NULL, related_name="shipments")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    shipping_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, default=None)
    expected_delivery = models.DateField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    show_driver_contact = models.BooleanField(default=False)
    internal_notes = models.TextField(blank=True)
    customer_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.tracking_number:
            self.tracking_number = f"WFS-{uuid.uuid4().hex[:10].upper()}"
        super().save(*args, **kwargs)
        # Keep the existing order status in sync with shipment milestones without replacing the order workflow.
        # Only delivery milestones advance the existing order workflow. Merely creating
        # or cancelling a shipment must not mark an in-production order ready/cancelled.
        status_map = {
            self.Status.DELIVERED: Order.Status.DELIVERED,
            self.Status.OUT_FOR_DELIVERY: Order.Status.OUT_FOR_DELIVERY,
            self.Status.PICKED_UP: Order.Status.OUT_FOR_DELIVERY,
            self.Status.IN_TRANSIT: Order.Status.OUT_FOR_DELIVERY,
        }
        target = status_map.get(self.status)
        if target and self.order.status != target and self.order.status != Order.Status.CANCELLED:
            Order.objects.filter(pk=self.order_id).update(status=target)

    def __str__(self):
        return f"Shipment {self.tracking_number} — {self.order.order_number}"


class DesignLibraryImage(models.Model):
    title = models.CharField(max_length=160)
    title_en = models.CharField(max_length=160, blank=True)
    title_ar = models.CharField(max_length=160, blank=True)
    image = models.ImageField(upload_to="design_library/%Y/%m/", blank=True)
    image_url = models.URLField(blank=True, help_text="Optional remote URL; prefer uploading a licensed local image")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="design_library_images")
    product_type = models.CharField(max_length=100, blank=True, help_text="Furniture type if no category is linked")
    style = models.CharField(max_length=80, blank=True)
    color_tags = models.CharField(max_length=240, blank=True, help_text="Comma-separated colour tags")
    material_tags = models.CharField(max_length=240, blank=True, help_text="Comma-separated material tags")
    size_tags = models.CharField(max_length=240, blank=True, help_text="Comma-separated size/range tags")
    tags = models.CharField(max_length=500, blank=True, help_text="Search keywords separated by commas")
    description = models.TextField(blank=True)
    description_en = models.TextField(blank=True)
    description_ar = models.TextField(blank=True)
    source_name = models.CharField(max_length=160, blank=True, help_text="Source/photographer or supplier for attribution")
    source_url = models.URLField(blank=True)
    usage_notes = models.CharField(max_length=240, blank=True, help_text="License or permission notes")
    is_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "title"]

    @property
    def display_image(self):
        """Prefer an uploaded local image; external URLs are a fallback only."""
        return self.image.url if self.image else self.image_url

    def display_title_for(self, language="en"):
        if language == "ar":
            return self.title_ar or self.title or self.title_en
        return self.title_en or self.title or self.title_ar

    def display_description_for(self, language="en"):
        if language == "ar":
            return self.description_ar or self.description
        return self.description_en or self.description

    @property
    def tag_list(self):
        return [tag.strip() for tag in self.tags.split(",") if tag.strip()]

    def __str__(self):
        return self.title


class DesignQuestion(models.Model):
    class QuestionType(models.TextChoices):
        SINGLE = "single", "Single choice"
        MULTIPLE = "multiple", "Multiple choice"
        TEXT = "text", "Short text"
        NUMBER = "number", "Number"

    class Mapping(models.TextChoices):
        CUSTOM = "custom", "Additional answer"
        FURNITURE_TYPE = "furniture_type", "Furniture type"
        STYLE = "style", "Style"
        COLOR = "color", "Color"
        WOOD_TYPE = "wood_type", "Material"
        BUDGET_RANGE = "budget_range", "Budget"
        DESCRIPTION = "description", "Description"
        DIMENSION_MODE = "dimension_mode", "Dimension preference"

    field_key = models.SlugField(max_length=80, unique=True, help_text="Stable key for saving customer answers")
    question_text = models.CharField(max_length=240)
    question_text_en = models.CharField(max_length=240, blank=True)
    question_text_ar = models.CharField(max_length=240, blank=True)
    help_text = models.CharField(max_length=360, blank=True)
    help_text_en = models.CharField(max_length=360, blank=True)
    help_text_ar = models.CharField(max_length=360, blank=True)
    question_type = models.CharField(max_length=16, choices=QuestionType.choices, default=QuestionType.SINGLE)
    mapping = models.CharField(max_length=24, choices=Mapping.choices, default=Mapping.CUSTOM)
    is_required = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def display_question_for(self, language="en"):
        if language == "ar":
            return self.question_text_ar or self.question_text or self.question_text_en
        return self.question_text_en or self.question_text or self.question_text_ar

    def display_help_for(self, language="en"):
        if language == "ar":
            return self.help_text_ar or self.help_text
        return self.help_text_en or self.help_text

    def __str__(self):
        return self.question_text_en or self.question_text


class DesignOption(models.Model):
    question = models.ForeignKey(DesignQuestion, on_delete=models.CASCADE, related_name="options")
    value = models.CharField(max_length=120)
    label = models.CharField(max_length=160)
    label_en = models.CharField(max_length=160, blank=True)
    label_ar = models.CharField(max_length=160, blank=True)
    image = models.ImageField(upload_to="design_options/%Y/%m/", blank=True)
    image_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "label"]
        constraints = [models.UniqueConstraint(fields=["question", "value"], name="unique_design_option_value")]

    def display_label_for(self, language="en"):
        if language == "ar":
            return self.label_ar or self.label
        return self.label_en or self.label

    def __str__(self):
        return f"{self.question.question_text}: {self.label}"


class FAQEntry(models.Model):
    question = models.CharField(max_length=240, help_text="Legacy/default question, usually English")
    question_en = models.CharField(max_length=240, blank=True)
    question_ar = models.CharField(max_length=240, blank=True)
    answer = models.TextField(help_text="Legacy/default answer; use bilingual fields for a complete bilingual entry")
    answer_en = models.TextField(blank=True)
    answer_ar = models.TextField(blank=True)
    keywords = models.CharField(max_length=360, blank=True, help_text="Keywords/phrases separated by commas in Arabic or English")
    category = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)
    show_suggested = models.BooleanField(default=True, help_text="Show as a suggested question in the customer chatbot")
    priority = models.PositiveSmallIntegerField(default=10)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-priority", "question"]

    def display_question_for(self, language="en"):
        if language == "ar":
            return self.question_ar or self.question
        return self.question_en or self.question

    def display_answer_for(self, language="en"):
        if language == "ar":
            return self.answer_ar or self.answer
        return self.answer_en or self.answer

    def __str__(self):
        return self.question_en or self.question


class SupportTicket(models.Model):
    class TicketType(models.TextChoices):
        GENERAL = "general", "General enquiry"
        ORDER = "order", "Order issue"
        PRODUCT = "product", "Product/design question"
        DELIVERY = "delivery", "Delivery issue"
        PAYMENT = "payment", "Payment issue"
        COMPLAINT = "complaint", "Complaint"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        NEW = "new", "New"
        ASSIGNED = "assigned", "Received by staff"
        IN_PROGRESS = "in_progress", "In progress"
        WAITING_CUSTOMER = "waiting_customer", "Waiting for customer"
        ESCALATED = "escalated", "Escalated to manager"
        MANAGER_REVIEW = "manager_review", "Manager review"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    ticket_number = models.CharField(max_length=40, unique=True, blank=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="support_tickets")
    customer_name = models.CharField(max_length=140)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.SET_NULL, related_name="support_tickets")
    order_reference = models.CharField(max_length=40, blank=True)
    ticket_type = models.CharField(max_length=16, choices=TicketType.choices, default=TicketType.GENERAL)
    subject = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_support_tickets")
    escalation_reason = models.TextField(blank=True)
    escalated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="escalated_support_tickets")
    escalated_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.ticket_number:
            self.ticket_number = f"WF-SUP-{uuid.uuid4().hex[:10].upper()}"
        if self.status == self.Status.RESOLVED and self.resolved_at is None:
            from django.utils import timezone
            self.resolved_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.ticket_number} — {self.subject}"


class SupportNote(models.Model):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="support_notes")
    body = models.TextField()
    is_internal = models.BooleanField(default=True, help_text="Internal notes are never shown to the customer")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Note for {self.ticket.ticket_number}"


class SupportEvent(models.Model):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="support_events")
    event_type = models.CharField(max_length=40)
    description = models.TextField(blank=True)
    old_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.ticket.ticket_number}: {self.event_type}"


class SiteNotification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="woodflow_notifications")
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=360)
    url = models.CharField(max_length=300, blank=True)
    kind = models.CharField(max_length=40, default="info")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.title}"


class AccountProfile(models.Model):
    """Extra account contact details not stored on Django's built-in User model."""
    class StaffRole(models.TextChoices):
        ORDERS = "orders", "Order operations"
        SUPPORT = "support", "Customer support"
        CATALOGUE = "catalogue", "Product catalogue"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="woodflow_profile")
    phone = models.CharField(max_length=30, blank=True)
    # Only the two owner accounts are superusers. Every other staff account receives
    # one limited operational role and is never promoted to a full administrator.
    staff_role = models.CharField(max_length=24, choices=StaffRole.choices, default=StaffRole.ORDERS, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.get_username()} profile"


class OrderMessage(models.Model):
    """Private message thread between factory staff and the customer who owns an order."""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="woodflow_sent_order_messages",
    )
    body = models.TextField(max_length=3000)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "Customer message"
        verbose_name_plural = "Customer messages"

    @property
    def is_factory_message(self):
        return bool(self.author_id and self.author.is_staff)

    def __str__(self):
        return f"{self.order.order_number} — message #{self.pk}"


class SiteContent(models.Model):
    """Editable customer-facing copy and social links managed from the WoodFlow site."""
    hero_kicker_en = models.CharField(max_length=180, blank=True, default="WOODFLOW · FURNITURE MADE PERSONAL")
    hero_kicker_ar = models.CharField(max_length=180, blank=True, default="وود فلو · أثاث على ذوقك")
    hero_heading_en = models.CharField(max_length=180, blank=True, default="Make room for")
    hero_heading_ar = models.CharField(max_length=180, blank=True, default="سيب مساحة لـ")
    hero_emphasis_en = models.CharField(max_length=180, blank=True, default="better living.")
    hero_emphasis_ar = models.CharField(max_length=180, blank=True, default="حياة أجمل.")
    hero_body_en = models.TextField(blank=True, default="Furniture that fits the way you live. Explore the collection, choose the details that matter, and let the factory bring your idea to life.")
    hero_body_ar = models.TextField(blank=True, default="أثاث يناسب طريقة حياتك. استكشف المجموعة، واختار التفاصيل اللي تهمك، وسيب المصنع يحوّل فكرتك لقطعة حقيقية.")
    about_title_en = models.CharField(max_length=180, default="About WoodFlow")
    about_title_ar = models.CharField(max_length=180, default="ماذا عن وود فلو؟")
    about_body_en = models.TextField(blank=True, default="WoodFlow is the direct digital connection between a furniture factory and the people who live with its work. Explore a carefully presented collection, review the materials and colours actually offered by the factory, and submit clear product specifications in one place. From your first inspiration to delivery, WoodFlow is designed to make furniture selection, factory communication and order tracking more transparent and straightforward.")
    about_body_ar = models.TextField(blank=True, default="وود فلو هي حلقة الوصل الرقمية بين مصنع الأثاث والعميل. من خلال الموقع تقدر تستكشف المنتجات، وتشوف الخامات والألوان والمقاسات اللي المصنع موفرها فعلًا، وتحدد مواصفات طلبك بوضوح. هدفنا نخلي رحلة اختيار الأثاث والتواصل مع المصنع ومتابعة الطلب أكثر سهولة وشفافية، من أول فكرة لحد استلام المنتج.")
    how_title_en = models.CharField(max_length=180, default="How to place an order")
    how_title_ar = models.CharField(max_length=180, default="كيفية عمل طلب")
    how_body_en = models.TextField(blank=True, default="1. Explore the collection and open a product to review its photos, description and price.\n2. Select Add to basket to continue shopping, or Buy now to proceed directly with this item.\n3. On the options page, choose the quantity and any colours, materials or standard sizes listed by the factory. For a custom piece, enter both length and width.\n4. Sign in or create a customer account. Orders can only be placed from an account.\n5. Enter your delivery details carefully, including governorate, area and street address, then select Cash or Card as your payment method.\n6. Submit your request for factory review. While it is waiting for confirmation, you can edit it or add more products. Once the factory confirms it, customer edits and cancellation are closed.\n7. Track the latest order status and read private factory messages from My Orders.")
    how_body_ar = models.TextField(blank=True, default="1. استكشف مجموعة الأثاث وافتح المنتج لمراجعة الصور والوصف والسعر.\n2. اختر «أضف إلى السلة» لو هتكمل تسوق، أو «اشترِ الآن» لو هتطلب المنتج مباشرة.\n3. في صفحة المواصفات، حدد الكمية واختر من الألوان والخامات والمقاسات اللي المصنع مسجلها. ولو محتاج مقاس خاص، اكتب الطول والعرض معًا.\n4. سجل الدخول أو أنشئ حساب عميل؛ لا يمكن إرسال طلب شراء من غير حساب.\n5. اكتب عنوان التوصيل بدقة، بما فيه المحافظة والمنطقة والشارع، ثم اختر الدفع كاش أو بالبطاقة.\n6. ابعت الطلب للمصنع للمراجعة. تقدر تعدل الطلب أو تضيف منتجات طالما حالته في انتظار تأكيد المصنع. بمجرد تأكيد الطلب، بيتوقف التعديل والإلغاء من حساب العميل.\n7. تابع حالة الطلب واقرأ رسائل المصنع الخاصة من صفحة «طلباتي».")
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    whatsapp_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    contact_email = models.EmailField(blank=True)
    footer_note_en = models.CharField(max_length=220, blank=True, default="Thoughtfully made furniture, directly from the factory.")
    footer_note_ar = models.CharField(max_length=220, blank=True, default="أثاث متصمم بعناية، مباشرة من المصنع.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Website content and links"
        verbose_name_plural = "Website content and links"

    def save(self, *args, **kwargs):
        # One editable settings record is enough for the public website.
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def current(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "WoodFlow website content"


class InventoryCategory(models.Model):
    """A manager-maintained category that also identifies the inventory item type."""
    class ItemType(models.TextChoices):
        RAW_MATERIAL = "raw_material", "Raw material / consumable"
        TOOL = "tool", "Tool"
        EQUIPMENT = "equipment", "Machine / equipment"
        SPARE_PART = "spare_part", "Spare part"
        OTHER = "other", "Other"

    name = models.CharField(max_length=120, unique=True)
    name_en = models.CharField(max_length=120, blank=True)
    name_ar = models.CharField(max_length=120, blank=True)
    item_type = models.CharField(max_length=20, choices=ItemType.choices, default=ItemType.OTHER)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["item_type", "name"]
        verbose_name_plural = "Inventory categories"

    def __str__(self):
        return self.name_ar or self.name_en or self.name


class StorageLocation(models.Model):
    code = models.CharField(max_length=32, unique=True, blank=True)
    name = models.CharField(max_length=120, unique=True)
    name_en = models.CharField(max_length=120, blank=True)
    name_ar = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Storage location"
        verbose_name_plural = "Storage locations"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = f"LOC-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} — {self.name_ar or self.name_en or self.name}"


class InventoryItem(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        UNDER_MAINTENANCE = "maintenance", "Under maintenance"
        INACTIVE = "inactive", "Inactive"
        RETIRED = "retired", "Retired"

    class Condition(models.TextChoices):
        GOOD = "good", "Good"
        WORN = "worn", "Worn"
        DAMAGED = "damaged", "Damaged"
        UNUSABLE = "unusable", "Unusable"

    code = models.CharField(max_length=40, unique=True, blank=True, editable=False)
    name = models.CharField(max_length=160)
    name_en = models.CharField(max_length=160, blank=True)
    name_ar = models.CharField(max_length=160, blank=True)
    category = models.ForeignKey(InventoryCategory, on_delete=models.PROTECT, related_name="items")
    description = models.TextField(blank=True)
    unit = models.CharField(max_length=32, default="piece", help_text="Examples: piece, board, metre, kg, litre")
    minimum_quantity = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    condition = models.CharField(max_length=16, choices=Condition.choices, default=Condition.GOOD)
    manufacturer = models.CharField(max_length=140, blank=True)
    model_number = models.CharField(max_length=100, blank=True)
    serial_number = models.CharField(max_length=100, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    warranty_until = models.DateField(null=True, blank=True)
    last_service_date = models.DateField(null=True, blank=True)
    next_service_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category__name", "name"]
        permissions = [
            ("manage_equipment", "Can manage machines and equipment"),
        ]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = f"INV-{uuid.uuid4().hex[:10].upper()}"
        super().save(*args, **kwargs)

    @property
    def quantity_on_hand(self):
        result = self.balances.aggregate(total=models.Sum("quantity"))["total"]
        return result or 0

    @property
    def is_low_stock(self):
        if self.category.item_type == InventoryCategory.ItemType.EQUIPMENT:
            return False
        return self.quantity_on_hand <= self.minimum_quantity

    @property
    def is_equipment(self):
        return self.category.item_type == InventoryCategory.ItemType.EQUIPMENT

    def __str__(self):
        return f"{self.code} — {self.name}"


class InventoryBalance(models.Model):
    """Quantity of a specific item at a specific location; changed only by approved movements."""
    item = models.ForeignKey(InventoryItem, on_delete=models.PROTECT, related_name="balances")
    location = models.ForeignKey(StorageLocation, on_delete=models.PROTECT, related_name="balances")
    quantity = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        ordering = ["location__name", "item__name"]
        constraints = [
            models.UniqueConstraint(fields=["item", "location"], name="unique_inventory_item_location"),
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="inventory_balance_nonnegative"),
        ]
        verbose_name = "Inventory balance"
        verbose_name_plural = "Inventory balances"

    def __str__(self):
        return f"{self.item.code} @ {self.location.code}: {self.quantity}"


class StockMovement(models.Model):
    class MovementType(models.TextChoices):
        OPENING = "opening", "Opening balance / migrated stock"
        RECEIPT = "receipt", "Purchase / receipt"
        RETURN = "return", "Return to stock"
        PRODUCTION_ISSUE = "production_issue", "Issue to production"
        TRANSFER = "transfer", "Transfer between locations"
        ADJUSTMENT_IN = "adjustment_in", "Inventory adjustment — increase"
        ADJUSTMENT_OUT = "adjustment_out", "Inventory adjustment — decrease"
        DAMAGED = "damaged", "Damaged stock"
        LOST = "lost", "Lost / missing stock"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved / applied"
        REJECTED = "rejected", "Rejected"

    item = models.ForeignKey(InventoryItem, on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField(max_length=24, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=14, decimal_places=2, validators=[])
    from_location = models.ForeignKey(StorageLocation, null=True, blank=True, on_delete=models.PROTECT, related_name="outgoing_movements")
    to_location = models.ForeignKey(StorageLocation, null=True, blank=True, on_delete=models.PROTECT, related_name="incoming_movements")
    order = models.ForeignKey("Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_movements")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=300)
    notes = models.TextField(blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="performed_stock_movements")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_stock_movements")
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="stock_movement_quantity_positive"),
        ]
        permissions = [
            ("receive_stock", "Can receive inventory stock"),
            ("issue_stock", "Can issue inventory stock to production"),
            ("transfer_stock", "Can transfer inventory between locations"),
            ("adjust_stock", "Can adjust stock counts and record damage or loss"),
            ("approve_stockmovement", "Can approve or reject stock movements"),
            ("view_inventory_reports", "Can view inventory reports"),
        ]

    def clean(self):
        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({"quantity": "Movement quantity must be greater than zero."})
        incoming = {self.MovementType.OPENING, self.MovementType.RECEIPT, self.MovementType.RETURN, self.MovementType.ADJUSTMENT_IN}
        outgoing = {self.MovementType.PRODUCTION_ISSUE, self.MovementType.ADJUSTMENT_OUT, self.MovementType.DAMAGED, self.MovementType.LOST}
        if self.movement_type in incoming and not self.to_location_id:
            raise ValidationError({"to_location": "Select the receiving storage location."})
        if self.movement_type in outgoing and not self.from_location_id:
            raise ValidationError({"from_location": "Select the storage location to deduct from."})
        if self.movement_type == self.MovementType.TRANSFER:
            if not self.from_location_id or not self.to_location_id:
                raise ValidationError("Select both the source and destination locations for a transfer.")
            if self.from_location_id == self.to_location_id:
                raise ValidationError({"to_location": "Source and destination locations must be different."})
        if self.item_id and self.item.category.item_type == InventoryCategory.ItemType.EQUIPMENT:
            if self.movement_type == self.MovementType.PRODUCTION_ISSUE:
                raise ValidationError({"item": "Machines and equipment are assets, not consumable production materials."})
            if self.quantity is not None and self.quantity != 1:
                raise ValidationError({"quantity": "Track each machine or equipment asset individually with a quantity of 1."})
            if self.movement_type in {self.MovementType.OPENING, self.MovementType.RECEIPT, self.MovementType.RETURN, self.MovementType.ADJUSTMENT_IN} and self.item.quantity_on_hand > 0:
                raise ValidationError({"item": "Register each additional machine or equipment unit as a separate asset record."})
        if self.movement_type == self.MovementType.PRODUCTION_ISSUE:
            if not self.order_id:
                raise ValidationError({"order": "Select the production order that used these materials."})
            if self.order and self.order.status != Order.Status.IN_PRODUCTION:
                raise ValidationError({"order": "Materials can only be issued to an order recorded as in production."})

    def __str__(self):
        return f"{self.get_movement_type_display()} — {self.item.code} — {self.quantity}"


class EquipmentMaintenance(models.Model):
    class MaintenanceType(models.TextChoices):
        PREVENTIVE = "preventive", "Preventive maintenance"
        REPAIR = "repair", "Repair"
        INSPECTION = "inspection", "Inspection"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    item = models.ForeignKey(InventoryItem, on_delete=models.PROTECT, related_name="maintenance_records")
    maintenance_type = models.CharField(max_length=16, choices=MaintenanceType.choices, default=MaintenanceType.PREVENTIVE)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PLANNED)
    scheduled_date = models.DateField(null=True, blank=True)
    completed_date = models.DateField(null=True, blank=True)
    description = models.TextField()
    cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="equipment_maintenance_records")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        if self.item_id and self.item.category.item_type != InventoryCategory.ItemType.EQUIPMENT:
            raise ValidationError({"item": "Maintenance records are only available for machines and equipment."})

    def __str__(self):
        return f"{self.item.code} — {self.get_maintenance_type_display()}"
