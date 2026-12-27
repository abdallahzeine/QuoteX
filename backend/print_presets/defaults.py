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
    "totals.tax": "Tax",
    "totals.total": "Total",
    "payment.method": "Payment method",
    "payment.reference": "Payment reference",
    "payment.paid_date": "Paid on",
}

_DEFAULT_ITEM_COLUMN_LABELS = {
    "index": "#",
    "name": "Item",
    "model_number": "Model no.",
    "manufacturer": "Manufacturer",
    "quantity": "Qty",
    "unit_price": "Unit price",
    "total_price": "Total",
}

_DEFAULT_SIGNATURE_LABELS = ("Received by", "Signature", "Date")


def _fields(*, reference_visible, due_date_visible, due_date_label):
    hidden = set()
    if not reference_visible:
        hidden.add("doc.reference")
    if not due_date_visible:
        hidden.add("doc.due_date")
    fields = {
        field_id: {
            "visible": field_id not in hidden,
            "label": _DEFAULT_FIELD_LABELS[field_id],
        }
        for field_id in FIELD_IDS
    }
    fields["doc.due_date"]["label"] = due_date_label
    return fields


def _item_columns(show_prices=True):
    hidden = {"manufacturer"}
    if not show_prices:
        hidden |= {"unit_price", "total_price"}
    return [
        {
            "id": column_id,
            "visible": column_id not in hidden,
            "label": _DEFAULT_ITEM_COLUMN_LABELS[column_id],
        }
        for column_id in ITEM_COLUMN_IDS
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
    due_date_visible=False,
    due_date_label="Due date",
    due_days=None,
    terms_text="",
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
        "fields": _fields(
            reference_visible=reference_visible,
            due_date_visible=due_date_visible,
            due_date_label=due_date_label,
        ),
        "item_columns": _item_columns(show_prices=show_prices),
        "custom_blocks": [],
        "style": _style(),
        "currency": "",
        "due_days": due_days,
        "terms_text": terms_text,
        "footer_text": "",
        "watermark": "",
        "signature_labels": list(_DEFAULT_SIGNATURE_LABELS),
    }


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
    "sales_order": _config(
        "sales_order",
        "Sales Order",
        "Order no.",
        "Sold to",
        reference_visible=True,
    ),
    "delivery_note": _config(
        "delivery_note",
        "Delivery Note",
        "Delivery no.",
        "Deliver to",
        show_prices=False,
        totals_visible=False,
        terms_visible=False,
        signature_visible=True,
        reference_visible=True,
    ),
    "invoice": _config(
        "invoice",
        "Invoice",
        "Invoice no.",
        "Bill to",
        payment_visible=True,
        reference_visible=True,
        due_date_visible=True,
        due_days=30,
        terms_text="Payment is due within {days} days of the invoice date.",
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
