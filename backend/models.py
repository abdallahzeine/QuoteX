from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Company(models.Model):
    name = models.CharField(max_length=200, verbose_name="Company Name")
    email = models.EmailField(blank=True, null=True, verbose_name="Email")
    phone = models.CharField(max_length=15, blank=True, null=True, verbose_name="Phone")
    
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
        return f"{self.name} ({self.rate * 100}%)"

    def get_percentage(self):
        """Return rate as percentage for display"""
        return self.rate * 100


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
    tax_profile = models.ForeignKey(
        "Tax", on_delete=models.SET_NULL, null=True, blank=True, related_name="quotes"
    )  # Reference to Tax profile
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=4, default=Decimal("0.00")
    )  # Fallback tax rate field
    status = models.CharField(
        max_length=20,
        choices=[("active", "Active"), ("accepted", "Accepted")],
        default="active",
    )

    def __str__(self):
        return f"Quote for {self.customer_profile.name} on {self.quote_date.strftime('%Y-%m-%d')}"

    def subtotal(self):
        # Calculate the total of all quote items before tax
        return sum(item.total_price for item in self.items.all())

    def tax_amount(self):
        # Calculate the tax amount using tax profile if available, otherwise use manual rate
        if self.tax_profile and self.tax_profile.is_active:
            return self.subtotal() * self.tax_profile.rate
        return self.subtotal() * self.tax_rate

    def get_effective_tax_rate(self):
        """Get the effective tax rate being used for this quote"""
        if self.tax_profile and self.tax_profile.is_active:
            return self.tax_profile.rate
        return self.tax_rate

    def get_effective_tax_rate_percentage(self):
        """Get the effective tax rate as a percentage for display in forms"""
        return self.get_effective_tax_rate() * 100

    def get_tax_display_name(self):
        """Get display name for the tax being applied"""
        if self.tax_profile and self.tax_profile.is_active:
            return self.tax_profile.name
        return f"Manual Rate ({self.get_effective_tax_rate() * 100}%)"

    def total(self):
        # Calculate the grand total including tax
        return self.subtotal() + self.tax_amount()
    
    def total_cost(self):
        """Calculate total cost of all items in the quote"""
        return sum(item.item_cost_total for item in self.items.all())
    
    def total_profit(self):
        """Calculate total profit of the quote (selling price - cost price)"""
        return self.subtotal() - self.total_cost()
    
    def profit_margin_percentage(self):
        """Calculate profit margin as percentage"""
        total_cost = self.total_cost()
        if total_cost > 0:
            return (self.total_profit() / total_cost) * 100
        return 0


class QuoteItem(models.Model):
    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    # Snapshot at quote time — edit on quote does not change Product.cost_price
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"Quote for {self.product.name} - {self.quantity} units"
    
    @property
    def item_cost_total(self):
        """Calculate total cost for this item"""
        if self.cost_price:
            return self.quantity * self.cost_price
        return 0
    
    @property
    def item_profit(self):
        """Calculate profit for this item"""
        return self.total_price - self.item_cost_total
    
    @property
    def item_profit_margin(self):
        """Calculate profit margin percentage for this item"""
        if self.item_cost_total > 0:
            return (self.item_profit / self.item_cost_total) * 100
        return 0


class Coustomer(models.Model):
    # Basic Information
    name = models.CharField(max_length=100, verbose_name="Customer Name")
    phone = models.CharField(max_length=15, blank=True, null=True, verbose_name="Phone Number")

    def __str__(self):
        return self.name


class CustomerAction(models.Model):
    """A follow-up action / to-do item attached to a customer profile."""

    customer = models.ForeignKey(
        Coustomer, on_delete=models.CASCADE, related_name="actions"
    )
    title = models.CharField(max_length=200, verbose_name="Title")
    note = models.TextField(blank=True, default="", verbose_name="Note")
    done = models.BooleanField(default=False, verbose_name="Completed")
    due_date = models.DateField(blank=True, null=True, verbose_name="Due Date")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Customer Action"
        verbose_name_plural = "Customer Actions"
        # Open items first, then by due date, newest created on top.
        ordering = ["done", "due_date", "-created_at"]

    def __str__(self):
        return f"{self.title} ({self.customer.name})"


class DocumentCounter(models.Model):
    doc_type = models.CharField(max_length=10)  # "SO" | "DN" | "INV"
    year = models.PositiveIntegerField()
    last_seq = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("doc_type", "year")

    @classmethod
    def next_number(cls, doc_type):
        """Return the next document number; call inside transaction.atomic()."""
        year = timezone.now().year
        counter, _ = cls.objects.get_or_create(doc_type=doc_type, year=year)
        counter.last_seq = models.F("last_seq") + 1
        counter.save(update_fields=["last_seq"])
        counter.refresh_from_db()
        return f"{doc_type}-{year}-{counter.last_seq:04d}"


