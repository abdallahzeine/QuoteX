"""Canonical schema constants for print preset configurations.

The schema is deliberately kept in Python rather than a database table.  The
factory configurations are versioned in code and user-owned configurations are
validated against these constants before they are persisted.
"""

DOCUMENT_TYPES = ("quote", "sales_order", "delivery_note", "invoice")
CONFIG_VERSION = 1

# Built-in sections.  ``signature`` is a renderer-owned section used by
# delivery notes; it is not a user-editable text block.
SECTION_IDS = (
    "header",        # company info + document title/number/date/reference
    "customer",      # customer table; label configurable per preset
    "items",         # items table
    "totals",        # subtotal/tax/total (only meaningful when prices show)
    "payment_status",# invoice PAID/UNPAID status box
    "terms",         # terms & conditions list
    "signature",     # renderer-owned received-by/signature/date grid
    "footer",        # tax registration / commercial registration / page no.
)

# Field ids are grouped by the area in which the renderer displays them.
FIELD_IDS = (
    "company.name",
    "company.email",
    "company.phone",
    "company.website",
    "company.logo",
    "company.tax_code",
    "company.commercial_registration",
    "customer.name",
    "customer.phone",
    "doc.title",
    "doc.number",
    "doc.date",
    # General parent/origin document reference.  For example, this is the
    # quote id on a sales order and the sales-order number on an invoice or DN.
    "doc.reference",
    "totals.subtotal",
    "totals.tax",
    "totals.total",
)

ITEM_COLUMN_IDS = (
    "index",
    "name",
    "description",
    "quantity",
    "unit_price",
    "total_price",
)

CUSTOM_BLOCK_PLACEMENTS = (
    "header_after",
    "customer_after",
    "items_after",
    "totals_after",
    "terms_before",
    "terms_after",
)

LABEL_MAX_LEN = 80
CUSTOM_BLOCK_TITLE_MAX_LEN = 120
CUSTOM_BLOCK_CONTENT_MAX_LEN = 2000
CUSTOM_BLOCK_MAX_COUNT = 8

# Top-level keys are intentionally explicit so validation can reject a typo
# rather than silently persisting a setting the renderer cannot understand.
TOP_LEVEL_KEYS = (
    "version",
    "document_type",
    "title",
    "number_label",
    "sections",
    "fields",
    "item_columns",
    "custom_blocks",
)
