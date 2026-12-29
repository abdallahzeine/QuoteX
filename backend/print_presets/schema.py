"""Canonical schema constants for print preset configurations.

The schema is deliberately kept in Python rather than a database table.  The
factory configurations are versioned in code and user-owned configurations are
validated against these constants before they are persisted.
"""

DOCUMENT_TYPES = ("quote", "delivery_note")
CONFIG_VERSION = 2

# Built-in sections.  ``signature`` is a renderer-owned section used by
# delivery notes; it is not a user-editable text block.  ``footer`` is always
# the page band at the bottom, so its position in the list has no effect.
SECTION_IDS = (
    "header",        # company info + document title/number/date/reference
    "customer",      # customer table; label configurable per preset
    "items",         # items table
    "totals",        # subtotal/tax/total (only meaningful when prices show)
    "terms",         # terms & conditions list
    "signature",     # renderer-owned received-by/signature/date grid
    "footer",        # footer text / page number
)

# Field ids are grouped by the area in which the renderer displays them.
FIELD_IDS = (
    "company.name",
    "company.email",
    "company.phone",
    "company.website",
    "company.logo",
    "company.address",
    "company.tax_code",
    "company.commercial_registration",
    "customer.name",
    "customer.phone",
    "doc.title",
    "doc.number",
    "doc.date",
    "doc.due_date",
    # Origin document reference: the quote a delivery note was made from.
    "doc.reference",
    "doc.page_number",
    "totals.subtotal",
    "totals.discount",
    "totals.tax",
    "totals.total",
)

ITEM_COLUMN_IDS = (
    "index",
    "name",
    "description",
    "model_number",
    "manufacturer",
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

# The allowed values of each ``style`` key.
STYLE_CHOICES = {
    "theme": (
        "blueprint",
        "corporate",
        "elegant",
        "executive",
        "forest",
        "minimal",
        "modern",
        "professional",
        "vivid",
    ),
    "font": ("theme", "sans", "serif"),
    "page_size": ("a4", "letter"),
    "density": ("compact", "comfortable", "spacious"),
    "table_style": ("line", "grid", "minimal", "striped", "bordered", "primary-header"),
    "header_layout": ("logo-left", "logo-right", "centered"),
    "logo_size": ("small", "medium", "large"),
}
STYLE_KEYS = (*STYLE_CHOICES, "accent_color", "running_header")

CURRENCY_MAX_LEN = 8
DUE_DAYS_MAX = 365
TERMS_TEXT_MAX_LEN = 2000
FOOTER_TEXT_MAX_LEN = 200
WATERMARK_MAX_LEN = 40
SIGNATURE_LABEL_MAX_COUNT = 4

# What one document type cannot print: section, field, column and placement ids,
# and top-level keys. Its templates neither offer nor keep these.
NOT_PRINTED = {
    # A quote refers to no other document and nobody signs for receiving it.
    "quote": frozenset({"doc.reference", "receiver_line"}),
    # A delivery note shows no money.
    "delivery_note": frozenset(
        {
            "totals",
            "totals.subtotal",
            "totals.discount",
            "totals.tax",
            "totals.total",
            "unit_price",
            "total_price",
            "totals_after",
            "currency",
        }
    ),
}


def printed(ids, document_type):
    """Those of `ids` that `document_type` can print, in the same order."""
    hidden = NOT_PRINTED.get(document_type, frozenset())
    return tuple(item for item in ids if item not in hidden)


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
    "style",
    "currency",
    "due_days",
    "terms_text",
    "footer_text",
    "watermark",
    "signature_labels",
    # Which of signature_labels the receiver's name is written on, from 0.
    "receiver_line",
)