class SalesOrder(models.Model):
    order_number = models.CharField(max_length=20, unique=True)
    quote = models.OneToOneField(
        Quote, on_delete=models.PROTECT, related_name="sales_order"
    )
    company_profile = models.ForeignKey(
        "Company",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sales_orders",
    )
    customer_profile = models.ForeignKey(
        "Coustomer", on_delete=models.PROTECT, related_name="sales_orders"
    )
    tax_profile = models.ForeignKey(
        "Tax",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_orders",
    )  # Kept for tax reference and auditing only
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=4, default=Decimal("0.00")
    )  # Frozen snapshot copied from the quote at conversion time
    status = models.CharField(
        max_length=20,
        choices=[("confirmed", "Confirmed"), ("fulfilled", "Fulfilled")],
        default="confirmed",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.order_number

    def subtotal(self):
        # Calculate the total of all sales order items before tax
        return sum(item.total_price for item in self.items.all())

    def tax_amount(self):
        # Use the frozen tax_rate snapshot; tax_profile is reference-only.
        return self.subtotal() * self.tax_rate

    def get_effective_tax_rate(self):
        """Get the frozen tax rate snapshot for this sales order."""
        return self.tax_rate

    def get_effective_tax_rate_percentage(self):
        """Get the effective tax rate as a percentage for display"""
        return self.get_effective_tax_rate() * 100

    def get_tax_display_name(self):
        """Get the tax display name without changing the frozen rate."""
        if self.tax_profile:
            return self.tax_profile.name
        return f"Manual Rate ({self.get_effective_tax_rate() * 100}%)"

    def total(self):
        # Calculate the grand total including tax
        return self.subtotal() + self.tax_amount()


class SalesOrderItem(models.Model):
    sales_order = models.ForeignKey(
        SalesOrder, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    # Snapshot at conversion time — parity with QuoteItem
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.sales_order.order_number}: {self.product.name} - {self.quantity} units"


class DeliveryNote(models.Model):
    delivery_number = models.CharField(max_length=20, unique=True)
    sales_order = models.ForeignKey(
        "SalesOrder",
        on_delete=models.PROTECT,
        related_name="delivery_notes",
        null=True,
        blank=True,
    )
    # Direct origin: a delivery note can be created straight from a quote
    # (free chain) without an intermediate sales order.
    quote = models.ForeignKey(
        "Quote",
        on_delete=models.PROTECT,
        related_name="delivery_notes",
        null=True,
        blank=True,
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
    quantity = models.PositiveIntegerField()

    def __str__(self):
        return f"{self.delivery_note.delivery_number}: {self.product.name} - {self.quantity} units"


class Invoice(models.Model):
    invoice_number = models.CharField(max_length=20, unique=True)
    sales_order = models.OneToOneField(
        "SalesOrder",
        on_delete=models.PROTECT,
        related_name="invoice",
        null=True,
        blank=True,
    )
    # Direct origin: an invoice can be created straight from a quote
    # (free chain) without an intermediate sales order.
    quote = models.ForeignKey(
        "Quote",
        on_delete=models.PROTECT,
        related_name="invoices",
        null=True,
        blank=True,
    )
    delivery_note = models.ForeignKey(
        "DeliveryNote",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices",
    )
    company_profile = models.ForeignKey(
        "Company",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices",
    )
    customer_profile = models.ForeignKey(
        "Coustomer", on_delete=models.PROTECT, related_name="invoices"
    )
    tax_profile = models.ForeignKey(
        "Tax",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices",
    )  # Kept for reference and auditing only; not used for calculations
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=4, default=Decimal("0.00")
    )  # Frozen snapshot copied from the SalesOrder
    status = models.CharField(
        max_length=20,
        choices=[("unpaid", "Unpaid"), ("paid", "Paid")],
        default="unpaid",
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(max_length=50, blank=True, default="")
    payment_reference = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.invoice_number

    def subtotal(self):
        # Calculate the total of all invoice items before tax
        return sum(item.total_price for item in self.items.all())

    def tax_amount(self):
        # Use the frozen tax_rate snapshot; tax_profile is reference-only.
        return self.subtotal() * self.tax_rate

    def get_effective_tax_rate(self):
        """Get the effective tax rate being used for this invoice"""
        return self.tax_rate

    def get_effective_tax_rate_percentage(self):
        """Get the effective tax rate as a percentage for display"""
        return self.get_effective_tax_rate() * 100

    def get_tax_display_name(self):
        """Get display name for the tax being applied"""
        if self.tax_profile:
            return self.tax_profile.name
        return f"Manual Rate ({self.get_effective_tax_rate() * 100}%)"

    def total(self):
        # Calculate the grand total including tax
        return self.subtotal() + self.tax_amount()


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("Product", on_delete=models.PROTECT)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)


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
