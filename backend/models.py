from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


COMPANY_SNAPSHOT_FIELDS = (
    "name",
    "email",
    "phone",
    "tax_code",
    "commercial_registration",
    "terms",
    "street",
    "building",
    "area",
    "post_code",
    "add_no",
    "country",
    "city",
    "short_address",
    "website",
)


def company_snapshot_dict(company):
    if company is None:
        return None
    return {field: getattr(company, field) or "" for field in COMPANY_SNAPSHOT_FIELDS}


# What a quote or delivery note line keeps of its product.
ITEM_SNAPSHOT_FIELDS = (
    "product_name",
    "product_model_number",
    "product_manufacturer",
    "product_description",
)


def product_snapshot_dict(product):
    return {
        "product_name": product.name,
        "product_model_number": product.model_number or "",
        "product_manufacturer": product.manfacturer or "",
        "product_description": product.description or "",
    }


def item_snapshot_dict(item):
    return {field: getattr(item, field) for field in ITEM_SNAPSHOT_FIELDS}


class Company(models.Model):
    name = models.CharField(max_length=200, verbose_name="Company Name")
    email = models.EmailField(blank=True, null=True, verbose_name="Email")
    phone = models.CharField(max_length=30, blank=True, null=True, verbose_name="Phone")
    
    # Business Information
    tax_code = models.CharField(max_length=50, blank=True, null=True, verbose_name="Tax Code")
    commercial_registration = models.CharField(max_length=100, blank=True, null=True, verbose_name="Commercial Registration")
    terms = models.TextField(blank=True, null=True, verbose_name="Terms and Conditions")
    # Address Information
    street = models.CharField(max_length=200, blank=True, null=True, verbose_name="Street")
    building = models.CharField(max_length=50, blank=True, null=True, verbose_name="Building")
    area = models.CharField(max_length=100, blank=True, null=True, verbose_name="Area")
    post_code = models.CharField(max_length=20, blank=True, null=True, verbose_name="Post Code")
    add_no = models.CharField(max_length=50, blank=True, null=True, verbose_name="Add No")
    country = models.CharField(max_length=100, blank=True, null=True, verbose_name="Country")
    city = models.CharField(max_length=100, blank=True, null=True, verbose_name="City")
    short_address = models.CharField(max_length=300, blank=True, null=True, verbose_name="Short Address")
    
    # Additional Company Info
    website = models.URLField(blank=True, null=True, verbose_name="Website")
    logo = models.ImageField(upload_to='company_logos/', blank=True, null=True, verbose_name="Company Logo")
    
    # Control fields
    is_active = models.BooleanField(default=True, verbose_name="Active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Company"
        verbose_name_plural = "Companies"
        ordering = ['-is_active', 'name']

    def __str__(self):
        return self.name

    def get_full_address(self):
        """Return formatted full address"""
        address_parts = [
            self.building,
            self.street,
            self.area,
            self.city,
            self.post_code,
            self.country,
        ]
        return ", ".join(part for part in address_parts if part)


class Tax(models.Model):
    name = models.CharField(max_length=100, verbose_name="Tax Profile Name")
    rate = models.DecimalField(max_digits=5, decimal_places=4, verbose_name="Tax Rate (%)")
    description = models.TextField(blank=True, null=True, verbose_name="Description")
    is_active = models.BooleanField(default=True, verbose_name="Active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Tax Profile"
        verbose_name_plural = "Tax Profiles"
        ordering = ['-is_active', 'name']

    def __str__(self):
        return f"{self.name} ({self.percentage}%)"

    # The one place where the stored fraction and the percentage that people
    # read and type meet. Both directions are exact for up to 2 decimals.
    @property
    def percentage(self):
        """15.00 for a stored rate of 0.15."""
        return (self.rate * 100).quantize(Decimal("0.01"))

    @percentage.setter
    def percentage(self, value):
        self.rate = value / Decimal(100)


class Product(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, default="")
    product_type = models.CharField(max_length=50, blank=True, default="")
    manfacturer = models.CharField(max_length=100, blank=True, default="")
    model_number = models.CharField(max_length=50, blank=True, default="")
    cost_price = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        verbose_name="Cost Price (Base Price)",
        help_text="Required: Base cost price must be greater than 0"
    )
    selling_price = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        verbose_name="Selling Price",
        help_text="Required: Selling price must be greater than 0"
    )

    def clean(self):
        """Model-level validation"""
        from django.core.exceptions import ValidationError
        
        # Validate cost_price
        if not self.cost_price or self.cost_price <= 0:
            raise ValidationError("Cost price is required and must be greater than 0.")
        
        # Validate selling_price  
        if not self.selling_price or self.selling_price <= 0:
            raise ValidationError("Selling price is required and must be greater than 0.")
            
        # Validate selling price >= cost price
        if self.selling_price < self.cost_price:
            raise ValidationError("Selling price cannot be less than cost price.")

    def save(self, *args, **kwargs):
        """Override save to call clean validation"""
        self.clean()
        super().save(*args, **kwargs)


    def __str__(self):
        return self.name
    
    @property
    def profit_margin(self):
        """Calculate profit margin percentage"""
        if self.cost_price > 0:
            return ((self.selling_price - self.cost_price) / self.cost_price) * 100
        return 0
    
    @property
    def profit_amount(self):
        """Calculate profit amount"""
        return self.selling_price - self.cost_price


