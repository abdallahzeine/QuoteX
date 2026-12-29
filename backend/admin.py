from django.contrib import admin

from .forms import tax_form
from .models import (
    Company,
    Coustomer,
    DeliveryNote,
    DeliveryNoteItem,
    Product,
    PrintPreset,
    Quote,
    QuoteItem,
    Tax,
    UserAISettings,
)


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "phone", "city", "is_active", "created_at")
    list_filter = ("is_active", "created_at", "city")
    search_fields = ("name", "email", "phone", "city")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "model_number",
        "manfacturer",
        "cost_price",
        "selling_price",
    )
    search_fields = ("name", "model_number", "manfacturer")


@admin.register(Coustomer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "phone")
    search_fields = ("name", "phone")


@admin.register(Tax)
class TaxAdmin(admin.ModelAdmin):
    form = tax_form
    list_display = ("name", "percentage", "is_active")
    list_filter = ("is_active",)


class QuoteItemInline(admin.TabularInline):
    model = QuoteItem
    extra = 0
    can_delete = False
    readonly_fields = (
        "product",
        "product_name",
        "product_model_number",
        "product_manufacturer",
        "product_description",
        "unit_price",
        "cost_price",
        "quantity",
        "total_price",
    )

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Quote)
class QuoteAdmin(admin.ModelAdmin):
    list_display = ("id", "customer_name", "quote_date", "status", "created_at", "updated_at")
    list_filter = ("status", "created_at")
    search_fields = ("customer_name", "customer_profile__name")
    readonly_fields = (
        "company_profile",
        "company_snapshot",
        "customer_profile",
        "customer_name",
        "customer_phone",
        "tax_profile",
        "tax_name",
        "tax_percentage",
        "discount_type",
        "discount_value",
        "discount_amount",
        "status",
        "quote_date",
        "created_at",
        "updated_at",
    )
    exclude = ("tax_rate",)
    inlines = [QuoteItemInline]

    @admin.display(description="Tax rate (%)")
    def tax_percentage(self, quote):
        return quote.get_effective_tax_rate_percentage()

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class DeliveryNoteItemInline(admin.TabularInline):
    model = DeliveryNoteItem
    extra = 0
    can_delete = False
    readonly_fields = (
        "product",
        "product_name",
        "product_model_number",
        "product_manufacturer",
        "product_description",
        "quantity",
    )

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryNote)
class DeliveryNoteAdmin(admin.ModelAdmin):
    list_display = ("delivery_number", "quote", "status", "delivery_date")
    list_filter = ("status", "created_at")
    search_fields = ("delivery_number", "quote__customer_name")
    readonly_fields = (
        "delivery_number",
        "quote",
        "status",
        "delivery_date",
        "received_by",
        "created_at",
    )
    inlines = [DeliveryNoteItemInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(UserAISettings)
class UserAISettingsAdmin(admin.ModelAdmin):
    list_display = ("user", "base_url", "model_id", "updated_at")
    search_fields = ("user__username", "model_id")
    readonly_fields = ("encrypted_api_key", "created_at", "updated_at")


@admin.register(PrintPreset)
class PrintPresetAdmin(admin.ModelAdmin):
    list_display = ("id", "document_type", "owner", "config_version", "updated_at")
    list_filter = ("document_type",)
    search_fields = ("owner__username",)
    readonly_fields = ("created_at", "updated_at", "config_version")
