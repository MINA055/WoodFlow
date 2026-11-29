import re
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone
from .models import (
    AccountProfile, Category, CustomerAddress, CustomerPaymentMethod, District, DesignOption, DesignQuestion,
    Governorate, Order, OrderItem, Product,
)


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    """Unified login that accepts a unique email address and legacy usernames."""
    username = forms.CharField(
        label="Email address or username",
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username", "class": "form-control"}),
    )

    def clean(self):
        identifier = (self.cleaned_data.get("username") or "").strip()
        if identifier and "@" in identifier:
            matches = get_user_model().objects.filter(email__iexact=identifier, is_active=True)
            if matches.count() == 1:
                self.cleaned_data["username"] = matches.first().get_username()
            elif matches.count() > 1:
                self.add_error("username", ValidationError("More than one account uses this email. Please contact the administrator."))
                return self.cleaned_data
        return super().clean()


class CustomerRegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True, label="Email address")
    phone = forms.CharField(max_length=30, required=True, label="Mobile number")

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account already uses this email address.")
        return email

    def clean_phone(self):
        phone = re.sub(r"[\s-]", "", self.cleaned_data["phone"])
        if len(re.sub(r"\D", "", phone)) < 7:
            raise forms.ValidationError("Enter a valid mobile number.")
        return phone

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username"
        self.fields["password1"].label = "Password"
        self.fields["password2"].label = "Confirm password"
        self.fields["username"].help_text = "Choose a username you can remember."
        self.fields["email"].help_text = "Use an email address that is not already connected to another account."
        self.fields["phone"].help_text = "Used for order updates and delivery coordination."
        for name, field in self.fields.items():
            field.widget.attrs.setdefault("class", "form-control")


class CustomerProfileForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ("first_name", "last_name", "email")
        labels = {"first_name": "First name", "last_name": "Last name", "email": "Email address"}
        widgets = {
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


class CustomerAddressForm(forms.ModelForm):
    class Meta:
        model = CustomerAddress
        fields = (
            "label", "recipient_name", "phone", "alternative_phone", "email",
            "governorate", "district", "street_address", "building_number", "floor_number", "apartment_number",
            "area", "city", "delivery_instructions", "is_default",
        )
        labels = {
            "label": "Address label", "recipient_name": "Recipient name", "phone": "Mobile number",
            "alternative_phone": "Alternative phone (optional)", "email": "Email (optional)",
            "governorate": "Governorate", "district": "Area / district",
            "street_address": "Street name", "building_number": "Building / house number",
            "floor_number": "Floor number", "apartment_number": "Apartment number",
            "area": "Legacy area detail (optional)", "city": "Legacy city detail (optional)", "delivery_instructions": "Additional address details",
            "is_default": "Use as my default address",
        }
        widgets = {
            "street_address": forms.Textarea(attrs={"rows": 2, "autocomplete": "street-address"}),
            "delivery_instructions": forms.Textarea(attrs={"rows": 2}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel"}),
            "area": forms.HiddenInput(), "city": forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["governorate"].queryset = Governorate.objects.filter(is_active=True)
        chosen_governorate = None
        raw_governorate = self.data.get("governorate") if self.is_bound else getattr(self.instance, "governorate_id", None)
        if raw_governorate:
            chosen_governorate = raw_governorate
        self.fields["district"].queryset = District.objects.filter(governorate_id=chosen_governorate, is_active=True) if chosen_governorate else District.objects.none()
        self.fields["governorate"].widget.attrs.update({"data-governorate-select": "true", "data-district-url": "/locations/districts/"})
        self.fields["district"].widget.attrs.update({"data-district-select": "true"})
        self.fields["governorate"].required = True
        self.fields["district"].required = True
        for field in self.fields.values():
            if getattr(field.widget, "input_type", None) != "checkbox":
                field.widget.attrs.setdefault("class", "form-control")

    def clean(self):
        cleaned = super().clean()
        governorate, district = cleaned.get("governorate"), cleaned.get("district")
        if district and governorate and district.governorate_id != governorate.pk:
            self.add_error("district", "Choose an area that belongs to the selected governorate.")
        return cleaned


class CustomerPaymentMethodForm(forms.ModelForm):
    class Meta:
        model = CustomerPaymentMethod
        fields = ("method", "nickname", "is_default")
        labels = {
            "method": "Payment option", "nickname": "Display name (optional)",
            "is_default": "Make this my default payment option",
        }
        widgets = {"nickname": forms.TextInput(attrs={"placeholder": "e.g. Cash on delivery"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if getattr(field.widget, "input_type", None) != "checkbox":
                field.widget.attrs.setdefault("class", "form-control")


class OrderCreateForm(forms.Form):
    """Create/edit form that validates every selection against current factory offerings."""
    customer_name = forms.CharField(max_length=140, required=False, label="Full name")
    phone = forms.CharField(max_length=30, required=False, label="Mobile number")
    alternative_phone = forms.CharField(max_length=30, required=False, label="Alternative phone (optional)")
    email = forms.EmailField(required=False, label="Email address")
    saved_address = forms.ModelChoiceField(
        queryset=CustomerAddress.objects.none(), required=False, empty_label="Enter a new address",
        label="Use a saved address",
    )
    address = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Street address")
    building_number = forms.CharField(max_length=100, required=False, label="Building / house number")
    floor_number = forms.CharField(max_length=30, required=False, label="Floor number")
    apartment_number = forms.CharField(max_length=30, required=False, label="Apartment number")
    governorate = forms.ModelChoiceField(queryset=Governorate.objects.none(), required=False, label="Governorate")
    district = forms.ModelChoiceField(queryset=District.objects.none(), required=False, label="Area / district")
    delivery_area = forms.CharField(max_length=100, required=False, label="Legacy area detail (optional)", widget=forms.HiddenInput())
    delivery_city = forms.CharField(max_length=100, required=False, label="Legacy city detail (optional)", widget=forms.HiddenInput())
    delivery_instructions = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Landmark / delivery instructions (optional)")
    save_address_book = forms.BooleanField(required=False, label="Save this address to my account for next time")
    address_label = forms.CharField(max_length=40, required=False, initial="Home", label="Saved address name")
    quantity = forms.IntegerField(min_value=1, max_value=50, initial=1)
    requested_style = forms.ChoiceField(required=False, label="Factory style (optional)", choices=[("", "Choose a style")])
    requested_color = forms.ChoiceField(required=False, label="Available color (optional)", choices=[("", "Choose if known — optional")])
    requested_wood_type = forms.ChoiceField(required=False, label="Available wood / material (optional)", choices=[("", "Choose if known — optional")])
    dimension_mode = forms.ChoiceField(
        required=True, choices=[("custom", "Enter length and width")],
        initial="custom", label="Size option",
    )
    standard_size = forms.ChoiceField(required=False, label="Standard size (Length × Width)", choices=[("", "Choose a standard size")])
    length_cm = forms.IntegerField(required=False, min_value=1, max_value=1000, label="Length (cm)", widget=forms.NumberInput(attrs={"min": "1", "max": "1000", "step": "1", "class": "form-control dimension-number"}))
    width_cm = forms.IntegerField(required=False, min_value=1, max_value=1000, label="Width (cm)", widget=forms.NumberInput(attrs={"min": "1", "max": "1000", "step": "1", "class": "form-control dimension-number"}))
    customization_notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}), label="Customization notes (optional)")
    payment_method = forms.ChoiceField(choices=Order.PaymentMethod.choices, label="Payment method")

    ADDRESS_FIELDS = ("customer_name", "phone", "alternative_phone", "email", "address", "building_number", "floor_number", "apartment_number", "delivery_area", "delivery_city", "delivery_instructions")

    def __init__(self, *args, product=None, customer=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.product = product
        self.customer = customer
        # Populate the default saved address before deriving the dependent district queryset.
        if customer is not None and not self.is_bound and not self.initial.get("address"):
            default_address = CustomerAddress.objects.filter(user=customer, is_default=True).select_related("governorate", "district").first()
            if default_address:
                self.initial.update(self._address_initial(default_address))
        self.fields["governorate"].queryset = Governorate.objects.filter(is_active=True)
        raw_governorate = self.data.get("governorate") if self.is_bound else self.initial.get("governorate")
        if hasattr(raw_governorate, "pk"):
            raw_governorate = raw_governorate.pk
        self.fields["district"].queryset = District.objects.filter(governorate_id=raw_governorate, is_active=True, admin_level=District.AdminLevel.DISTRICT) if raw_governorate else District.objects.none()
        self.fields["governorate"].widget.attrs.update({"data-governorate-select": "true", "data-district-url": "/locations/districts/", "required": "required"})
        self.fields["district"].widget.attrs.update({"data-district-select": "true", "required": "required"})
        self.fields["address"].widget.attrs["required"] = "required"
        if customer is not None:
            self.fields["saved_address"].queryset = CustomerAddress.objects.filter(user=customer).order_by("-is_default", "label")
            saved_payments = list(CustomerPaymentMethod.objects.filter(user=customer).order_by("-is_default", "id"))
            if saved_payments:
                # Saved payment preferences may preselect an option, but must never
                # hide Cash or Card from the customer's final checkout choices.
                default_payment = next((item.method for item in saved_payments if item.is_default), saved_payments[0].method)
                if not self.is_bound and "payment_method" not in self.initial:
                    self.initial["payment_method"] = default_payment
            if not self.is_bound and not self.initial.get("address"):
                default_address = CustomerAddress.objects.filter(user=customer, is_default=True).first()
                if default_address:
                    self.initial.update(self._address_initial(default_address))
        if product is not None:
            self.fields["requested_style"].choices = [("", "Choose a style")] + [(value, value) for value in product.style_list]
            self.fields["requested_color"].choices = [("", "Choose if known — optional")] + [(value, value) for value in product.color_list]
            self.fields["requested_wood_type"].choices = [("", "Choose if known — optional")] + [(value, value) for value in product.wood_list]
            size_options = product.standard_size_list
            self.fields["standard_size"].choices = [("", "Choose a standard size")] + [(value, value) for value in size_options]
            if size_options:
                self.fields["dimension_mode"].choices = [
                    ("custom", "Enter length and width"), ("standard", "Choose a factory size")
                ]
        for name, field in self.fields.items():
            field.widget.attrs.setdefault("class", "form-control")
        for name in self.ADDRESS_FIELDS:
            self.fields[name].widget.attrs["data-address-field"] = "true"
        self.fields["saved_address"].widget.attrs["data-saved-address-select"] = "true"

    @staticmethod
    def _address_initial(address):
        return {
            "saved_address": address.pk, "customer_name": address.recipient_name, "phone": address.phone,
            "alternative_phone": address.alternative_phone, "email": address.email,
            "address": address.street_address, "building_number": address.building_number,
            "floor_number": address.floor_number, "apartment_number": address.apartment_number,
            "governorate": address.governorate_id, "district": address.district_id,
            "delivery_area": address.area, "delivery_city": address.city,
            "delivery_instructions": address.delivery_instructions,
        }

    @staticmethod
    def _format_size_number(value):
        value = str(value)
        if "." in value:
            value = value.rstrip("0").rstrip(".")
        return value

    def clean(self):
        cleaned = super().clean()
        if self.product is not None and (not self.product.is_active or not self.product.is_available):
            raise forms.ValidationError("This product is no longer available. Please choose an available product from the catalogue.")
        if not cleaned.get("saved_address"):
            if not cleaned.get("governorate"):
                self.add_error("governorate", "Choose the delivery governorate.")
            if not cleaned.get("district"):
                self.add_error("district", "Choose the delivery area.")
            if cleaned.get("district") and cleaned.get("governorate") and cleaned["district"].governorate_id != cleaned["governorate"].pk:
                self.add_error("district", "Choose an area that belongs to the selected governorate.")
            for field_name, message in (
                ("customer_name", "Enter the recipient name."),
                ("phone", "Enter a mobile number."),
                ("address", "Enter a street address or choose a saved address."),
            ):
                if not (cleaned.get(field_name) or "").strip():
                    self.add_error(field_name, message)
        saved_address = cleaned.get("saved_address")
        if saved_address and (not saved_address.governorate_id or not saved_address.district_id):
            self.add_error("saved_address", "This saved address needs a governorate and area. Edit it in My Profile or enter a new delivery address.")
        elif saved_address and saved_address.district.governorate_id != saved_address.governorate_id:
            self.add_error("saved_address", "The saved area does not belong to its governorate. Please update the address before ordering.")
        mode = cleaned.get("dimension_mode")
        if self.product is not None:
            selected_style = cleaned.get("requested_style", "")
            if self.product.style_list and not selected_style:
                self.add_error("requested_style", "Choose a style offered by the factory.")
            elif selected_style and selected_style not in self.product.style_list:
                self.add_error("requested_style", "Choose a style offered by the factory.")
        if mode == "standard":
            standard_size = cleaned.get("standard_size")
            available_sizes = list(self.product.standard_size_list) if self.product is not None else []
            if not standard_size or standard_size not in available_sizes:
                self.add_error("standard_size", "Choose one of the sizes entered by the factory, or enter custom dimensions.")
            else:
                import re
                match = re.search(r"(\d+(?:\.\d+)?)\s*[×xX]\s*(\d+(?:\.\d+)?)", standard_size)
                if not match:
                    self.add_error("standard_size", "This standard size is not formatted as Length × Width.")
                else:
                    from decimal import Decimal
                    length = Decimal(match.group(1))
                    width = Decimal(match.group(2))
                    cleaned["length_cm"] = length
                    cleaned["width_cm"] = width
                    cleaned["requested_size"] = f"Standard: {self._format_size_number(length)} × {self._format_size_number(width)} cm"
        elif mode == "custom":
            length = cleaned.get("length_cm")
            width = cleaned.get("width_cm")
            if length is None:
                self.add_error("length_cm", "Enter the required length in centimetres.")
            if width is None:
                self.add_error("width_cm", "Enter the required width in centimetres.")
            if length is not None and width is not None:
                cleaned["requested_size"] = f"Custom: {length} × {width} cm"
        else:
            self.add_error("dimension_mode", "Choose a standard or custom size.")
        if cleaned.get("save_address_book") and cleaned.get("saved_address"):
            # Selecting an address already in the address book is itself the shortcut; don't duplicate it.
            cleaned["save_address_book"] = False
        return cleaned


class CartCheckoutForm(forms.Form):
    customer_name = forms.CharField(max_length=140, label="Full name")
    phone = forms.CharField(max_length=30, label="Mobile number")
    alternative_phone = forms.CharField(max_length=30, required=False, label="Alternative phone")
    email = forms.EmailField(required=False, label="Email address")
    saved_address = forms.ModelChoiceField(queryset=CustomerAddress.objects.none(), required=False, empty_label="Enter a new address", label="Use a saved address")
    address = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Street address")
    building_number = forms.CharField(max_length=100, required=False, label="Building number")
    floor_number = forms.CharField(max_length=30, required=False, label="Floor")
    apartment_number = forms.CharField(max_length=30, required=False, label="Apartment")
    governorate = forms.ModelChoiceField(queryset=Governorate.objects.none(), required=False, label="Governorate")
    district = forms.ModelChoiceField(queryset=District.objects.none(), required=False, label="Area / district")
    delivery_area = forms.CharField(max_length=100, required=False, widget=forms.HiddenInput())
    delivery_city = forms.CharField(max_length=100, required=False, widget=forms.HiddenInput())
    delivery_instructions = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}), label="Landmark / delivery instructions")
    save_address_book = forms.BooleanField(required=False, label="Save this address to my account")
    address_label = forms.CharField(max_length=40, required=False, initial="Home", label="Saved address name")
    payment_method = forms.ChoiceField(choices=Order.PaymentMethod.choices, widget=forms.RadioSelect, label="Payment method")

    def __init__(self, *args, customer=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer = customer
        self.fields["governorate"].queryset = Governorate.objects.filter(is_active=True)
        raw_governorate = self.data.get("governorate") if self.is_bound else self.initial.get("governorate")
        raw_governorate = getattr(raw_governorate, "pk", raw_governorate)
        self.fields["district"].queryset = District.objects.filter(governorate_id=raw_governorate, is_active=True) if raw_governorate else District.objects.none()
        self.fields["governorate"].widget.attrs.update({"data-governorate-select": "true", "data-district-url": "/locations/districts/", "required": "required"})
        self.fields["district"].widget.attrs.update({"data-district-select": "true", "required": "required"})
        self.fields["address"].widget.attrs["required"] = "required"
        if customer is not None:
            self.fields["saved_address"].queryset = CustomerAddress.objects.filter(user=customer).order_by("-is_default", "label")
            default_address = CustomerAddress.objects.filter(user=customer, is_default=True).first()
            if default_address and not self.is_bound:
                self.initial.update(OrderCreateForm._address_initial(default_address))
            self.fields["payment_method"].initial = Order.PaymentMethod.CASH
        for name, field in self.fields.items():
            field.widget.attrs.setdefault("class", "form-control")
        self.fields["saved_address"].widget.attrs["data-saved-address-select"] = "true"

    def clean(self):
        cleaned = super().clean()
        saved = cleaned.get("saved_address")
        if saved:
            if not saved.governorate_id or not saved.district_id:
                self.add_error("saved_address", "This saved address needs a governorate and area. Update it in My Profile.")
            elif saved.district.governorate_id != saved.governorate_id:
                self.add_error("saved_address", "The saved area does not belong to its governorate. Update the address first.")
        else:
            for field_name, message in (
                ("customer_name", "This field is required. Enter the recipient name."),
                ("phone", "This field is required. Enter a mobile number."),
                ("governorate", "Choose a governorate."),
                ("district", "Choose an area inside the selected governorate."),
                ("address", "Enter the street name or address details."),
            ):
                if not cleaned.get(field_name):
                    self.add_error(field_name, message)
            governorate, district = cleaned.get("governorate"), cleaned.get("district")
            if governorate and district and district.governorate_id != governorate.pk:
                self.add_error("district", "Choose an area that belongs to the selected governorate.")
            if district and not district.is_deliverable:
                self.add_error("district", "This area is currently outside WoodFlow delivery coverage. Choose another area.")
        if cleaned.get("saved_address") and cleaned["saved_address"].district_id:
            saved_district = cleaned["saved_address"].district
            if not saved_district.is_deliverable:
                self.add_error("saved_address", "This saved address is currently outside WoodFlow delivery coverage. Choose another address.")
        return cleaned


class DesignPreferencesForm(forms.Form):
    category = forms.ModelChoiceField(queryset=Category.objects.none(), required=False, empty_label="Any furniture type")
    style = forms.ChoiceField(choices=[("", "No preference")], required=False)
    color = forms.ChoiceField(choices=[("", "Any colour")], required=False)
    wood_type = forms.ChoiceField(choices=[("", "Recommend a suitable material")], required=False)
    max_budget = forms.DecimalField(required=False, min_value=0, max_digits=10, decimal_places=2, label="Maximum budget (EGP)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by("name")
        products = Product.objects.filter(is_active=True, is_available=True)
        styles = sorted({value for product in products for value in product.style_list}, key=str.casefold)
        colours = sorted({value for product in products for value in product.color_list}, key=str.casefold)
        materials = sorted({value for product in products for value in product.wood_list}, key=str.casefold)
        self.fields["style"].choices = [("", "No preference")] + [(value, value) for value in styles]
        self.fields["color"].choices = [("", "Any colour")] + [(value, value) for value in colours]
        self.fields["wood_type"].choices = [("", "Recommend a suitable material")] + [(value, value) for value in materials]


class DesignIdeaForm(forms.Form):
    """Customer-facing furniture preferences with standard or custom dimensions."""
    description = forms.CharField(
        required=False,
        max_length=1800,
        label="Describe what you have in mind (optional)",
        widget=forms.Textarea(attrs={
            "rows": 4,
            "placeholder": "Example: I need a compact modern bedroom for a small room, with hidden storage...",
            "class": "design-prompt-input",
        }),
        help_text="Write naturally in Arabic or English. You can leave this blank and use the choices below.",
    )
    furniture_type = forms.ModelChoiceField(
        queryset=Category.objects.none(), required=False, empty_label="Any type / not sure",
        label="What furniture are you looking for?",
    )
    style = forms.ChoiceField(
        choices=[("", "Any style / recommend one")],
        required=False, label="Preferred style",
    )
    color = forms.ChoiceField(
        choices=[("", "Any color / recommend one")], required=False, label="Preferred color",
    )
    wood_type = forms.ChoiceField(
        choices=[("", "Not sure — recommend a suitable material")],
        required=False, label="Wood / material preference",
    )
    budget_range = forms.ChoiceField(
        choices=[
            ("", "No budget preference"), ("5000", "Up to EGP 5,000"),
            ("10000", "Up to EGP 10,000"), ("20000", "Up to EGP 20,000"),
            ("50000", "Up to EGP 50,000"), ("custom", "Enter another maximum budget"),
        ], required=False, label="Budget (optional)",
    )
    custom_budget = forms.DecimalField(
        required=False, min_value=1, max_digits=10, decimal_places=2,
        label="Your maximum budget in EGP",
        widget=forms.NumberInput(attrs={"placeholder": "e.g. 18000", "min": "1", "step": "100"}),
    )
    dimension_mode = forms.ChoiceField(
        required=False,
        choices=[("", "No size preference"), ("standard", "Standard size"), ("custom", "Custom dimensions")],
        initial="",
        label="Choose your dimensions",
    )
    standard_size = forms.ChoiceField(
        required=False,
        choices=[("", "Choose a furniture type first")],
        label="Standard size (length × width)",
    )
    length_cm = forms.DecimalField(
        required=False, min_value=1, max_value=1000, max_digits=7, decimal_places=1,
        label="Length (cm)",
        widget=forms.NumberInput(attrs={"min": "1", "max": "1000", "step": "1", "placeholder": "Length", "inputmode": "decimal"}),
    )
    width_cm = forms.DecimalField(
        required=False, min_value=1, max_value=1000, max_digits=7, decimal_places=1,
        label="Width (cm)",
        widget=forms.NumberInput(attrs={"min": "1", "max": "1000", "step": "1", "placeholder": "Width", "inputmode": "decimal"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        categories = Category.objects.order_by("name")
        self.fields["furniture_type"].queryset = categories
        active_products = Product.objects.filter(is_active=True, is_available=True).select_related("category")
        styles = sorted({value for product in active_products for value in product.style_list}, key=str.casefold)
        colours = sorted({value for product in active_products for value in product.color_list}, key=str.casefold)
        materials = sorted({value for product in active_products for value in product.wood_list}, key=str.casefold)
        self.fields["style"].choices = [("", "Any style / recommend one")] + [(value, value) for value in styles]
        self.fields["color"].choices = [("", "Any color / recommend one")] + [(value, value) for value in colours]
        self.fields["wood_type"].choices = [("", "Not sure — recommend a suitable material")] + [(value, value) for value in materials]
        self.database_questions = {
            question.mapping: question
            for question in DesignQuestion.objects.filter(is_active=True).exclude(mapping="custom").prefetch_related("options")
        }
        field_map = {
            "furniture_type": "furniture_type", "style": "style", "color": "color",
            "wood_type": "wood_type", "budget_range": "budget_range", "dimension_mode": "dimension_mode",
            "description": "description",
        }
        for mapping, field_name in field_map.items():
            question = self.database_questions.get(mapping)
            if not question:
                continue
            field = self.fields[field_name]
            field.label = question.question_text
            if question.help_text:
                field.help_text = question.help_text
            field.required = question.is_required
            if mapping in {"style", "color", "wood_type"}:
                # Factory catalogue is the source of truth for these options. Do not let
                # stale hand-entered quiz options introduce products the factory does not make.
                field.required = bool(question.is_required and len(field.choices) > 1)
                continue
            if mapping in {"budget_range", "dimension_mode"}:
                active_options = list(question.options.filter(is_active=True))
                if active_options:
                    empty_choice = [] if question.is_required else [("", "Choose / no preference")]
                    field.choices = empty_choice + [(option.value, option.label) for option in active_options]

        # Only expose sizes the factory has actually entered on products in the selected category.
        options_by_category = {}
        for category in categories:
            bucket = []
            for product in active_products.filter(category=category):
                for option in product.standard_size_list:
                    if option not in bucket:
                        bucket.append(option)
            options_by_category[str(category.pk)] = bucket
        self.size_options_by_category = options_by_category

        selected_category_id = ""
        if self.is_bound:
            selected_category_id = str(self.data.get("furniture_type", "") or "")
        else:
            initial_category = self.initial.get("furniture_type", "")
            selected_category_id = str(getattr(initial_category, "pk", initial_category) or "")
        available_sizes = options_by_category.get(selected_category_id, [])
        self.fields["standard_size"].choices = [("", "Choose a factory size" if available_sizes else "No factory sizes entered")]
        self.fields["standard_size"].choices += [(value, value) for value in available_sizes]

        for name, field in self.fields.items():
            field.widget.attrs.setdefault("class", "form-control")
        self.fields["dimension_mode"].widget.attrs["data-dimension-mode"] = "design"
        self.fields["standard_size"].widget.attrs["data-standard-size-select"] = "true"
        self.fields["furniture_type"].widget.attrs["data-furniture-category"] = "true"

    @staticmethod
    def _format_dimension(value):
        if value is None:
            return ""
        return format(value.normalize(), "f") if hasattr(value, "normalize") else str(value)

    def clean(self):
        cleaned = super().clean()
        budget_range = cleaned.get("budget_range")
        custom_budget = cleaned.get("custom_budget")
        if budget_range == "custom" and not custom_budget:
            self.add_error("custom_budget", "Enter a maximum budget, or choose another budget option.")
        if budget_range != "custom" and custom_budget:
            cleaned["custom_budget"] = None

        mode = cleaned.get("dimension_mode", "")
        category = cleaned.get("furniture_type")
        standard_size = cleaned.get("standard_size", "")
        length = cleaned.get("length_cm")
        width = cleaned.get("width_cm")
        dimensions = ""

        if mode == "standard":
            # The category must be selected before a standard preset can be verified.
            # If a category was chosen, don't silently save a "standard" mode without a size.
            if category and not standard_size:
                self.add_error("standard_size", "Choose a standard size, or select custom dimensions.")
            if standard_size:
                if not category:
                    self.add_error("furniture_type", "Choose a furniture type before selecting a standard size.")
                else:
                    import re
                    match = re.search(r"(\d+(?:\.\d+)?)\s*[×xX]\s*(\d+(?:\.\d+)?)", standard_size)
                    if not match:
                        self.add_error("standard_size", "Please select a valid standard size from the list.")
                    else:
                        dimensions = f"Standard: {match.group(1)} × {match.group(2)} cm"
        elif mode == "custom":
            if length is None:
                self.add_error("length_cm", "Enter the length in centimetres.")
            if width is None:
                self.add_error("width_cm", "Enter the width in centimetres.")
            if length is not None and width is not None:
                dimensions = f"Custom: {self._format_dimension(length)} × {self._format_dimension(width)} cm"
        # With no size preference, ignore any old values retained by a hidden control.
        # Keep the existing view/model field compatible without exposing free-text dimensions.
        cleaned["dimensions"] = dimensions

        # The view also evaluates admin-configured additional answers before deciding whether
        # the customer supplied enough information to generate a useful brief.
        return cleaned

    def budget_value(self):
        """Return the selected maximum budget as a Decimal, or None when unspecified."""
        data = getattr(self, "cleaned_data", {})
        selected = data.get("budget_range", "")
        if selected == "custom":
            return data.get("custom_budget")
        if selected:
            from decimal import Decimal
            return Decimal(selected)
        return None

    def build_request_summary(self):
        """Combine selected preferences into the search description."""
        data = self.cleaned_data
        parts = []
        if data.get("furniture_type"):
            parts.append(f"Furniture type: {data['furniture_type'].name}")
        if data.get("style"):
            parts.append(f"Style: {dict(Product.Style.choices).get(data['style'], data['style'])}")
        if data.get("color"):
            color_labels = dict(self.fields["color"].choices)
            parts.append(f"Preferred color: {color_labels.get(data['color'], data['color'])}")
        if data.get("wood_type"):
            parts.append(f"Material: {dict(Product.WoodType.choices).get(data['wood_type'], data['wood_type'])}")
        if self.budget_value() is not None:
            parts.append(f"Maximum budget: EGP {self.budget_value()}")
        if data.get("dimensions"):
            parts.append(f"Requested dimensions: {data['dimensions']}")
        if data.get("description"):
            parts.append(f"Customer description: {data['description'].strip()}")
        return "\n".join(parts)




class OrderCancellationForm(forms.Form):
    reason_code = forms.ChoiceField(
        choices=Order._meta.get_field("cancellation_reason_code").choices,
        label="Cancellation reason",
    )
    other_reason = forms.CharField(
        required=False, max_length=1000, label="Other reason",
        widget=forms.Textarea(attrs={"rows": 2, "maxlength": "1000"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("reason_code") == "other" and not (cleaned.get("other_reason") or "").strip():
            self.add_error("other_reason", "Please explain your reason before confirming cancellation.")
        return cleaned


# ---------------------------------------------------------------------------
# In-site owner workspace forms.
# ---------------------------------------------------------------------------
from .models import (AccountProfile, FAQEntry, SiteContent, DesignLibraryImage, DesignOption, DesignQuestion, Product, Order, Category, District, Governorate)


class SiteContentForm(forms.ModelForm):
    class Meta:
        model = SiteContent
        exclude = ("updated_at",)
        widgets = {
            "hero_body_en": forms.Textarea(attrs={"rows": 3}),
            "hero_body_ar": forms.Textarea(attrs={"rows": 3, "dir": "rtl"}),
            "about_body_en": forms.Textarea(attrs={"rows": 5}),
            "about_body_ar": forms.Textarea(attrs={"rows": 5, "dir": "rtl"}),
            "how_body_en": forms.Textarea(attrs={"rows": 8}),
            "how_body_ar": forms.Textarea(attrs={"rows": 8, "dir": "rtl"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault("class", "form-control")
            if name.endswith("_ar"):
                field.widget.attrs.setdefault("dir", "rtl")
            elif name.endswith("_en"):
                field.widget.attrs.setdefault("dir", "ltr")


class SiteProductForm(forms.ModelForm):
    stock_quantity = forms.IntegerField(
        min_value=0, required=True, label="Available stock (units)",
        help_text="Enter how many finished units are physically available. Orders reserve stock automatically; zero means sold out.",
        widget=forms.NumberInput(attrs={"min": "0", "step": "1", "inputmode": "numeric"}),
    )

    class Meta:
        model = Product
        fields = ("category", "name", "description", "style", "available_colors", "available_wood_types", "price", "standard_sizes", "stock_quantity", "is_customizable", "is_available", "is_active", "image", "image_url")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "style": forms.Textarea(attrs={"rows": 2, "placeholder": "Factory styles, separated by commas"}),
            "available_colors": forms.Textarea(attrs={"rows": 2, "placeholder": "Factory-entered colours, separated by commas"}),
            "available_wood_types": forms.Textarea(attrs={"rows": 2, "placeholder": "Factory-entered materials, separated by commas"}),
            "standard_sizes": forms.Textarea(attrs={"rows": 2, "placeholder": "Only sizes actually offered by the factory; separate with commas"}),
        }
        labels = {"stock_quantity": "Available stock (units)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by("name")
        self.fields["stock_quantity"].initial = self.instance.stock_quantity if self.instance and self.instance.pk else 0
        if self.instance and self.instance.pk and not self.instance.available_wood_types and self.instance.wood_type:
            # Bring the legacy single-material value into the new multi-option editor.
            self.initial["available_wood_types"] = self.instance.wood_type
        self.fields["style"].help_text = "Enter each factory style as an option; separate options with commas or use the option chips."
        for field in self.fields.values():
            if field.widget.__class__.__name__ not in {"CheckboxInput", "ClearableFileInput"}:
                field.widget.attrs.setdefault("class", "form-control")
        self.fields["stock_quantity"].widget.attrs.update({"min": "0", "step": "1", "required": "required"})

    def save(self, commit=True):
        product = super().save(commit=False)
        # The multi-option material list is now the single source of truth.
        product.wood_type = ""
        if commit:
            product.save()
        return product


class SiteAccountCreateForm(UserCreationForm):
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=30, required=True)
    account_type = forms.ChoiceField(
        choices=(("customer", "Customer"), ("employee", "Employee"), ("administrator", "Admin — maximum two accounts")),
        initial="customer",
    )
    employee_role = forms.ChoiceField(
        choices=AccountProfile.StaffRole.choices,
        required=False,
        label="Employee access",
        help_text="Employees can only use the section assigned here. They cannot manage accounts or website settings.",
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def clean_email(self):
        value = self.cleaned_data["email"].strip()
        if get_user_model().objects.filter(email__iexact=value).exists():
            raise forms.ValidationError("This email is already used by another account.")
        return value

    def clean_phone(self):
        value = re.sub(r"[\s-]", "", self.cleaned_data["phone"])
        if len(re.sub(r"\D", "", value)) < 7:
            raise forms.ValidationError("Enter a valid mobile number.")
        return value

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The site is designed for exactly two full administrators: the first is
        # created with createsuperuser; this form can create the second one only.
        admin_count = get_user_model().objects.filter(is_superuser=True).count()
        if admin_count >= 2:
            self.fields["account_type"].choices = (
                ("customer", "Customer"),
                ("employee", "Employee"),
            )
            self.fields["account_type"].help_text = "Both full administrator accounts already exist. Create a limited employee or customer account."
        self.fields["employee_role"].widget.attrs["data-employee-role"] = "true"
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean(self):
        cleaned = super().clean()
        account_type = cleaned.get("account_type")
        employee_role = cleaned.get("employee_role")
        if account_type == "employee" and not employee_role:
            self.add_error("employee_role", "Choose the employee's area of responsibility.")
        if account_type == "administrator" and get_user_model().objects.filter(is_superuser=True).count() >= 2:
            self.add_error("account_type", "WoodFlow is limited to two full administrator accounts.")
        return cleaned

    def save(self, commit=True):
        if self.cleaned_data.get("account_type") == "administrator" and get_user_model().objects.filter(is_superuser=True).count() >= 2:
            raise ValidationError("WoodFlow is limited to two full administrator accounts.")
        user = super().save(commit=False)
        is_admin = self.cleaned_data["account_type"] == "administrator"
        is_employee = self.cleaned_data["account_type"] == "employee"
        user.email = self.cleaned_data["email"].strip()
        user.is_active = True
        user.is_staff = is_admin or is_employee
        user.is_superuser = is_admin
        if commit:
            user.save()
            AccountProfile.objects.update_or_create(user=user, defaults={
                "phone": self.cleaned_data["phone"],
                "staff_role": self.cleaned_data.get("employee_role") if is_employee else "",
            })
        return user


class AccountSettingsForm(forms.Form):
    """A user may update only their own login identity and password."""
    username = forms.CharField(max_length=150, label="Username")
    first_name = forms.CharField(max_length=150, required=False, label="First name")
    last_name = forms.CharField(max_length=150, required=False, label="Last name")
    email = forms.EmailField(required=False, label="Email")
    current_password = forms.CharField(widget=forms.PasswordInput, label="Current password")
    new_password1 = forms.CharField(required=False, widget=forms.PasswordInput, label="New password")
    new_password2 = forms.CharField(required=False, widget=forms.PasswordInput, label="Confirm new password")

    def __init__(self, *args, user, **kwargs):
        self.user = user
        kwargs.setdefault("initial", {
            "username": user.get_username(), "first_name": user.first_name,
            "last_name": user.last_name, "email": user.email,
        })
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if get_user_model().objects.filter(username__iexact=username).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("This username is already in use.")
        return username

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip()
        if email and get_user_model().objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("This email address is already in use.")
        return email

    def clean(self):
        cleaned = super().clean()
        current = cleaned.get("current_password")
        if current and not self.user.check_password(current):
            self.add_error("current_password", "The current password is incorrect.")
        new1, new2 = cleaned.get("new_password1"), cleaned.get("new_password2")
        if new1 or new2:
            if not new1:
                self.add_error("new_password1", "Enter the new password.")
            if new1 != new2:
                self.add_error("new_password2", "The new passwords do not match.")
            if new1:
                try:
                    validate_password(new1, self.user)
                except ValidationError as exc:
                    self.add_error("new_password1", exc)
        return cleaned

    def save(self):
        user = self.user
        user.username = self.cleaned_data["username"]
        user.first_name = self.cleaned_data.get("first_name", "")
        user.last_name = self.cleaned_data.get("last_name", "")
        user.email = self.cleaned_data.get("email", "")
        if self.cleaned_data.get("new_password1"):
            user.set_password(self.cleaned_data["new_password1"])
        user.save()
        return user


class SiteAccountManageForm(forms.ModelForm):
    new_password = forms.CharField(required=False, widget=forms.PasswordInput, label="Set a new password")

    class Meta:
        model = get_user_model()
        fields = ("username", "first_name", "last_name", "email", "is_active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.is_superuser:
            self.fields["is_active"].disabled = True
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_username(self):
        value = self.cleaned_data["username"].strip()
        if get_user_model().objects.filter(username__iexact=value).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This username is already in use.")
        return value

    def clean_new_password(self):
        value = self.cleaned_data.get("new_password")
        if value:
            validate_password(value, self.instance)
        return value

    def save(self, commit=True):
        user = super().save(commit=False)
        new_password = self.cleaned_data.get("new_password")
        if new_password:
            user.set_password(new_password)
        if commit:
            user.save()
        return user


class SiteDeliveryAreaCreateForm(forms.ModelForm):
    class Meta:
        model = District
        fields = ("governorate", "name_ar", "name_en", "is_deliverable", "delivery_fee")
        widgets = {"delivery_fee": forms.NumberInput(attrs={"min": "0", "step": "0.01", "placeholder": "Leave blank"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["governorate"].queryset = Governorate.objects.filter(is_active=True)
        self.fields["is_deliverable"].initial = True
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean(self):
        cleaned = super().clean()
        governorate = cleaned.get("governorate")
        name_ar = (cleaned.get("name_ar") or "").strip()
        name_en = (cleaned.get("name_en") or "").strip()
        if governorate and (name_ar or name_en):
            duplicate = District.objects.filter(
                governorate=governorate, admin_level=District.AdminLevel.DISTRICT,
            ).filter(Q(name_ar__iexact=name_ar) | Q(name_en__iexact=name_en)).exists()
            if duplicate:
                self.add_error("name_ar", "This area is already listed under the selected governorate.")
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.admin_level = District.AdminLevel.DISTRICT
        obj.is_active = True
        if commit:
            obj.save()
        return obj


class StaffOrderDecisionForm(forms.Form):
    """Factory decision; confirming requires the exact delivery date promised to the customer."""
    status = forms.ChoiceField(label="Factory decision", choices=())
    estimated_delivery = forms.DateField(
        required=False, label="Confirmed delivery date",
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )

    def __init__(self, *args, order, **kwargs):
        super().__init__(*args, **kwargs)
        if order.status == Order.Status.PENDING:
            choices = [
                (Order.Status.CONFIRMED, "Confirm order"),
                (Order.Status.CANCELLED, "Cancel order"),
            ]
        elif order.status == Order.Status.CONFIRMED:
            choices = [
                (Order.Status.DELIVERED, "Mark as delivered"),
                (Order.Status.CANCELLED, "Cancel order"),
            ]
        else:
            choices = []
        self.fields["status"].choices = choices
        if not choices:
            self.fields["status"].disabled = True
            self.fields["status"].choices = [(order.status, order.get_status_display())]
        if order.estimated_delivery:
            self.initial["estimated_delivery"] = order.estimated_delivery
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_status(self):
        value = self.cleaned_data["status"]
        if value not in {choice[0] for choice in self.fields["status"].choices}:
            raise forms.ValidationError("This factory decision is not available for the current order status.")
        return value

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("status") == Order.Status.CONFIRMED:
            delivery_date = cleaned.get("estimated_delivery")
            if not delivery_date:
                self.add_error("estimated_delivery", "Choose the exact delivery date before confirming the order.")
            elif delivery_date < timezone.localdate():
                self.add_error("estimated_delivery", "The confirmed delivery date cannot be in the past.")
        return cleaned


class SiteOrderForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ("customer_name", "phone", "alternative_phone", "email", "governorate", "district", "address", "building_number", "floor_number", "apartment_number", "delivery_instructions", "status", "payment_method", "payment_status", "estimated_delivery", "shipping_fee")
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "delivery_instructions": forms.Textarea(attrs={"rows": 2}), "estimated_delivery": forms.DateInput(attrs={"type": "date"}), "shipping_fee": forms.NumberInput(attrs={"min": "0", "step": "0.01", "placeholder": "Leave blank until confirmed"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        raw_governorate = self.data.get("governorate") if self.is_bound else self.instance.governorate_id
        self.fields["district"].queryset = District.objects.filter(governorate_id=raw_governorate, is_active=True) if raw_governorate else District.objects.none()
        self.fields["governorate"].queryset = Governorate.objects.filter(is_active=True)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")
        self.fields["status"].label = "Factory decision"

    def clean(self):
        cleaned = super().clean()
        governorate, district = cleaned.get("governorate"), cleaned.get("district")
        if district and governorate and district.governorate_id != governorate.pk:
            self.add_error("district", "Choose an area within the selected governorate.")
        if cleaned.get("status") == Order.Status.CONFIRMED and not cleaned.get("estimated_delivery"):
            self.add_error("estimated_delivery", "Choose the exact delivery date before confirming the order.")
        if cleaned.get("shipping_fee") is not None and cleaned.get("shipping_fee") < 0:
            self.add_error("shipping_fee", "Delivery fee cannot be negative.")
        return cleaned


class SiteFAQForm(forms.ModelForm):
    class Meta:
        model = FAQEntry
        fields = ("question_en", "question_ar", "answer_en", "answer_ar", "keywords", "category", "is_active", "show_suggested", "priority")
        widgets = {"answer_en": forms.Textarea(attrs={"rows": 4}), "answer_ar": forms.Textarea(attrs={"rows": 4, "dir": "rtl"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.question = obj.question_en or obj.question_ar
        obj.answer = obj.answer_en or obj.answer_ar
        if commit:
            obj.save()
        return obj


class SiteDesignQuestionForm(forms.ModelForm):
    class Meta:
        model = DesignQuestion
        fields = ("field_key", "question_text_en", "question_text_ar", "help_text_en", "help_text_ar", "question_type", "mapping", "is_required", "is_active", "sort_order")
        widgets = {"help_text_en": forms.TextInput(), "help_text_ar": forms.TextInput(attrs={"dir": "rtl"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.question_text = obj.question_text_en or obj.question_text_ar
        obj.help_text = obj.help_text_en or obj.help_text_ar
        if commit:
            obj.save()
        return obj


class SiteDesignOptionForm(forms.ModelForm):
    class Meta:
        model = DesignOption
        fields = ("question", "value", "label_en", "label_ar", "image", "image_url", "is_active", "sort_order")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["question"].queryset = DesignQuestion.objects.order_by("sort_order", "id")
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.label = obj.label_en or obj.label_ar
        if commit:
            obj.save()
        return obj


class SiteLibraryImageForm(forms.ModelForm):
    class Meta:
        model = DesignLibraryImage
        fields = ("title_en", "title_ar", "image", "image_url", "category", "product_type", "style", "color_tags", "material_tags", "size_tags", "tags", "description_en", "description_ar", "source_name", "source_url", "usage_notes", "is_featured", "is_active", "sort_order")
        widgets = {"description_en": forms.Textarea(attrs={"rows": 3}), "description_ar": forms.Textarea(attrs={"rows": 3, "dir": "rtl"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by("name")
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.title = obj.title_en or obj.title_ar
        obj.description = obj.description_en or obj.description_ar
        if commit:
            obj.save()
        return obj


class SiteOrderItemForm(forms.ModelForm):
    class Meta:
        model = OrderItem
        fields = ("product", "quantity", "unit_price", "requested_style", "requested_color", "requested_wood_type", "requested_size", "requested_length_cm", "requested_width_cm", "customization_notes")
        widgets = {"customization_notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.select_related("category").order_by("name")
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


class SiteCategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")
