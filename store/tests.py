from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from urllib.parse import parse_qs, urlsplit
from django.urls import reverse, resolve, Resolver404

from .forms import CartCheckoutForm, DesignIdeaForm, SiteAccountCreateForm
from .models import (
    AccountProfile, Category, CustomerAddress, CustomerPaymentMethod, CustomDesignOrder, DesignConceptImage,
    DesignLibraryImage, DesignOption, DesignQuestion, DesignRequest, District, EmployeeProfile,
    FAQEntry, Governorate, Order, OrderChangeLog,
    OrderItem, OrderMessage, Product, ProductStockMovement, Shipment, SiteNotification, SupportTicket,
    TransportCompany, Vehicle, SiteContent,
)

User = get_user_model()


class CustomerAccountAndOrderPrivacyTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(username="customer_one", password="Strong-Test-Password-921!")
        self.other_customer = User.objects.create_user(username="customer_two", password="Strong-Test-Password-922!")
        category = Category.objects.create(name="Bedroom")
        self.product = Product.objects.create(stock_quantity=10, 
            category=category, name="Sample Bed", style=Product.Style.MODERN,
            wood_type=Product.WoodType.MDF, price="1200.00",
            available_colors="Beige, White", available_wood_types="MDF, Beech",
            standard_sizes="90x200",
        )
        self.order = Order.objects.create(
            customer=self.customer, customer_name="Customer One", phone="01000000000",
            email="", address="Test address",
        )
        self.governorate = Governorate.objects.create(name_ar="محافظة الاختبار", name_en="Test Governorate")
        self.district = District.objects.create(governorate=self.governorate, name_ar="منطقة الاختبار", name_en="Test District")

    def test_ordering_requires_login_and_preserves_return_target(self):
        url = reverse("order_create", kwargs={"slug": self.product.slug})
        options_url = reverse("product_customize", kwargs={"slug": self.product.slug})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(f"{reverse('login')}?next="))
        self.assertEqual(parse_qs(urlsplit(response.url).query).get("next"), [options_url])

    def test_customer_can_view_own_orders(self):
        self.client.login(username="customer_one", password="Strong-Test-Password-921!")
        response = self.client.get(reverse("my_orders"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.order.order_number)

    def test_another_customer_cannot_view_order_detail_or_confirmation(self):
        self.client.login(username="customer_two", password="Strong-Test-Password-922!")
        detail_response = self.client.get(reverse("order_detail", kwargs={"pk": self.order.pk}))
        confirmation_response = self.client.get(reverse("order_success", kwargs={"token": self.order.public_token}))
        self.assertEqual(detail_response.status_code, 404)
        self.assertEqual(confirmation_response.status_code, 404)

    def test_registration_creates_an_authenticated_customer(self):
        response = self.client.post(reverse("register"), {
            "username": "new_customer", "email": "new@example.com", "phone": "01011112222",
            "password1": "New-Strong-Password-431!",
            "password2": "New-Strong-Password-431!",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="new_customer").exists())
        self.assertEqual(str(self.client.session.get("_auth_user_id")), str(User.objects.get(username="new_customer").pk))

    def test_customer_can_reply_to_factory_in_the_private_order_thread(self):
        administrator = User.objects.create_superuser(
            username="message_admin", email="message-admin@example.com",
            password="Strong-Message-Password-921!",
        )
        self.client.force_login(self.customer)
        response = self.client.post(reverse("order_detail", kwargs={"pk": self.order.pk}), {
            "action": "reply_message", "body": "Please confirm the delivery estimate.",
        })
        self.assertRedirects(response, reverse("order_detail", kwargs={"pk": self.order.pk}), fetch_redirect_response=False)
        message = OrderMessage.objects.get(order=self.order)
        self.assertEqual(message.author, self.customer)
        self.assertFalse(message.is_factory_message)
        detail = self.client.get(reverse("order_detail", kwargs={"pk": self.order.pk}))
        self.assertContains(detail, "Please confirm the delivery estimate.")
        self.assertTrue(SiteNotification.objects.filter(user=administrator, kind="order_message").exists())

    def test_legacy_single_product_order_endpoint_redirects_to_options(self):
        self.client.login(username="customer_one", password="Strong-Test-Password-921!")
        response = self.client.post(reverse("order_create", kwargs={"slug": self.product.slug}), {})
        self.assertRedirects(
            response, reverse("product_customize", kwargs={"slug": self.product.slug}),
            fetch_redirect_response=False,
        )
        self.assertEqual(Order.objects.count(), 1)


class FactoryBasketFlowTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="basket_customer", email="basket@example.com", password="Strong-Basket-Password-111!"
        )
        AccountProfile.objects.create(user=self.customer, phone="01012345678")
        self.category = Category.objects.create(name="Living room")
        self.product_one = Product.objects.create(stock_quantity=10, 
            category=self.category, name="Factory sofa", price="9500.00", style="Contemporary",
            wood_type="Oak", available_colors="Sand, Olive", available_wood_types="Oak, Beech",
            standard_sizes="200x90", is_active=True, is_available=True,
        )
        self.product_two = Product.objects.create(stock_quantity=10, 
            category=self.category, name="Side table", price="1800.00", style="Contemporary",
            wood_type="Beech", available_colors="Walnut", available_wood_types="Beech",
            standard_sizes="50x45", is_active=True, is_available=True,
        )
        self.governorate = Governorate.objects.create(name_ar="محافظة السلة", name_en="Basket Governorate")
        self.district = District.objects.create(
            governorate=self.governorate, name_ar="منطقة السلة", name_en="Basket District"
        )
        self.client.force_login(self.customer)

    def _add_product(self, product, quantity="1", **extra):
        payload = {
            "quantity": quantity,
            "requested_style": product.style_list[0] if product.style_list else "",
            "requested_color": product.color_list[0] if product.color_list else "",
            "requested_wood_type": product.wood_list[0] if product.wood_list else "",
            "requested_size": product.standard_size_list[0] if product.standard_size_list else "",
            **extra,
        }
        return self.client.post(reverse("cart_add", kwargs={"product_id": product.pk}), payload)

    def test_multiple_products_checkout_as_one_unpaid_order(self):
        self._add_product(self.product_one, "2", requested_color="Sand", requested_wood_type="Oak", requested_size="200 × 90 cm")
        self._add_product(self.product_two, "1", requested_color="Walnut", requested_wood_type="Beech", requested_size="50 × 45 cm")
        checkout = self.client.get(reverse("cart_checkout"))
        self.assertEqual(checkout.status_code, 200)
        self.assertContains(checkout, 'value="01012345678"')
        response = self.client.post(reverse("cart_checkout"), {
            "customer_name": "Basket Customer", "phone": "01012345678", "email": "basket@example.com",
            "governorate": str(self.governorate.pk), "district": str(self.district.pk),
            "address": "12 Example Street", "payment_method": Order.PaymentMethod.CARD,
        })
        self.assertEqual(response.status_code, 302)
        order = Order.objects.get(customer=self.customer)
        self.assertEqual(order.items.count(), 2)
        self.assertEqual(order.payment_method, Order.PaymentMethod.CARD)
        self.assertEqual(order.payment_status, Order.PaymentStatus.UNPAID)
        self.assertEqual(order.status, Order.Status.PENDING)
        self.product_one.refresh_from_db()
        self.product_two.refresh_from_db()
        self.assertEqual(self.product_one.stock_quantity, 8)
        self.assertEqual(self.product_two.stock_quantity, 9)

    def test_cart_can_be_attached_to_an_order_waiting_for_factory_confirmation(self):
        order = Order.objects.create(
            customer=self.customer, customer_name="Basket Customer", phone="01012345678",
            address="12 Example Street", governorate=self.governorate, district=self.district,
        )
        OrderItem.objects.create(order=order, product=self.product_one, quantity=1, unit_price=self.product_one.price)
        self._add_product(self.product_two, requested_size="50 × 45 cm")
        response = self.client.post(reverse("cart_attach_to_order"), {"order_id": order.pk})
        self.assertRedirects(response, reverse("order_detail", kwargs={"pk": order.pk}), fetch_redirect_response=False)
        order.refresh_from_db()
        self.assertEqual(order.items.count(), 2)
        self.assertEqual(order.status, Order.Status.PENDING)

    def test_cart_cannot_add_a_product_twice_to_the_same_pending_order(self):
        order = Order.objects.create(
            customer=self.customer, customer_name="Basket Customer", phone="01012345678",
            address="12 Example Street", status=Order.Status.PENDING,
        )
        OrderItem.objects.create(order=order, product=self.product_one, quantity=1, unit_price=self.product_one.price)
        self._add_product(self.product_one)
        response = self.client.post(reverse("cart_attach_to_order"), {"order_id": order.pk})
        self.assertRedirects(response, reverse("cart"), fetch_redirect_response=False)
        self.assertEqual(order.items.count(), 1)

    def test_cart_cannot_be_attached_after_factory_confirmation(self):
        order = Order.objects.create(
            customer=self.customer, customer_name="Basket Customer", phone="01012345678",
            address="12 Example Street", status=Order.Status.CONFIRMED,
        )
        OrderItem.objects.create(order=order, product=self.product_one, quantity=1, unit_price=self.product_one.price)
        self._add_product(self.product_two, requested_size="50 × 45 cm")
        response = self.client.post(reverse("cart_attach_to_order"), {"order_id": order.pk})
        self.assertRedirects(response, reverse("cart"), fetch_redirect_response=False)
        self.assertEqual(order.items.count(), 1)

    def test_saved_cash_preference_does_not_hide_card_checkout_choice(self):
        CustomerPaymentMethod.objects.create(
            user=self.customer, method=Order.PaymentMethod.CASH, nickname="Cash", is_default=True
        )
        form = CartCheckoutForm(customer=self.customer)
        choices = {value for value, _label in form.fields["payment_method"].choices}
        self.assertEqual(choices, {Order.PaymentMethod.CASH, Order.PaymentMethod.CARD})

    def test_missing_checkout_address_fields_are_reported(self):
        self._add_product(self.product_one, requested_size="200 × 90 cm")
        response = self.client.post(reverse("cart_checkout"), {
            "customer_name": "Basket Customer", "phone": "01012345678", "email": "basket@example.com",
            "payment_method": Order.PaymentMethod.CASH,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose a governorate.")
        self.assertContains(response, "Choose an area inside the selected governorate.")
        self.assertContains(response, "Enter the street name or address details.")
        self.assertFalse(Order.objects.filter(customer=self.customer).exists())


class RoleSeparatedNavigationTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="store_customer", password="Strong-Test-Password-931!"
        )
        self.staff = User.objects.create_user(
            username="factory_staff", password="Strong-Test-Password-932!", is_staff=True
        )
        AccountProfile.objects.create(user=self.staff, staff_role=AccountProfile.StaffRole.ORDERS)
        self.owner = User.objects.create_superuser(
            username="system_owner", email="owner@example.com", password="Strong-Test-Password-933!"
        )

    def test_public_header_has_no_staff_or_admin_links(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Furniture")
        self.assertContains(response, "Discover your style")
        self.assertNotContains(response, "Factory Dashboard")
        self.assertNotContains(response, "Staff Login")
        self.assertNotContains(response, "System Administration")

    def test_customer_header_only_shows_customer_workspace(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "My orders")
        self.assertNotContains(response, "Factory Dashboard")
        self.assertNotContains(response, "System Administration")
        self.assertNotContains(response, "EMPLOYEE PORTAL")

    def test_staff_header_shows_staff_workspace_not_owner_console(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Orders")
        self.assertContains(response, "STAFF WORKSPACE")
        self.assertNotContains(response, "Support queue")
        self.assertNotContains(response, "Products")
        self.assertNotContains(response, "System Administration")
        self.assertNotContains(response, "OWNER CONSOLE")
        self.assertNotContains(response, "My orders")

    def test_owner_header_has_owner_controls_and_all_workspaces(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Website settings")
        self.assertContains(response, "Owner dashboard")
        self.assertContains(response, "Products")
        self.assertContains(response, "Support")
        self.assertNotContains(response, "My orders")

    def test_legacy_staff_login_route_redirects_to_unified_login(self):
        response = self.client.get(reverse("staff_login"))
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)

    def test_staff_account_can_use_unified_login_and_is_redirected_by_role(self):
        response = self.client.post(reverse("login"), {
            "username": "factory_staff", "password": "Strong-Test-Password-932!"
        })
        self.assertRedirects(response, reverse("site_admin_orders"), fetch_redirect_response=False)
        self.assertEqual(str(self.client.session.get("_auth_user_id")), str(self.staff.pk))

    def test_customer_account_uses_the_same_login_page(self):
        response = self.client.post(reverse("login"), {
            "username": "store_customer", "password": "Strong-Test-Password-931!"
        })
        self.assertRedirects(response, reverse("my_orders"), fetch_redirect_response=False)

    def test_customer_cannot_access_factory_dashboard(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("factory_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("staff_login")))

    def test_staff_without_model_permissions_does_not_see_admin_action_links(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("factory_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("site_admin_orders"))

    def test_legacy_staff_portal_route_preserves_next_parameter(self):
        target = reverse("factory_dashboard")
        response = self.client.get(reverse("staff_login"), {"next": target})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
        self.assertIn("next=", response.url)

    def test_owner_uses_unified_login_and_is_redirected_to_manager_console(self):
        response = self.client.post(reverse("login"), {
            "username": "system_owner", "password": "Strong-Test-Password-933!"
        })
        self.assertRedirects(response, reverse("manager_dashboard"), fetch_redirect_response=False)


class LimitedEmployeePermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="permission_owner", email="permission-owner@example.com",
            password="Strong-Permission-Password-201!",
        )
        self.order_employee = User.objects.create_user(
            username="order_operator", password="Strong-Permission-Password-202!", is_staff=True,
        )
        AccountProfile.objects.create(user=self.order_employee, staff_role=AccountProfile.StaffRole.ORDERS)
        self.support_employee = User.objects.create_user(
            username="support_operator", password="Strong-Permission-Password-203!", is_staff=True,
        )
        AccountProfile.objects.create(user=self.support_employee, staff_role=AccountProfile.StaffRole.SUPPORT)
        self.catalogue_employee = User.objects.create_user(
            username="catalogue_operator", password="Strong-Permission-Password-204!", is_staff=True,
        )
        AccountProfile.objects.create(user=self.catalogue_employee, staff_role=AccountProfile.StaffRole.CATALOGUE)
        category = Category.objects.create(name="Permission test category")
        self.product = Product.objects.create(stock_quantity=10, category=category, name="Permission test product", price="1000.00")
        self.order = Order.objects.create(
            customer=None, customer_name="Order Test Customer", phone="01012345678", address="Test street",
        )
        OrderItem.objects.create(order=self.order, product=self.product, quantity=1, unit_price=self.product.price)

    def test_order_employee_can_view_order_and_send_customer_message(self):
        self.client.force_login(self.order_employee)
        response = self.client.get(reverse("site_admin_order_detail", kwargs={"pk": self.order.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Limited employee permission")
        self.assertNotContains(response, "Full order control")
        response = self.client.post(reverse("site_admin_order_detail", kwargs={"pk": self.order.pk}), {
            "action": "message", "body": "Your order is being reviewed by the factory.",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.order.messages.filter(body__icontains="being reviewed").exists())

    def test_order_employee_can_update_factory_decision_but_not_order_details(self):
        self.client.force_login(self.order_employee)
        response = self.client.post(reverse("site_admin_order_detail", kwargs={"pk": self.order.pk}), {
            "action": "decision", "status": Order.Status.CONFIRMED,
        })
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CONFIRMED)
        forbidden = self.client.post(reverse("site_admin_order_detail", kwargs={"pk": self.order.pk}), {
            "action": "update", "customer_name": "Employee changed the customer name",
        })
        self.assertEqual(forbidden.status_code, 403)
        self.order.refresh_from_db()
        self.assertEqual(self.order.customer_name, "Order Test Customer")

    def test_employee_workspaces_are_separated_on_the_server(self):
        self.client.force_login(self.support_employee)
        self.assertEqual(self.client.get(reverse("support_queue")).status_code, 200)
        self.assertEqual(self.client.get(reverse("site_admin_orders")).status_code, 403)
        self.client.force_login(self.catalogue_employee)
        self.assertEqual(self.client.get(reverse("site_admin_products")).status_code, 200)
        self.assertEqual(self.client.get(reverse("site_admin_accounts")).status_code, 403)
        self.assertEqual(self.client.get(reverse("site_admin_content")).status_code, 403)

    def test_account_form_never_creates_a_third_full_administrator(self):
        User.objects.create_superuser(
            username="second_permission_owner", email="second-permission-owner@example.com",
            password="Strong-Permission-Password-205!",
        )
        form = SiteAccountCreateForm(data={
            "username": "third_permission_owner", "email": "third-owner@example.com", "phone": "01012345679",
            "account_type": "administrator", "employee_role": "",
            "password1": "Strong-Permission-Password-206!", "password2": "Strong-Permission-Password-206!",
        })
        self.assertFalse(form.is_valid())
        self.assertFalse(User.objects.filter(username="third_permission_owner").exists())

    def test_owner_can_manage_all_three_employee_workspaces(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("manager_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("site_admin_accounts")).status_code, 200)
        self.assertEqual(self.client.get(reverse("site_admin_content")).status_code, 200)


class OrderEditingAndDimensionsTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(username="edit_customer", password="Strong-Edit-Password-991!")
        self.other_customer = User.objects.create_user(username="other_edit_customer", password="Strong-Edit-Password-992!")
        category = Category.objects.create(name="Dining Table")
        self.product = Product.objects.create(stock_quantity=10, 
            category=category, name="Dining Table Edit", style=Product.Style.MODERN,
            wood_type=Product.WoodType.MDF, price="2500.00",
            available_colors="Oak, Walnut", available_wood_types="Oak, MDF",
            standard_sizes="120x80, 140x80, 160x90",
        )
        edit_governorate = Governorate.objects.create(name_ar="محافظة التعديل", name_en="Edit Governorate")
        edit_district = District.objects.create(governorate=edit_governorate, name_ar="منطقة التعديل", name_en="Edit District")
        self.order = Order.objects.create(
            customer=self.customer, customer_name="Edit Customer", phone="01012345678",
            email="", address="Original delivery address", status=Order.Status.NEW,
            governorate=edit_governorate, district=edit_district,
        )
        from .models import OrderItem
        self.item = OrderItem.objects.create(
            order=self.order, product=self.product, quantity=1, unit_price=self.product.price,
            requested_color="Oak", requested_wood_type="Oak", requested_size="Standard: 120 × 80 cm",
            requested_length_cm=120, requested_width_cm=80,
        )

    def test_customer_can_edit_order_and_set_exact_custom_dimensions(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("order_edit", kwargs={"pk": self.order.pk}), {
            "customer_name": "Edit Customer", "phone": "01012345678", "alternative_phone": "",
            "email": "", "address": "Updated address", "governorate": str(self.order.governorate_id),
            "district": str(self.order.district_id), "quantity": "2",
            "requested_color": "Walnut", "requested_wood_type": "MDF",
            "dimension_mode": "custom", "standard_size": "", "length_cm": "137",
            "width_cm": "68", "customization_notes": "More drawer space",
            "payment_method": Order.PaymentMethod.CASH,
        })
        self.assertRedirects(response, reverse("order_detail", kwargs={"pk": self.order.pk}), fetch_redirect_response=False)
        self.order.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(self.order.address, "Updated address")
        self.assertEqual(self.item.quantity, 2)
        self.assertEqual(str(self.item.requested_length_cm), "137.00")
        self.assertEqual(str(self.item.requested_width_cm), "68.00")
        self.assertEqual(self.item.requested_size, "Custom: 137 × 68 cm")
        self.assertEqual(self.item.requested_color, "Walnut")

    def test_factory_confirmation_locks_customer_edits_immediately(self):
        self.client.force_login(self.customer)
        self.order.status = Order.Status.CONFIRMED
        self.order.save()
        response = self.client.get(reverse("order_edit", kwargs={"pk": self.order.pk}))
        self.assertRedirects(response, reverse("order_detail", kwargs={"pk": self.order.pk}), fetch_redirect_response=False)

    def test_customer_cannot_edit_after_production_starts_or_order_is_paid(self):
        self.client.force_login(self.customer)
        for status in (Order.Status.IN_PRODUCTION, Order.Status.QUALITY_CHECK, Order.Status.READY):
            self.order.status = status
            self.order.payment_status = Order.PaymentStatus.UNPAID
            self.order.save()
            response = self.client.get(reverse("order_edit", kwargs={"pk": self.order.pk}))
            self.assertRedirects(response, reverse("order_detail", kwargs={"pk": self.order.pk}), fetch_redirect_response=False)
        self.order.status = Order.Status.NEW
        self.order.payment_status = Order.PaymentStatus.PAID
        self.order.save()
        response = self.client.get(reverse("order_edit", kwargs={"pk": self.order.pk}))
        self.assertRedirects(response, reverse("order_detail", kwargs={"pk": self.order.pk}), fetch_redirect_response=False)

    def test_paid_order_rejects_direct_post_and_preserves_saved_values(self):
        self.client.force_login(self.customer)
        self.order.payment_status = Order.PaymentStatus.PAID
        self.order.save(update_fields=["payment_status", "updated_at"])
        original_address = self.order.address
        original_quantity = self.item.quantity
        response = self.client.post(reverse("order_edit", kwargs={"pk": self.order.pk}), {
            "customer_name": "Tampered Name", "phone": "01099999999", "alternative_phone": "",
            "email": "", "address": "Tampered address", "quantity": "9",
            "requested_color": "Walnut", "requested_wood_type": "MDF",
            "dimension_mode": "custom", "standard_size": "", "length_cm": "200",
            "width_cm": "100", "customization_notes": "Unauthorized update",
            "payment_method": Order.PaymentMethod.CASH,
        })
        self.assertRedirects(response, reverse("order_detail", kwargs={"pk": self.order.pk}), fetch_redirect_response=False)
        self.order.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(self.order.address, original_address)
        self.assertEqual(self.item.quantity, original_quantity)
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.PAID)

    def test_customer_edit_closes_on_carrier_handoff_not_assignment_alone(self):
        # An order still pending factory confirmation remains editable when a carrier
        # is merely assigned; the actual dispatch also changes it to Confirmed/locked.
        self.order.payment_status = Order.PaymentStatus.UNPAID
        self.order.save()
        shipment = Shipment.objects.create(order=self.order, status=Shipment.Status.ASSIGNED)
        self.assertTrue(self.order.can_customer_edit, "Assignment alone is not carrier hand-off.")
        shipment.status = Shipment.Status.PICKED_UP
        from django.utils import timezone
        shipment.dispatched_at = timezone.now()
        shipment.save()
        self.order.refresh_from_db()
        self.assertFalse(self.order.can_customer_edit, "A physically dispatched order must be locked.")

    def test_another_customer_cannot_edit_an_order(self):
        self.client.force_login(self.other_customer)
        response = self.client.get(reverse("order_edit", kwargs={"pk": self.order.pk}))
        self.assertEqual(response.status_code, 404)

    def test_standard_size_presets_can_be_set_by_factory_admin(self):
        self.assertEqual(self.product.standard_size_list, ["120 × 80 cm", "140 × 80 cm", "160 × 90 cm"])

    def test_edit_form_displays_standard_and_custom_dimension_controls(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("order_edit", kwargs={"pk": self.order.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-step="-1"')
        self.assertContains(response, "Length (cm)")
        self.assertContains(response, "Width (cm)")
        self.assertContains(response, "Choose your dimensions")


    def test_customer_edit_is_closed_after_payment_or_production(self):
        customer = User.objects.create_user(username="edit_lock_customer", password="Strong-Edit-Password-123!")
        category = Category.objects.create(name="Lock test category")
        product = Product.objects.create(stock_quantity=10, category=category, name="Lock test item", price="500.00")
        order = Order.objects.create(
            customer=customer, customer_name="Edit Lock Customer", phone="01000000000",
            address="Test address", status=Order.Status.NEW, payment_status=Order.PaymentStatus.UNPAID,
        )
        OrderItem.objects.create(order=order, product=product, quantity=1, unit_price=product.price)
        self.client.force_login(customer)
        self.assertTrue(order.can_customer_edit)
        order.status = Order.Status.CONFIRMED
        order.save(update_fields=["status", "updated_at"])
        self.assertFalse(order.can_customer_edit, "Factory confirmation must lock customer changes immediately.")
        paid_order = Order.objects.get(pk=order.pk)
        paid_order.payment_status = Order.PaymentStatus.PAID
        paid_order.save(update_fields=["payment_status", "updated_at"])
        self.assertFalse(paid_order.can_customer_edit)
        response = self.client.get(reverse("order_edit", kwargs={"pk": paid_order.pk}))
        self.assertRedirects(response, reverse("order_detail", kwargs={"pk": paid_order.pk}), fetch_redirect_response=False)
        paid_order.payment_status = Order.PaymentStatus.UNPAID
        paid_order.status = Order.Status.IN_PRODUCTION
        paid_order.save(update_fields=["payment_status", "status", "updated_at"])
        self.assertFalse(paid_order.can_customer_edit)


class CustomerDesignAssistantTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Dining Table")
        self.product = Product.objects.create(stock_quantity=10, 
            category=self.category, name="Customer Design Table", style=Product.Style.MODERN,
            wood_type=Product.WoodType.MDF, price="3000.00",
            available_colors="Oak, Walnut", available_wood_types="Oak, MDF",
            standard_sizes="120x80, 140x80, 160x90", is_active=True, is_available=True,
        )

    def test_standard_size_is_limited_to_selected_catalogue_category(self):
        form = DesignIdeaForm({
            "furniture_type": str(self.category.pk), "dimension_mode": "standard",
            "standard_size": "140 × 80 cm", "style": "", "color": "", "wood_type": "",
            "budget_range": "", "custom_budget": "", "description": "",
            "length_cm": "", "width_cm": "",
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["dimensions"], "Standard: 140 × 80 cm")
        self.assertIn("Requested dimensions: Standard: 140 × 80 cm", form.build_request_summary())

    def test_custom_size_requires_length_and_width(self):
        form = DesignIdeaForm({
            "furniture_type": str(self.category.pk), "dimension_mode": "custom",
            "standard_size": "", "style": "", "color": "", "wood_type": "",
            "budget_range": "", "custom_budget": "", "description": "",
            "length_cm": "137", "width_cm": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("width_cm", form.errors)


    def test_custom_size_requires_both_values_when_empty(self):
        form = DesignIdeaForm({
            "furniture_type": str(self.category.pk), "dimension_mode": "custom",
            "standard_size": "", "style": "", "color": "", "wood_type": "",
            "budget_range": "", "custom_budget": "", "description": "A storage table",
            "length_cm": "", "width_cm": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("length_cm", form.errors)
        self.assertIn("width_cm", form.errors)

    def test_size_choices_come_only_from_factory_catalogue_and_default_to_no_assumption(self):
        form = DesignIdeaForm()
        self.assertEqual(form["dimension_mode"].value(), "")
        self.assertTrue(form.size_options_by_category[str(self.category.pk)])
        self.assertEqual(form.size_options_by_category[str(self.category.pk)], ["120 × 80 cm", "140 × 80 cm", "160 × 90 cm"])
        response_html = self.client.get(reverse("design_assistant")).content.decode()
        self.assertIn('data-size-preset-panel', response_html)
        self.assertNotIn('data-size-preset-panel hidden', response_html)
        self.assertIn('data-size-custom-panel hidden', response_html)

    def test_customer_can_send_custom_design_for_quote_without_a_price(self):
        customer = User.objects.create_user(username="custom_quote_customer", password="Strong-Quote-Password-77!")
        design_request = DesignRequest.objects.create(
            customer=customer, prompt="Furniture type: Dining Table\nRequested dimensions: Custom: 137 × 68 cm",
            category_label=self.category.name, requested_style=Product.Style.MODERN,
            requested_color="oak", requested_wood_type=Product.WoodType.MDF,
            dimensions="Custom: 137 × 68 cm", status=DesignRequest.Status.UNAVAILABLE,
        )
        session = self.client.session
        session["last_design_request_id"] = design_request.pk
        session["design_idea"] = design_request.prompt
        session["design_form_data"] = {"dimensions": design_request.dimensions}
        session["design_preferences"] = {"category_label": self.category.name}
        session.save()
        self.client.force_login(customer)
        response = self.client.post(reverse("design_assistant"), {"action": "submit_custom", "selected_image_id": ""})
        self.assertRedirects(response, reverse("my_custom_designs"), fetch_redirect_response=False)
        custom = CustomDesignOrder.objects.get(customer=customer, design_request=design_request)
        self.assertEqual(custom.status, CustomDesignOrder.Status.SUBMITTED)
        self.assertIsNone(custom.quoted_price)
        self.assertEqual(custom.dimensions, "Custom: 137 × 68 cm")
        self.assertEqual(self.client.get(reverse("my_custom_designs")).status_code, 200)

    def test_custom_design_quote_history_is_private_and_quote_can_be_accepted(self):
        customer = User.objects.create_user(username="quote_owner", password="Strong-Quote-Password-78!")
        stranger = User.objects.create_user(username="quote_stranger", password="Strong-Quote-Password-79!")
        quote = CustomDesignOrder.objects.create(
            customer=customer, prompt="Private custom wardrobe idea", category_label="Wardrobe",
            status=CustomDesignOrder.Status.QUOTED, quoted_price="12750.00",
        )
        self.client.force_login(stranger)
        private_response = self.client.get(reverse("my_custom_designs"))
        self.assertNotContains(private_response, "Private custom wardrobe idea")
        self.client.force_login(customer)
        response = self.client.post(reverse("my_custom_designs"), {
            "request_id": quote.pk, "action": "accept_quote",
        })
        self.assertRedirects(response, reverse("my_custom_designs"), fetch_redirect_response=False)
        quote.refresh_from_db()
        self.assertEqual(quote.status, CustomDesignOrder.Status.ACCEPTED)

    def test_page_is_customer_facing_and_has_no_internal_engine_copy(self):
        response = self.client.get(reverse("design_assistant"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Standard size (length × width)")
        self.assertContains(response, "data-size-custom-panel")
        self.assertContains(response, "data-size-preset-panel")
        self.assertNotContains(response, "HOW IT WORKS")
        self.assertNotContains(response, "Stable Diffusion")
        self.assertNotContains(response, "Free catalogue matching is ready")
        self.assertNotContains(response, "Extra comments or special requests")


class CustomerProfileAndAvailabilityTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="profile_customer", password="Strong-Profile-Password-301!", email="profile@example.com"
        )
        self.other_customer = User.objects.create_user(
            username="profile_other", password="Strong-Profile-Password-302!"
        )
        category = Category.objects.create(name="Living Room")
        self.product = Product.objects.create(stock_quantity=10, 
            category=category, name="Profile Sofa", style=Product.Style.MODERN,
            wood_type=Product.WoodType.MDF, price="4800.00",
            available_colors="Beige, Green", available_wood_types="Beech, MDF",
            standard_sizes="180x85, 220x90", is_available=True,
        )

    def test_guest_sees_one_account_dropdown_with_sign_in_and_sign_up(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "WELCOME TO WOODFLOW")
        self.assertContains(response, "Sign in")
        self.assertContains(response, "Sign up")
        self.assertNotContains(response, "nav-login-action")
        self.assertNotContains(response, "nav-register-action")

    def test_profile_has_private_addresses_and_payment_preferences(self):
        self.client.force_login(self.customer)
        address = CustomerAddress.objects.create(
            user=self.customer, label="Home", recipient_name="Profile Customer", phone="01022223333",
            street_address="8 Example Street", area="Smouha", city="Alexandria", is_default=True,
        )
        CustomerAddress.objects.create(
            user=self.other_customer, label="Secret", recipient_name="Other", phone="01000000000",
            street_address="Private Street", city="Cairo", is_default=True,
        )
        response = self.client.get(reverse("customer_profile"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "8 Example Street")
        self.assertNotContains(response, "Private Street")

        response = self.client.post(reverse("customer_profile"), {
            "action": "save_payment", "method": Order.PaymentMethod.CASH,
            "nickname": "Cash on delivery", "is_default": "on",
        })
        self.assertRedirects(response, reverse("customer_profile"), fetch_redirect_response=False)
        preference = CustomerPaymentMethod.objects.get(user=self.customer, method=Order.PaymentMethod.CASH)
        self.assertTrue(preference.is_default)
        self.assertFalse(hasattr(preference, "card_number"))

    def test_checkout_uses_default_saved_address_as_shortcut(self):
        CustomerAddress.objects.create(
            user=self.customer, label="Home", recipient_name="Profile Customer", phone="01022223333",
            street_address="8 Example Street", building_number="4", floor_number="2",
            area="Smouha", city="Alexandria", delivery_instructions="Next to the pharmacy", is_default=True,
        )
        self.client.force_login(self.customer)
        self.client.post(reverse("cart_add", kwargs={"product_id": self.product.pk}), {
            "quantity": "1", "requested_style": self.product.style_list[0],
            "requested_color": "Beige", "requested_wood_type": "Beech",
            "requested_size": self.product.standard_size_list[0],
        })
        response = self.client.get(reverse("cart_checkout"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-saved-address-select")
        self.assertContains(response, "Building / house number")
        self.assertContains(response, "Floor number")
        self.assertContains(response, "saved-addresses-data")

    def test_customer_cannot_request_a_color_no_longer_offered(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("product_customize", kwargs={"slug": self.product.slug}), {
            "quantity": "1", "requested_style": self.product.style_list[0],
            "requested_color": "Purple", "requested_wood_type": "MDF",
            "dimension_mode": "factory", "requested_size": self.product.standard_size_list[0],
        }, follow=True)
        self.assertFalse(Order.objects.filter(customer=self.customer).exists())
        self.assertFalse(self.client.session.get("woodflow_cart"))
        self.assertContains(response, "Choose a colour from the options provided by the factory.")

    def test_unavailable_product_cannot_be_ordered(self):
        self.product.is_available = False
        self.product.save()
        self.client.force_login(self.customer)
        response = self.client.get(reverse("order_create", kwargs={"slug": self.product.slug}))
        self.assertEqual(response.status_code, 404)

    def test_order_edit_rejects_color_removed_from_current_product_options(self):
        self.client.force_login(self.customer)
        order = Order.objects.create(
            customer=self.customer, customer_name="Profile Customer", phone="01022223333",
            address="8 Example Street", status=Order.Status.NEW,
        )
        from .models import OrderItem
        OrderItem.objects.create(
            order=order, product=self.product, quantity=1, unit_price=self.product.price,
            requested_style=self.product.style_list[0], requested_color="Green", requested_wood_type="MDF",
            requested_size="Standard: 180 × 85 cm", requested_length_cm=180, requested_width_cm=85,
        )
        self.product.available_colors = "Beige"
        self.product.save()
        response = self.client.post(reverse("order_edit", kwargs={"pk": order.pk}), {
            "customer_name": "Profile Customer", "phone": "01022223333", "alternative_phone": "",
            "email": "", "address": "8 Example Street", "building_number": "", "floor_number": "",
            "apartment_number": "", "delivery_area": "Smouha", "delivery_city": "Alexandria",
            "delivery_instructions": "", "saved_address": "", "save_address_book": "",
            "address_label": "Home", "quantity": "1", "requested_style": self.product.style_list[0],
            "requested_color": "Green", "requested_wood_type": "MDF", "dimension_mode": "standard",
            "standard_size": "180 × 85 cm", "length_cm": "", "width_cm": "",
            "customization_notes": "", "payment_method": Order.PaymentMethod.CASH,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a valid choice")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.NEW)

    def test_profile_actions_cannot_change_another_users_address(self):
        other_address = CustomerAddress.objects.create(
            user=self.other_customer, label="Private", recipient_name="Other", phone="01000000000",
            street_address="Private Street", city="Cairo", is_default=True,
        )
        self.client.force_login(self.customer)
        response = self.client.post(reverse("customer_profile"), {
            "action": "delete_address", "address_id": other_address.pk,
        })
        self.assertEqual(response.status_code, 404)
        self.assertTrue(CustomerAddress.objects.filter(pk=other_address.pk).exists())


class LocalDesignLibraryTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Bedroom")
        self.product = Product.objects.create(stock_quantity=10, 
            category=self.category, name="Sample Wardrobe", style=Product.Style.MODERN,
            wood_type=Product.WoodType.MDF, price="4500.00",
            available_colors="Walnut", available_wood_types="MDF",
            standard_sizes="120x60, 160x60", is_active=True, is_available=True,
        )
        self.image = DesignLibraryImage.objects.create(
            title="Modern walnut wardrobe", category=self.category, product_type="wardrobe",
            style="modern", color_tags="brown, walnut", material_tags="MDF, engineered board",
            size_tags="120x60, 160x60", tags="wardrobe, bedroom, walnut storage",
            image_url="https://example.com/library/wardrobe.jpg", is_active=True,
        )

    def test_design_search_uses_real_library_records_without_generation_controls(self):
        post_data = {
            "action": "search", "furniture_type": str(self.category.pk),
            "style": Product.Style.MODERN, "color": "brown", "wood_type": Product.WoodType.MDF,
            "budget_range": "10000", "custom_budget": "", "dimension_mode": "custom",
            "standard_size": "", "length_cm": "140", "width_cm": "60",
            "description": "A modern wardrobe with a walnut finish",
        }
        response = self.client.post("/design-assistant/", post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Modern walnut wardrobe")
        self.assertContains(response, "No new images are generated")
        self.assertNotContains(response, "Generate 3 AI design ideas")

    def test_empty_design_library_is_handled_without_fabricated_images(self):
        DesignLibraryImage.objects.update(is_active=False)
        post_data = {
            "action": "search", "furniture_type": str(self.category.pk),
            "style": Product.Style.MODERN, "color": "brown", "wood_type": Product.WoodType.MDF,
            "budget_range": "10000", "custom_budget": "", "dimension_mode": "custom",
            "standard_size": "", "length_cm": "140", "width_cm": "60",
            "description": "A modern wardrobe with a walnut finish",
        }
        response = self.client.post("/design-assistant/", post_data, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No matching photo is available yet")
        self.assertNotContains(response, "ai-generation-panel")


class OperationsLocationsLibraryAndSupportTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="support_customer", email="support-customer@example.com",
            password="Strong-Support-Password-123!",
        )
        self.other_customer = User.objects.create_user(
            username="other_support_customer", email="other-customer@example.com",
            password="Strong-Support-Password-124!",
        )
        self.staff = User.objects.create_user(
            username="support_staff", email="support-staff@example.com",
            password="Strong-Support-Password-125!", is_staff=True,
        )
        AccountProfile.objects.create(user=self.staff, staff_role=AccountProfile.StaffRole.SUPPORT)
        self.manager = User.objects.create_superuser(
            username="support_manager", email="support-manager@example.com",
            password="Strong-Support-Password-126!",
        )
        self.governorate = Governorate.objects.create(name_ar="محافظة الدعم", name_en="Support Test Governorate")
        self.district = District.objects.create(
            governorate=self.governorate, name_ar="منطقة الدعم", name_en="Support Test District",
        )
        other_gov = Governorate.objects.create(name_ar="محافظة أخرى", name_en="Other Test Governorate")
        self.other_district = District.objects.create(
            governorate=other_gov, name_ar="منطقة أخرى", name_en="Other Test District",
        )
        self.order = Order.objects.create(
            customer=self.customer, customer_name="Support Customer", phone="01012345678",
            address="Test Street", governorate=self.governorate, district=self.district,
            status=Order.Status.IN_PRODUCTION,
        )

    def test_email_login_works_and_routes_to_the_account_workspace(self):
        response = self.client.post(reverse("login"), {
            "username": "SUPPORT-CUSTOMER@example.com",
            "password": "Strong-Support-Password-123!",
        })
        self.assertRedirects(response, reverse("my_orders"), fetch_redirect_response=False)
        self.assertEqual(str(self.client.session.get("_auth_user_id")), str(self.customer.pk))

    def test_location_endpoint_only_returns_districts_from_selected_governorate(self):
        response = self.client.get(reverse("location_districts"), {"governorate_id": self.governorate.pk})
        self.assertEqual(response.status_code, 200)
        names = {row["name_en"] for row in response.json()["results"]}
        self.assertIn(self.district.name_en, names)
        self.assertNotIn(self.other_district.name_en, names)

    def test_cross_governorate_district_is_rejected_by_order_validation(self):
        self.order.district = self.other_district
        with self.assertRaises(Exception):
            self.order.full_clean()

    def test_chatbot_faq_is_database_driven(self):
        FAQEntry.objects.create(
            question="Shipping time question", answer="The factory confirms delivery timing after review.",
            keywords="delivery timing, shipping window", priority=10,
        )
        response = self.client.post(reverse("chatbot_message"), {"message": "What is the shipping window?"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("delivery timing", response.json()["message"])

    def test_non_suggested_active_faq_is_available_in_remaining_questions(self):
        faq = FAQEntry.objects.create(
            question="Non-suggested policy question", answer="Saved policy answer.",
            question_en="Non-suggested policy question", question_ar="سؤال سياسة إضافي",
            answer_en="Saved policy answer.", answer_ar="إجابة السياسة المحفوظة.",
            is_active=True, show_suggested=False,
        )
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'data-faq-id="{faq.pk}"')
        self.assertContains(response, "wf-chat-remaining-faq-list")

    def test_chatbot_does_not_disclose_another_customers_order_status(self):
        self.client.cookies["woodflow_language"] = "ar"
        self.client.force_login(self.other_customer)
        response = self.client.post(reverse("chatbot_message"), {
            "message": f"Where is my order? {self.order.order_number}",
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("مرحلة التصنيع", response.json()["message"])
        self.assertIn("مش لاقي أوردر", response.json()["message"])

    def test_support_request_is_persisted_and_notifies_staff(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("support_create_ticket"), {
            "customer_name": "Support Customer", "phone": "01012345678",
            "email": "support-customer@example.com", "order_reference": self.order.order_number,
            "ticket_type": "order", "subject": "Need order update", "description": "Please help with my order.",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        ticket = SupportTicket.objects.get(ticket_number=response.json()["ticket_number"])
        self.assertEqual(ticket.customer, self.customer)
        self.assertEqual(ticket.order, self.order)
        self.assertTrue(SiteNotification.objects.filter(user=self.staff, title="طلب دعم جديد").exists())
        self.assertTrue(ticket.events.filter(event_type="created").exists())

    def test_staff_can_claim_support_then_escalate_to_manager(self):
        ticket = SupportTicket.objects.create(
            customer=self.customer, customer_name="Support Customer", phone="01012345678",
            email="support-customer@example.com", order=self.order,
            order_reference=self.order.order_number, ticket_type=SupportTicket.TicketType.ORDER,
            subject="Factory delay", description="Customer requests an update.",
        )
        self.client.force_login(self.staff)
        claim_response = self.client.post(reverse("support_claim_ticket", kwargs={"pk": ticket.pk}))
        self.assertEqual(claim_response.status_code, 302)
        ticket.refresh_from_db()
        self.assertEqual(ticket.assigned_to, self.staff)
        self.assertEqual(ticket.status, SupportTicket.Status.ASSIGNED)

        update_response = self.client.post(reverse("support_update_ticket", kwargs={"pk": ticket.pk}), {
            "status": SupportTicket.Status.IN_PROGRESS, "internal_note": "Checked production schedule.",
        })
        self.assertEqual(update_response.status_code, 302)
        self.assertTrue(ticket.notes.exists())

        escalate_response = self.client.post(reverse("support_escalate_ticket", kwargs={"pk": ticket.pk}), {
            "escalation_reason": "The delay needs a management decision; staff checked the production schedule.",
        })
        self.assertEqual(escalate_response.status_code, 302)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, SupportTicket.Status.ESCALATED)
        self.assertTrue(SiteNotification.objects.filter(user=self.manager, title="طلب دعم تم تصعيده").exists())

        # Escalated requests are reserved for the manager until they return the case to staff.
        forbidden = self.client.get(reverse("support_ticket_detail", kwargs={"pk": ticket.pk}))
        self.assertEqual(forbidden.status_code, 403)
        self.client.force_login(self.manager)
        visible = self.client.get(reverse("support_ticket_detail", kwargs={"pk": ticket.pk}))
        self.assertEqual(visible.status_code, 200)

    def test_design_questions_can_be_added_without_editing_template_or_code(self):
        DesignQuestion.objects.create(
            field_key="room_priority", question_text="What is your room priority?",
            help_text="Choose the most important feature.", question_type=DesignQuestion.QuestionType.SINGLE,
            mapping=DesignQuestion.Mapping.CUSTOM, sort_order=15, is_active=True,
        )
        response = self.client.get(reverse("design_assistant"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "What is your room priority?")

    def test_manager_can_open_management_console_but_staff_cannot(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("manager_dashboard")).status_code, 302)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("manager_dashboard")).status_code, 200)


class WoodFlowCancellationAndOrderWorkflowTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="cancel_customer", password="Strong-Cancel-Password-101!"
        )
        self.other_customer = User.objects.create_user(
            username="cancel_other_customer", password="Strong-Cancel-Password-102!"
        )
        self.manager = User.objects.create_superuser(
            username="inventory_manager", email="inventory-manager@example.com",
            password="Strong-Inventory-Password-103!",
        )
        self.order = Order.objects.create(
            customer=self.customer, customer_name="Cancel Customer", phone="01011112222",
            address="Test Street", status=Order.Status.NEW,
        )

    def test_customer_cancellation_records_reason_and_audit_without_deleting_order(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("order_cancel", kwargs={"pk": self.order.pk}), {
            "reason_code": "changed_mind", "other_reason": "",
        })
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertEqual(self.order.cancellation_reason_code, "changed_mind")
        self.assertEqual(self.order.cancelled_by, self.customer)
        self.assertIsNotNone(self.order.cancelled_at)
        self.assertTrue(OrderChangeLog.objects.filter(order=self.order, change_type="customer_cancellation").exists())
        self.assertTrue(Order.objects.filter(pk=self.order.pk).exists())

    def test_factory_confirmed_paid_order_cannot_be_cancelled_by_customer(self):
        self.order.payment_status = Order.PaymentStatus.PAID
        self.order.status = Order.Status.CONFIRMED
        self.order.save(update_fields=["payment_status", "status", "updated_at"])
        self.client.force_login(self.customer)
        self.client.post(reverse("order_cancel", kwargs={"pk": self.order.pk}), {
            "reason_code": "changed_mind", "other_reason": "",
        })
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CONFIRMED)
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.PAID)

    def test_other_cancellation_reason_is_required(self):
        self.client.force_login(self.customer)
        self.client.post(reverse("order_cancel", kwargs={"pk": self.order.pk}), {
            "reason_code": "other", "other_reason": "   ",
        })
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.NEW)
        self.assertFalse(self.order.cancellation_reason)

    def test_cancellation_is_blocked_after_production_or_carrier_handoff(self):
        self.client.force_login(self.customer)
        self.order.status = Order.Status.IN_PRODUCTION
        self.order.save(update_fields=["status", "updated_at"])
        response = self.client.post(reverse("order_cancel", kwargs={"pk": self.order.pk}), {
            "reason_code": "changed_mind", "other_reason": "",
        })
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.IN_PRODUCTION)
        self.order.status = Order.Status.CONFIRMED
        self.order.save(update_fields=["status", "updated_at"])
        shipment = Shipment.objects.create(
            order=self.order, status=Shipment.Status.PICKED_UP,
        )
        response = self.client.post(reverse("order_cancel", kwargs={"pk": self.order.pk}), {
            "reason_code": "changed_mind", "other_reason": "",
        })
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertNotEqual(self.order.status, Order.Status.CANCELLED)
        shipment.refresh_from_db()
        self.assertEqual(shipment.status, Shipment.Status.PICKED_UP)

    def test_order_tracking_uses_real_status_and_prevents_cross_customer_lookup(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("chatbot_message"), {
            "message": f"Track my order {self.order.order_number}",
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("awaiting factory review", response.json()["message"])
        delivered = Order.objects.create(
            customer=self.customer, customer_name="Cancel Customer", phone="01011112222",
            address="Test Street", status=Order.Status.DELIVERED,
        )
        response_delivered = self.client.post(reverse("chatbot_message"), {
            "message": f"Track my order {delivered.order_number}",
        })
        self.assertIn("recorded as delivered", response_delivered.json()["message"])
        self.client.force_login(self.other_customer)
        response_private = self.client.post(reverse("chatbot_message"), {
            "message": f"Track my order {self.order.order_number}",
        })
        self.assertIn("could not find that order code in your account", response_private.json()["message"])
        self.assertNotIn("awaiting factory review", response_private.json()["message"])

    def test_warehouse_routes_are_not_exposed_by_the_website(self):
        with self.assertRaises(Resolver404):
            resolve("/inventory/")



class CustomerPurchaseGateTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(username="buy_customer", password="Strong-Buy-Password-501!")
        category = Category.objects.create(name="Purchase gate category")
        self.product = Product.objects.create(stock_quantity=10, 
            category=category, name="Purchase gate chair", price="1500.00",
            available_colors="Oak, White", available_wood_types="Beech",
            standard_sizes="120x60",
        )

    def test_homepage_hides_category_gallery_for_signed_in_customers(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'class="container wf-home-categories"')

    def test_guest_basket_explains_account_requirement(self):
        response = self.client.get(reverse("cart"), follow=True)
        self.assertContains(response, "Your basket is private to your account")
        self.assertContains(response, "Log in to WoodFlow")

    def test_guest_product_options_require_sign_in(self):
        response = self.client.get(reverse("product_customize", kwargs={"slug": self.product.slug}), follow=True)
        self.assertContains(response, "Please sign in or create a customer account")
        self.assertContains(response, "Log in to WoodFlow")

    def test_guest_checkout_and_legacy_order_endpoint_require_sign_in(self):
        checkout = self.client.get(reverse("cart_checkout"))
        self.assertEqual(checkout.status_code, 302)
        self.assertIn(reverse("login"), checkout.url)
        legacy_order = self.client.get(reverse("order_create", kwargs={"slug": self.product.slug}))
        self.assertEqual(legacy_order.status_code, 302)
        self.assertIn(reverse("login"), legacy_order.url)

    def test_add_to_basket_from_options_returns_to_basket(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("product_customize", kwargs={"slug": self.product.slug}), {
            "quantity": "2", "requested_color": "Oak", "requested_wood_type": "Beech",
            "requested_size": "120 × 60 cm", "dimension_mode": "factory", "length_cm": "", "width_cm": "",
            "customization_notes": "",
        })
        self.assertRedirects(response, reverse("cart"), fetch_redirect_response=False)
        self.assertTrue(self.client.session.get("woodflow_cart"))

    def test_legacy_incomplete_basket_cannot_continue_to_checkout(self):
        self.client.force_login(self.customer)
        session = self.client.session
        session["woodflow_cart"] = {"old-line": {"product_id": self.product.pk, "quantity": 1}}
        session.save()
        response = self.client.get(reverse("cart_checkout"))
        self.assertRedirects(response, reverse("cart"), fetch_redirect_response=False)
        self.assertFalse(Order.objects.filter(customer=self.customer).exists())

    def test_same_product_cannot_be_added_twice_to_the_basket(self):
        self.client.force_login(self.customer)
        payload = {
            "quantity": "1", "requested_color": "Oak", "requested_wood_type": "Beech",
            "requested_size": self.product.standard_size_list[0], "dimension_mode": "factory",
        }
        first = self.client.post(reverse("product_customize", kwargs={"slug": self.product.slug}), payload)
        self.assertRedirects(first, reverse("cart"), fetch_redirect_response=False)
        second = self.client.post(reverse("product_customize", kwargs={"slug": self.product.slug}), payload)
        self.assertRedirects(second, reverse("cart"), fetch_redirect_response=False)
        cart = self.client.session.get("woodflow_cart", {})
        self.assertEqual(len(cart), 1)
        cart_page = self.client.get(reverse("cart"))
        self.assertContains(cart_page, "This product is already in your basket")

    def test_custom_size_requires_both_dimensions_and_factory_mode_rejects_custom_values(self):
        self.client.force_login(self.customer)
        base = {
            "quantity": "1", "requested_color": "Oak", "requested_wood_type": "Beech",
            "dimension_mode": "custom", "length_cm": "120", "width_cm": "",
        }
        response = self.client.post(reverse("product_customize", kwargs={"slug": self.product.slug}), base)
        self.assertRedirects(response, reverse("product_customize", kwargs={"slug": self.product.slug}), fetch_redirect_response=False)
        self.assertFalse(self.client.session.get("woodflow_cart"))
        valid = {**base, "width_cm": "60"}
        response = self.client.post(reverse("product_customize", kwargs={"slug": self.product.slug}), valid)
        self.assertRedirects(response, reverse("cart"), fetch_redirect_response=False)
        line = next(iter(self.client.session.get("woodflow_cart", {}).values()))
        self.assertEqual(line["length_cm"], "120")
        self.assertEqual(line["width_cm"], "60")

    def test_buy_now_from_options_goes_directly_to_checkout(self):
        self.client.force_login(self.customer)
        response = self.client.post(reverse("product_customize", kwargs={"slug": self.product.slug}), {
            "quantity": "1", "requested_color": "Oak", "requested_wood_type": "Beech",
            "requested_size": "120 × 60 cm", "dimension_mode": "factory", "length_cm": "", "width_cm": "",
            "customization_notes": "", "buy_now": "1",
        })
        self.assertRedirects(response, reverse("cart_checkout"), fetch_redirect_response=False)


class FinishedGoodsInventoryTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="stock_customer", password="Strong-Stock-Password-921!"
        )
        self.category = Category.objects.create(name="Stock test category")
        self.product = Product.objects.create(
            category=self.category, name="Stock test cabinet", price="2500.00",
            stock_quantity=3, is_active=True, is_available=True,
        )
        self.order = Order.objects.create(
            customer=self.customer, customer_name="Stock Customer",
            phone="01012345678", email="", address="Stock test address",
        )

    def test_new_order_reserves_stock_and_records_movement(self):
        item = OrderItem.objects.create(
            order=self.order, product=self.product, quantity=2, unit_price="2500.00",
        )
        self.product.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 1)
        self.assertEqual(item.stock_reserved_quantity, 2)
        movement = ProductStockMovement.objects.get(order_item=item)
        self.assertEqual(movement.quantity_change, -2)
        self.assertEqual(movement.balance_after, 1)

    def test_cancelling_unconfirmed_order_releases_reserved_stock_once(self):
        item = OrderItem.objects.create(
            order=self.order, product=self.product, quantity=2, unit_price="2500.00",
        )
        self.order.status = Order.Status.CANCELLED
        self.order.save(update_fields=["status"])
        self.product.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)
        self.assertEqual(item.stock_reserved_quantity, 0)
        self.order.save(update_fields=["status"])
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)

    def test_order_cannot_reserve_more_than_available_stock(self):
        with self.assertRaises(ValidationError):
            OrderItem.objects.create(
                order=self.order, product=self.product, quantity=4, unit_price="2500.00",
            )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)
        self.assertFalse(OrderItem.objects.filter(order=self.order).exists())

    def test_uncounted_legacy_product_cannot_be_ordered_until_factory_enters_stock(self):
        uncounted = Product.objects.create(
            category=self.category, name="Uncounted product", price="500.00", stock_quantity=None,
        )
        self.assertFalse(uncounted.is_in_stock)
        with self.assertRaises(ValidationError):
            OrderItem.objects.create(
                order=self.order, product=uncounted, quantity=1, unit_price="500.00",
            )

    def test_factory_receives_alert_when_order_takes_last_unit(self):
        owner = User.objects.create_superuser(
            username="stock_owner", email="stock-owner@example.com", password="Strong-Owner-Password-921!",
        )
        factory_staff = User.objects.create_user(
            username="stock_factory", password="Strong-Factory-Password-921!", is_staff=True,
        )
        AccountProfile.objects.create(user=factory_staff, staff_role=AccountProfile.StaffRole.CATALOGUE)
        self.product.stock_quantity = 1
        self.product.save(update_fields=["stock_quantity"])
        with self.captureOnCommitCallbacks(execute=True):
            item = OrderItem.objects.create(
                order=self.order, product=self.product, quantity=1, unit_price="2500.00",
            )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 0)
        self.assertTrue(SiteNotification.objects.filter(user=owner, kind="stock").exists())
        self.assertTrue(SiteNotification.objects.filter(user=factory_staff, kind="stock").exists())
        self.assertEqual(item.stock_reserved_quantity, 1)


class DeliveryAreaManagementTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="delivery_owner", email="delivery-owner@example.com",
            password="Strong-Delivery-Owner-921!",
        )
        self.customer = User.objects.create_user(
            username="delivery_customer", password="Strong-Delivery-Customer-921!",
        )
        self.governorate = Governorate.objects.create(
            name_ar="محافظة التغطية", name_en="Coverage Governorate",
        )
        self.area = District.objects.create(
            governorate=self.governorate, name_ar="منطقة للتجربة", name_en="Sample Area",
            is_deliverable=True, delivery_fee="35.00",
        )
        self.address = CustomerAddress.objects.create(
            user=self.customer, recipient_name="Delivery Customer", phone="01012345678",
            governorate=self.governorate, district=self.area, street_address="Test Street",
        )

    def test_owner_can_save_delivery_coverage_and_fees_for_multiple_areas_together(self):
        second_area = District.objects.create(
            governorate=self.governorate, name_ar="منطقة ثانية", name_en="Second Area",
            is_deliverable=True, delivery_fee=None,
        )
        self.client.force_login(self.owner)
        response = self.client.post(reverse("site_admin_delivery_areas"), {
            "action": "bulk_update",
            "area_ids": [str(self.area.pk), str(second_area.pk)],
            f"coverage_{self.area.pk}": "no", f"fee_{self.area.pk}": "",
            f"coverage_{second_area.pk}": "yes", f"fee_{second_area.pk}": "45",
        })
        self.assertRedirects(response, reverse("site_admin_delivery_areas"), fetch_redirect_response=False)
        self.area.refresh_from_db(); second_area.refresh_from_db()
        self.assertFalse(self.area.is_deliverable)
        self.assertIsNone(self.area.delivery_fee)
        self.assertTrue(second_area.is_deliverable)
        self.assertEqual(str(second_area.delivery_fee), "45.00")

    def test_owner_can_save_one_website_content_field_independently(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("site_admin_content"), {
            "save_field": "hero_heading_ar",
            "hero_heading_ar": "عنوان جديد للصفحة الرئيسية",
        })
        self.assertRedirects(response, reverse("site_admin_content"), fetch_redirect_response=False)
        self.assertEqual(SiteContent.objects.get(pk=1).hero_heading_ar, "عنوان جديد للصفحة الرئيسية")

    def test_owner_can_bulk_save_delivery_coverage_and_fees_for_multiple_areas_together(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("site_admin_delivery_areas"), {
            "action": "bulk_delete", "area_ids": [str(self.area.pk)],
        })
        self.assertRedirects(response, reverse("site_admin_delivery_areas"), fetch_redirect_response=False)
        self.area.refresh_from_db()
        self.address.refresh_from_db()
        self.assertFalse(self.area.is_active)
        self.assertFalse(self.area.is_deliverable)
        self.assertIsNone(self.area.delivery_fee)
        self.assertEqual(self.address.district_id, self.area.pk)
        response_after = self.client.get(reverse("site_admin_delivery_areas"))
        self.assertNotContains(response_after, "Sample Area")
