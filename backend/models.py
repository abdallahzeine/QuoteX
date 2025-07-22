from django.db import models
from django.utils import timezone


# Global Preferences Model (Singleton Pattern)
class UserPreferences(models.Model):
    # API Configuration
    google_api_key = models.CharField(
        max_length=500, 
        blank=True, 
        null=True, 
        verbose_name="Google API Key",
        help_text="API key for Google GenAI OCR services"
    )
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Global Preferences"
        verbose_name_plural = "Global Preferences"
    
    def __str__(self):
        return "Global Application Preferences"
    
    @classmethod
    def get_or_create_global(cls):
        """Get or create the single global preferences instance"""
        preferences, created = cls.objects.get_or_create(
            id=1,  # Always use ID 1 for the global instance
            defaults={
                'google_api_key': '',
            }
        )
        return preferences
    
    @classmethod
    def get_global(cls):
        """Get the global preferences instance"""
        return cls.get_or_create_global()


# Create your models here.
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
    description = models.TextField()
    product_type = models.CharField(max_length=50)
    manfacturer = models.CharField(max_length=100)
    model_number = models.CharField(max_length=50)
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
        "Company", on_delete=models.CASCADE, related_name="quotes", verbose_name="Company",
        null=True, blank=True
    )  # Reference to Company profile - temporarily nullable for migration
    customer_profile = models.ForeignKey(
        "Coustomer", on_delete=models.CASCADE, related_name="quotes"
    )
    quote_date = models.DateTimeField(default=timezone.now)  # Add default date field
    created_at = models.DateTimeField(
        auto_now_add=True
    )  # Track when the quote was created
    tax_profile = models.ForeignKey(
        "Tax", on_delete=models.SET_NULL, null=True, blank=True, related_name="quotes"
    )  # Reference to Tax profile
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=4, default=0.00
    )  # Fallback tax rate field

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
        return sum(
            item.quantity * (item.product.cost_price if item.product.cost_price else 0)
            for item in self.items.all()
        )
    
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
    product = models.ForeignKey("Product", on_delete=models.CASCADE)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"Quote for {self.product.name} - {self.quantity} units"
    
    @property
    def item_cost_total(self):
        """Calculate total cost for this item"""
        if self.product.cost_price:
            return self.quantity * self.product.cost_price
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