def discount_for(kind, value, subtotal):
    """The money a quote's discount takes off its subtotal."""
    if kind == "percent":
        return (subtotal * value / 100).quantize(Decimal("0.01"))
    return value if kind == "amount" else Decimal("0.00")


def discount_shares(discount, line_totals):
    """Each line's part of the discount. The parts add up to the whole."""
    subtotal = sum(line_totals, Decimal("0.00"))
    shares, running, taken = [], Decimal("0.00"), Decimal("0.00")
    for line in line_totals:
        running += line
        upto = (discount * running / subtotal).quantize(Decimal("0.01")) if subtotal else taken
        shares.append(upto - taken)
        taken = upto
    return shares


class Quote(models.Model):
    company_profile = models.ForeignKey(
        "Company", on_delete=models.PROTECT, related_name="quotes", verbose_name="Company",
        null=True, blank=True
    )
    customer_profile = models.ForeignKey(
        "Coustomer", on_delete=models.PROTECT, related_name="quotes"
    )
    quote_date = models.DateTimeField(default=timezone.now)  # Add default date field
    created_at = models.DateTimeField(
        auto_now_add=True
    )  # Track when the quote was created
    updated_at = models.DateTimeField(default=timezone.now)
    tax_profile = models.ForeignKey(
        "Tax", on_delete=models.SET_NULL, null=True, blank=True, related_name="quotes"
    )  # Reference to Tax profile
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=4, default=0.00
    )  # Stored effective tax rate for this quote
    tax_name = models.CharField(max_length=100, blank=True, default="")
    customer_name = models.CharField(max_length=100, blank=True, default="")
    customer_phone = models.CharField(max_length=30, blank=True, default="")
    company_snapshot = models.JSONField(null=True, blank=True)
    # One discount on the subtotal, before tax: what was typed, and the money.
    discount_type = models.CharField(
        max_length=7,
        choices=[("percent", "Percentage"), ("amount", "Amount")],
        blank=True,
        default="",
    )
    discount_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20,
        choices=[("active", "Active"), ("accepted", "Accepted")],
        default="active",
    )

    def save(self, *args, **kwargs):
        if self._state.adding:
            if not self.customer_name and self.customer_profile_id:
                self.customer_name = self.customer_profile.name
                self.customer_phone = self.customer_profile.phone or ""
            if self.company_snapshot is None and self.company_profile_id:
                self.company_snapshot = company_snapshot_dict(self.company_profile)
            if not self.tax_name and self.tax_profile_id:
                self.tax_name = self.tax_profile.name
        super().save(*args, **kwargs)

    def __str__(self):
        name = self.customer_name or (
            self.customer_profile.name if self.customer_profile_id else ""
        )
        return f"Quote for {name} on {self.quote_date.strftime('%Y-%m-%d')}"

    def subtotal(self):
        # Calculate the total of all quote items before tax
        return sum((item.total_price for item in self.items.all()), Decimal("0.00"))

    def net_subtotal(self):
        """The subtotal after the discount; what is taxed."""
        return self.subtotal() - self.discount_amount

    def tax_amount(self):
        # Always use the quote's own stored tax rate
        return self.net_subtotal() * self.tax_rate

    def get_effective_tax_rate(self):
        """Get the stored effective tax rate for this quote"""
        return self.tax_rate

    def get_effective_tax_rate_percentage(self):
        """Get the stored effective tax rate as a percentage for display"""
        return self.tax_rate * 100

    def get_tax_display_name(self):
        """Get display name for the stored tax applied to this quote"""
        if self.tax_name:
            return self.tax_name
        return f"Manual Rate ({self.tax_rate * 100}%)"

    def total(self):
        # Calculate the grand total including tax
        return self.net_subtotal() + self.tax_amount()

    def total_cost(self):
        """Calculate total cost of all items in the quote"""
        return sum((item.item_cost_total for item in self.items.all()), Decimal("0.00"))

    def total_profit(self):
        """Calculate total profit of the quote (selling price - cost price)"""
        return self.net_subtotal() - self.total_cost()

    def profit_margin_percentage(self):
        """Calculate profit margin as percentage"""
        total_cost = self.total_cost()
        if total_cost > 0:
            return (self.total_profit() / total_cost) * 100
        return Decimal("0")


