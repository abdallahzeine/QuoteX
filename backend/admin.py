from django.contrib import admin

from .models import (
    Company,
    Coustomer,
    CustomerAction,
    DeliveryNote,
    DeliveryNoteItem,
    Invoice,
    InvoiceItem,
    Product,
    PrintPreset,
    Quote,
    QuoteItem,
    SalesOrder,
    SalesOrderItem,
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


class CustomerActionInline(admin.TabularInline):
    model = CustomerAction
    extra = 0


@admin.register(CustomerAction)
class CustomerActionAdmin(admin.ModelAdmin):
    list_display = ("title", "customer", "done", "due_date", "created_at")
    list_filter = ("done",)
    search_fields = ("title", "customer__name", "note")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("customer",)


@admin.register(Tax)
class TaxAdmin(admin.ModelAdmin):
    list_display = ("name", "rate", "is_active")
    list_filter = ("is_active",)


class QuoteItemInline(admin.TabularInline):
    model = QuoteItem
    extra = 0


@admin.register(Quote)
class QuoteAdmin(admin.ModelAdmin):
    list_display = ("id", "customer_profile", "quote_date", "status", "created_at")
    list_filter = ("created_at",)
    search_fields = ("customer_profile__name",)
    inlines = [QuoteItemInline]


class SalesOrderItemInline(admin.TabularInline):
    model = SalesOrderItem
    extra = 0
    can_delete = False
    readonly_fields = ("product", "unit_price", "cost_price", "quantity", "total_price")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SalesOrder)
class SalesOrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer_profile", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("order_number", "customer_profile__name")
    # Price lock: only the status transition is editable; everything else readonly.
    readonly_fields = (
        "order_number",
        "quote",
        "company_profile",
        "customer_profile",
        "tax_profile",
        "tax_rate",
        "created_at",
    )
    inlines = [SalesOrderItemInline]


class DeliveryNoteItemInline(admin.TabularInline):
    model = DeliveryNoteItem
    extra = 0
    can_delete = False
    readonly_fields = ("product", "quantity")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(DeliveryNote)
class DeliveryNoteAdmin(admin.ModelAdmin):
    list_display = ("delivery_number", "sales_order", "status", "delivery_date")
    list_filter = ("status", "created_at")
    search_fields = ("delivery_number", "sales_order__order_number")
    readonly_fields = ("delivery_number", "sales_order", "created_at")
    inlines = [DeliveryNoteItemInline]


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    can_delete = False
    readonly_fields = ("product", "unit_price", "cost_price", "quantity", "total_price")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "sales_order", "status", "paid_at")
    list_filter = ("status", "created_at")
    search_fields = ("invoice_number", "sales_order__order_number", "customer_profile__name")
    readonly_fields = (
        "invoice_number",
        "sales_order",
        "delivery_note",
        "company_profile",
        "customer_profile",
        "tax_profile",
        "tax_rate",
        "created_at",
    )
    inlines = [InvoiceItemInline]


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
