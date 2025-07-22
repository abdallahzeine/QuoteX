# Import all views to maintain backward compatibility
from .base_views import index, dashboard
from .product_views import (
    product_list, product_add, product_edit, product_delete, product_bulk_delete,
    search_products, ocr_extract_products, ocr_product_form, product_view 
)
from .customer_views import (
    customer_list, customer_add, customer_delete, search_customers
)
from .quote_views import (
    quote_list, quote_add, quote_delete, quote_view, quote_edit,
    quote_pdf, quote_print, quote_print_preview, quote_print_direct
)
from .tax_views import (
    tax_list, tax_add, tax_edit, tax_delete, tax_toggle_active
)
from .company_views import (
    companies, company_add, company_edit, company_delete, search_companies
)
from .preferences_views import (
    user_preferences_view
)
from .auth_views import (
    user_login, user_logout
)

# Export all views for backward compatibility
__all__ = [
    'index', 'dashboard',
    'product_list', 'product_add', 'product_edit', 'product_delete', 'product_bulk_delete',
    'search_products', 'ocr_extract_products', 'ocr_product_form', 'product_view',
    'customer_list', 'customer_add', 'customer_delete', 'search_customers',
    'quote_list', 'quote_add', 'quote_delete', 'quote_view', 'quote_edit',
    'quote_pdf', 'quote_print', 'quote_print_preview', 'quote_print_direct',
    'tax_list', 'tax_add', 'tax_edit', 'tax_delete', 'tax_toggle_active',
    'companies', 'company_add', 'company_edit', 'company_delete', 'search_companies',
    'user_preferences_view',
    'user_login', 'user_logout'
]