class QuoteItem(models.Model):
    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    product_name = models.CharField(max_length=100, blank=True, default="")
    product_model_number = models.CharField(max_length=50, blank=True, default="")
    product_manufacturer = models.CharField(max_length=100, blank=True, default="")
    product_description = models.TextField(blank=True, default="")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    # Snapshot at quote time — edit on quote does not change Product.cost_price
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)

    def save(self, *args, **kwargs):
        if self._state.adding and not self.product_name and self.product_id:
            for field, value in product_snapshot_dict(self.product).items():
                setattr(self, field, value)
        super().save(*args, **kwargs)

    def __str__(self):
        name = self.product_name or (self.product.name if self.product_id else "")
        return f"Quote for {name} - {self.quantity} units"

    @property
    def item_cost_total(self):
        """Calculate total cost for this item"""
        if self.cost_price:
            return self.quantity * self.cost_price
        return Decimal("0.00")

    @property
    def item_profit(self):
        """Calculate profit for this item"""
        return self.total_price - self.item_cost_total

    @property
    def item_profit_margin(self):
        """Calculate profit margin percentage for this item"""
        if self.item_cost_total > 0:
            return (self.item_profit / self.item_cost_total) * 100
        return Decimal("0")


class Coustomer(models.Model):
    # Basic Information
    name = models.CharField(max_length=100, verbose_name="Customer Name")
    phone = models.CharField(max_length=30, blank=True, null=True, verbose_name="Phone Number")

    def __str__(self):
        return self.name


class DocumentCounter(models.Model):
    doc_type = models.CharField(max_length=10)  # "DN"
    year = models.PositiveIntegerField()
    last_seq = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("doc_type", "year")

    @classmethod
    def next_number(cls, doc_type):
        """Return the next document number; call inside transaction.atomic()."""
        year = timezone.localdate().year
        counter, _ = cls.objects.get_or_create(doc_type=doc_type, year=year)
        counter.last_seq = models.F("last_seq") + 1
        counter.save(update_fields=["last_seq"])
        counter.refresh_from_db()
        return f"{doc_type}-{year}-{counter.last_seq:04d}"


class DeliveryNote(models.Model):
    delivery_number = models.CharField(max_length=20, unique=True)
    quote = models.ForeignKey(
        "Quote", on_delete=models.PROTECT, related_name="delivery_notes"
    )
    status = models.CharField(
        max_length=20,
        choices=[("pending", "Pending"), ("delivered", "Delivered")],
        default="pending",
    )
    delivery_date = models.DateTimeField(null=True, blank=True)
    received_by = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.delivery_number


class DeliveryNoteItem(models.Model):
    delivery_note = models.ForeignKey(
        DeliveryNote, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    product_name = models.CharField(max_length=100, blank=True, default="")
    product_model_number = models.CharField(max_length=50, blank=True, default="")
    product_manufacturer = models.CharField(max_length=100, blank=True, default="")
    product_description = models.TextField(blank=True, default="")
    quantity = models.PositiveIntegerField()

    def save(self, *args, **kwargs):
        if self._state.adding and not self.product_name and self.product_id:
            for field, value in product_snapshot_dict(self.product).items():
                setattr(self, field, value)
        super().save(*args, **kwargs)

    def __str__(self):
        name = self.product_name or (self.product.name if self.product_id else "")
        return f"{self.delivery_note.delivery_number}: {name} - {self.quantity} units"


class UserAISettings(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_settings",
    )
    base_url = models.URLField(max_length=500, blank=True, default="")
    model_id = models.CharField(max_length=200, blank=True, default="")
    encrypted_api_key = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"AI settings for {self.user_id}"


class RecoveryCode(models.Model):
    """The hash of the code that resets a forgotten password."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recovery_code",
    )
    code_hash = models.CharField(max_length=128)


class RecoveryGuard(models.Model):
    """Recovery codes tried lately. One row for all usernames, so the limit
    says nothing about which names exist."""

    failures = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)


class PrintPreset(models.Model):
    # Exactly one row per (owner, document_type): the user's customization of
    # the built-in template.  When no row exists the factory default is used.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="print_presets",
    )
    document_type = models.CharField(max_length=20)
    config = models.JSONField()
    config_version = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "document_type"],
                name="uniq_preset_owner_type",
            )
        ]
        ordering = ["document_type", "id"]

    def __str__(self):
        return f"{self.document_type} template ({self.owner_id})"
