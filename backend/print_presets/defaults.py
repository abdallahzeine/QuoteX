"""Versioned, built-in print configurations.

These dictionaries are the starting point of every PDF template; see
docs/pdf-documents.md.  They are treated as immutable application data: callers
receive a deep copy through :func:`get_factory_default`, so a request cannot
mutate the in-code defaults.
"""

from copy import deepcopy

from .schema import (
    CONFIG_VERSION,
    DOCUMENT_TYPES,
    FIELD_IDS,
    ITEM_COLUMN_IDS,
    SECTION_IDS,
    printed,
)


# Fields whose value is printed without a label are represented by ``None``.
# Labels carry no trailing colon; the layout separates label from value.
_DEFAULT_FIELD_LABELS = {
    "company.name": None,
    "company.email": None,
    "company.phone": None,
    "company.website": None,
    "company.logo": None,
    "company.address": None,
    "company.tax_code": "Tax registration",
    "company.commercial_registration": "Commercial registration",
    "customer.name": "Customer",
    "customer.phone": "Phone",
    "doc.title": None,
    "doc.number": None,
    "doc.date": "Issue date",
    "doc.due_date": "Due date",
    "doc.reference": "Reference",
    "doc.page_number": None,
    "totals.subtotal": "Subtotal",
    "totals.discount": "Discount",
    "totals.tax": "Tax",
    "totals.total": "Total",
}

_DEFAULT_ITEM_COLUMN_LABELS = {
    "index": "#",
    "name": "Item",
    "description": "Description",
    "model_number": "Model no.",
    "manufacturer": "Manufacturer",
    "quantity": "Qty",
    "unit_price": "Unit price",
    "total_price": "Total",
}

_DEFAULT_SIGNATURE_LABELS = ("Received by", "Signature", "Date")


def _fields(document_type, *, due_date_visible, due_date_label):
    fields = {
        field_id: {
            "visible": field_id != "doc.due_date" or due_date_visible,
            "label": _DEFAULT_FIELD_LABELS[field_id],
        }
        for field_id in printed(FIELD_IDS, document_type)
    }
    fields["doc.due_date"]["label"] = due_date_label
    return fields


def _item_columns(document_type):
    return [
        {
            "id": column_id,
            "visible": column_id != "manufacturer",
            "label": _DEFAULT_ITEM_COLUMN_LABELS[column_id],
        }
        for column_id in printed(ITEM_COLUMN_IDS, document_type)
    ]


def _style():
    return {
        "theme": "modern",
        "accent_color": None,
        "font": "theme",
        "page_size": "a4",
        "density": "comfortable",
        "table_style": "line",
        "header_layout": "logo-left",
        "logo_size": "medium",
        "running_header": True,
    }


def _sections(document_type, customer_label, *, terms_visible, signature_visible):
    visibility = {
        "header": True,
        "customer": True,
        "items": True,
        "totals": True,
        "terms": terms_visible,
        "signature": signature_visible,
        "footer": True,
    }
    sections = []
    for section_id in printed(SECTION_IDS, document_type):
        section = {"id": section_id, "visible": visibility[section_id]}
        if section_id == "customer":
            section["label"] = customer_label
        sections.append(section)
    return sections


def _config(
    document_type,
    title,
    number_label,
    customer_label,
    *,
    terms_visible=True,
    signature_visible=False,
    due_date_visible=False,
    due_date_label="Due date",
    due_days=None,
    terms_text="",
):
    config = {
        "version": CONFIG_VERSION,
        "document_type": document_type,
        # ``title`` and ``number_label`` are top-level schema values so a
        # preset can change the document heading without a custom block.
        "title": title,
        "number_label": number_label,
        "sections": _sections(
            document_type,
            customer_label,
            terms_visible=terms_visible,
            signature_visible=signature_visible,
        ),
        "fields": _fields(
            document_type,
            due_date_visible=due_date_visible,
            due_date_label=due_date_label,
        ),
        "item_columns": _item_columns(document_type),
        "custom_blocks": [],
        "style": _style(),
        "currency": "SAR",
        "due_days": due_days,
        "terms_text": terms_text,
        "footer_text": "",
        "watermark": "",
        "signature_labels": list(_DEFAULT_SIGNATURE_LABELS),
        "receiver_line": 0,
    }
    return {key: config[key] for key in printed(config, document_type)}


_FACTORY_DEFAULTS = {
    "quote": _config(
        "quote",
        "Quotation",
        "Quote no.",
        "Prepared for",
        due_date_visible=True,
        due_date_label="Valid until",
        due_days=14,
        terms_text="This quote is valid for {days} days from the issue date.",
    ),
    "delivery_note": _config(
        "delivery_note",
        "Delivery Note",
        "Delivery no.",
        "Deliver to",
        terms_visible=False,
        signature_visible=True,
    ),
}


def get_factory_default(document_type: str) -> dict:
    """Return an independent copy of one factory configuration.

    ``ValueError`` is used for programmer/API callers that pass an unsupported
    document type; API views validate request values and map that to HTTP 400.
    """

    if document_type not in DOCUMENT_TYPES:
        raise ValueError(f"Unknown document type: {document_type}")
    return deepcopy(_FACTORY_DEFAULTS[document_type])
