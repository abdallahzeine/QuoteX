"""Versioned, built-in print configurations.

These dictionaries describe the output produced by the current frontend print
converters.  They are treated as immutable application data: callers receive
deep copies through :func:`get_factory_default` and
:func:`get_factory_defaults`, so a request cannot mutate the in-code defaults.
"""

from copy import deepcopy

from .schema import (
    CONFIG_VERSION,
    DOCUMENT_TYPES,
    FIELD_IDS,
    ITEM_COLUMN_IDS,
    SECTION_IDS,
)


# The current renderer's labels.  Labels that are not independently rendered
# (for example the company heading) are represented by ``None``.
_DEFAULT_FIELD_LABELS = {
    "company.name": None,
    "company.email": None,
    "company.phone": None,
    "company.website": None,
    "company.logo": None,
    "company.tax_code": "Tax Registration:",
    "company.commercial_registration": "Commercial Registration:",
    "customer.name": "Customer:",
    "customer.phone": "Phone:",
    "doc.title": None,
    "doc.number": None,
    "doc.date": "Release date:",
    "doc.reference": None,
    "totals.subtotal": "Subtotal:",
    "totals.tax": "Tax:",
    "totals.total": "Total:",
}

_DEFAULT_ITEM_COLUMN_LABELS = {
    "index": "#",
    "name": "Item Name",
    "description": "Description",
    "quantity": "Qty",
    "unit_price": "Unit Price",
    "total_price": "Total",
}


def _fields(reference_visible=True):
    fields = {
        field_id: {
            "visible": field_id != "doc.reference" or reference_visible,
            "label": _DEFAULT_FIELD_LABELS[field_id],
        }
        for field_id in FIELD_IDS
    }
    return fields


def _item_columns(show_prices=True):
    return [
        {
            "id": column_id,
            "visible": show_prices or column_id not in {"unit_price", "total_price"},
            "label": _DEFAULT_ITEM_COLUMN_LABELS[column_id],
        }
        for column_id in ITEM_COLUMN_IDS
    ]


def _sections(customer_label, *, totals_visible, payment_visible, terms_visible,
              signature_visible):
    visibility = {
        "header": True,
        "customer": True,
        "items": True,
        "totals": totals_visible,
        "payment_status": payment_visible,
        "terms": terms_visible,
        "signature": signature_visible,
        "footer": True,
    }
    sections = []
    for section_id in SECTION_IDS:
        section = {"id": section_id, "visible": visibility[section_id]}
        if section_id == "customer":
            section["label"] = customer_label
        sections.append(section)
    return sections


# Terms text is supplied by the existing document converters from
# ``company.terms`` plus their document-specific fallback; the version-1
# config schema controls the terms section's visibility rather than storing
# dynamic company data in an immutable factory dictionary.


def _config(
    document_type,
    title,
    number_label,
    customer_label,
    *,
    show_prices=True,
    totals_visible=True,
    payment_visible=False,
    terms_visible=True,
    signature_visible=False,
    reference_visible=False,
):
    return {
        "version": CONFIG_VERSION,
        "document_type": document_type,
        # ``title`` and ``number_label`` are top-level schema values so a
        # preset can change the document heading without a custom block.
        "title": title,
        "number_label": number_label,
        "sections": _sections(
            customer_label,
            totals_visible=totals_visible,
            payment_visible=payment_visible,
            terms_visible=terms_visible,
            signature_visible=signature_visible,
        ),
        "fields": _fields(reference_visible=reference_visible),
        "item_columns": _item_columns(show_prices=show_prices),
        "custom_blocks": [],
    }


# Public names make the four versioned built-ins discoverable for code that
# wants to inspect them.  Do not mutate these values; use the accessors below.
QUOTE_FACTORY_DEFAULT = _config(
    "quote",
    "QUOTE",
    "Quote #",
    "Quote To:",
    terms_visible=True,
)
SALES_ORDER_FACTORY_DEFAULT = _config(
    "sales_order",
    "SALES ORDER",
    "Order ",
    "Sold To:",
    reference_visible=True,
    terms_visible=True,
)
DELIVERY_NOTE_FACTORY_DEFAULT = _config(
    "delivery_note",
    "DELIVERY NOTE",
    "Delivery ",
    "Deliver To:",
    show_prices=False,
    totals_visible=False,
    terms_visible=False,
    signature_visible=True,
    reference_visible=True,
)
INVOICE_FACTORY_DEFAULT = _config(
    "invoice",
    "INVOICE",
    "Invoice ",
    "Bill To:",
    payment_visible=True,
    reference_visible=True,
    terms_visible=True,
)

_FACTORY_DEFAULTS = {
    "quote": QUOTE_FACTORY_DEFAULT,
    "sales_order": SALES_ORDER_FACTORY_DEFAULT,
    "delivery_note": DELIVERY_NOTE_FACTORY_DEFAULT,
    "invoice": INVOICE_FACTORY_DEFAULT,
}


def get_factory_default(document_type: str) -> dict:
    """Return an independent copy of one factory configuration.

    ``ValueError`` is used for programmer/API callers that pass an unsupported
    document type; API views validate request values and map that to HTTP 400.
    """

    if document_type not in DOCUMENT_TYPES:
        raise ValueError(f"Unknown document type: {document_type}")
    return deepcopy(_FACTORY_DEFAULTS[document_type])


def get_factory_defaults() -> dict[str, dict]:
    """Return independent copies of all four factory configurations."""

    return {document_type: deepcopy(config) for document_type, config in _FACTORY_DEFAULTS.items()}
