# Backward compatibility imports from organized view modules
# This ensures all existing URL patterns and imports continue to work

from .views.base_views import index, dashboard
from .views.product_views import (
    product_list, product_add, product_edit, product_delete, 
    search_products, ocr_extract_products, ocr_product_form, product_view, product_bulk_delete
)
from .views.customer_views import (
    customer_list, customer_add, customer_delete, search_customers
)
from .views.quote_views import (
    quote_list, quote_add, quote_delete, quote_view, quote_edit
)
from .views.tax_views import (
    tax_list, tax_add, tax_edit, tax_delete, tax_toggle_active
)
from .views.company_views import (
    companies, company_add, company_edit, company_delete, search_companies
)

# This maintains backward compatibility with existing URL patterns
# All views are now properly organized in separate modules
