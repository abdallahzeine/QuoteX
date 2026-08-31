# Import all forms to maintain backward compatibility  
from .tax_forms import tax_form
from .product_forms import product_form
from .customer_forms import customer_form, customer_action_form
from .company_forms import company_form
from .quote_forms import quote_form, quote_item_form

# Keep the original forms import for backward compatibility
# This is to maintain compatibility with existing imports from froms.py

__all__ = [
    'tax_form',
    'product_form', 
    'customer_form',
    'customer_action_form',
    'company_form',
    'quote_form',
    'quote_item_form'
]
