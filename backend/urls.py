from django.urls import path
from . import views

urlpatterns = [
    # Authentication
    path("login/", views.user_login, name="login"),
    path("logout/", views.user_logout, name="logout"),
    # Main views
    path("", views.index, name="index"),  
    path("dashboard/", views.dashboard, name="dashboard"),  
    path("products/", views.product_list, name="products"),  
    path("products/add/", views.product_add, name="product_add"),  
    path("products/<int:product_id>/", views.product_view, name="product_view"),  # Product view page
    path("products/<int:product_id>/edit/", views.product_edit, name="product_edit"),  # Product edit view
    path("products/<int:product_id>/delete/", views.product_delete, name="product_delete"),  # Product delete view
    path("products/bulk-delete/", views.product_bulk_delete, name="product_bulk_delete"),  # Bulk delete products
    path("quotes/", views.quote_list, name="quotes"),  
    path("quotes/add/", views.quote_add, name="quote_add"),  
    path(
        "quotes/<int:quote_id>/delete/", views.quote_delete, name="quote_delete"
    ),  # Quote delete view
    path(
        "quotes/<int:quote_id>/", views.quote_view, name="quote_view"
    ),  # Quote view/details
    path(
        "quotes/<int:quote_id>/edit/", views.quote_edit, name="quote_edit"
    ),  # Quote edit view
    # Print/PDF generation views
    path("quotes/<int:quote_id>/pdf/", views.quote_pdf, name="quote_pdf"),
    path("quotes/<int:quote_id>/print/", views.quote_print_preview, name="quote_print_preview"),
    path("quotes/<int:quote_id>/print-direct/", views.quote_print_direct, name="quote_print_direct"),
    path("products/search/", views.search_products, name="search_products"),
    # OCR product extraction
    path("products/ocr/", views.ocr_extract_products, name="ocr_extract_products"),
    path("products/ocr/form/", views.ocr_product_form, name="ocr_product_form"),
    # Customer views
    path("customers/", views.customer_list, name="customer_list"),
    path("customers/add/", views.customer_add, name="customer_add"),
    path(
        "customers/<int:customer_id>/delete/",
        views.customer_delete,
        name="customer_delete",
    ),
    path("customers/search/", views.search_customers, name="search_customers"),
    # Tax management views
    path("taxes/", views.tax_list, name="tax_list"),
    path("taxes/add/", views.tax_add, name="tax_add"),
    path("taxes/<int:tax_id>/edit/", views.tax_edit, name="tax_edit"),
    path("taxes/<int:tax_id>/delete/", views.tax_delete, name="tax_delete"),
    path("taxes/<int:tax_id>/toggle/", views.tax_toggle_active, name="tax_toggle_active"),
    # Company management views
    path("companies/", views.companies, name="companies"),
    path("companies/add/", views.company_add, name="company_add"),
    path("companies/<int:company_id>/edit/", views.company_edit, name="company_edit"),
    path("companies/<int:company_id>/delete/", views.company_delete, name="company_delete"),
    path("companies/search/", views.search_companies, name="search_companies"),
    # User preferences
    path("preferences/", views.user_preferences_view, name="user_preferences"),
]
