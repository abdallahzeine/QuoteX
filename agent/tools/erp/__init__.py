"""ERP toolsets: the only code that imports ``backend`` (SPEC 2.3, 8.3).

Each domain module exposes ``TOOLS``, a tuple of ``Tool`` declared with
``_adapter.erp_tool``. ``erp_tools()`` collects them in a fixed order. The modules are
imported on first call, so importing this package does not load ``backend``.

``UNUSED_SERVICE_FUNCTIONS`` is the exclusion list of the coverage contract (SPEC 8.3, 17):
every name in a ``backend.services.<domain>.__all__`` is in some tool's ``uses`` or here,
with the reason it needs no tool.
"""

from importlib import import_module

ERP_MODULES = (
    "taxes", "customers", "companies", "products", "quotes", "sales_orders",
    "delivery_notes", "invoices", "dashboard", "print_templates",
)

UNUSED_SERVICE_FUNCTIONS = {
    "customers.search_customers": "Selector for the quote form; customer_search pages instead.",
    "customers.list_customer_actions": "customer_get returns the actions with the profile.",
    "products.search_products": "Selector for the quote form; product_search pages instead.",
    "products.list_manufacturers": "Filter values for the product form; not a task.",
    "products.delete_product": "product_delete uses delete_products for one or many ids.",
    "quotes.quote_form_options": "Form choices; the list tools give the same records.",
}


def erp_tools() -> tuple:
    return tuple(tool for name in ERP_MODULES
                 for tool in import_module(f"{__name__}.{name}").TOOLS)
