"""Invoice tools (SPEC 8.3). Contract stub: the declarations are final, the handlers are
not written yet. Follow ``taxes.py``.

Refs: ``record_ref("invoice", id, invoice_number)``. Payloads:
``payloads.invoices.invoice_list_payload``, ``invoice_detail_payload``.
"""

from agent.tools.base import Risk

from ._adapter import DATE_ARG, PAGE_ARG, erp_tool, id_arg, text_arg

INVOICE_ID = id_arg("invoice")


def _list(ctx, args):
    """``invoices.list_invoices(customer=customer_name, status, date_from, date_to,
    page)``; ``page_result(..., kind="invoice", noun="invoice",
    label=lambda row: row["invoice_number"])``."""
    raise NotImplementedError


def _get(ctx, args):
    """``invoices.get_invoice(invoice_id)``."""
    raise NotImplementedError


def _create(ctx, args):
    """``source`` "sales_order": ``create_invoice_from_sales_order(source_id,
    delivery_note_id)``; "delivery_note": ``create_invoice_from_delivery_note(source_id)``;
    "quote": ``create_invoice_from_quote(source_id)``. ``delivery_note_id`` with another
    source is an error result. A duplicate is a RuleViolation with details ``invoice``."""
    raise NotImplementedError


def _set_payment(ctx, args):
    """``paid`` true: ``mark_invoice_paid(invoice_id, **given)`` passing only the payment
    fields present in ``args`` (an absent field keeps the stored value; "" clears it). ``paid`` false: ``mark_invoice_unpaid(invoice_id)``."""
    raise NotImplementedError


def _revert(ctx, args):
    """``get_invoice`` for the label, then ``revert_invoice``; ``deleted_result``."""
    raise NotImplementedError


TOOLS = (
    erp_tool(
        "invoice_list",
        "List invoices, newest first, 10 per page, filtered by customer name, status and "
        "date range. Returns a page envelope.",
        risk=Risk.READ, uses=("invoices.list_invoices",), handler=_list,
        properties={"customer_name": text_arg("Text to look for in the customer's name."),
                    "status": {"type": "string", "enum": ["unpaid", "paid"]},
                    "date_from": DATE_ARG, "date_to": DATE_ARG, "page": PAGE_ARG},
        renames={"customer_name": "customer"},
    ),
    erp_tool(
        "invoice_get",
        "Get one invoice with items, totals and payment details.",
        risk=Risk.READ, uses=("invoices.get_invoice",), handler=_get,
        properties={"invoice_id": INVOICE_ID}, required=("invoice_id",),
    ),
    erp_tool(
        "invoice_create",
        "Create an invoice from a sales order (optionally for one of its delivery notes), "
        "from a delivery note, or directly from a quote. Each source is invoiced once.",
        risk=Risk.WRITE,
        uses=("invoices.create_invoice_from_sales_order",
              "invoices.create_invoice_from_delivery_note", "invoices.create_invoice_from_quote"),
        handler=_create,
        properties={"source": {"type": "string",
                               "enum": ["sales_order", "delivery_note", "quote"]},
                    "source_id": id_arg("source document"),
                    "delivery_note_id": id_arg("delivery note (only with a sales_order source)")},
        required=("source", "source_id"),
    ),
    erp_tool(
        "invoice_set_payment",
        "Mark an invoice paid (with optional payment method and reference) or unpaid. An "
        "omitted payment field keeps its value; an empty string clears it.",
        risk=Risk.WRITE, uses=("invoices.mark_invoice_paid", "invoices.mark_invoice_unpaid"),
        handler=_set_payment,
        properties={"invoice_id": INVOICE_ID, "paid": {"type": "boolean"},
                    "payment_method": text_arg("For example cash or bank transfer.",
                                               max_length=50),
                    "payment_reference": text_arg("Receipt or transfer reference.",
                                                  max_length=100)},
        required=("invoice_id", "paid"),
    ),
    erp_tool(
        "invoice_revert",
        "Revert (delete) an invoice. Irreversible.",
        risk=Risk.DESTRUCTIVE, uses=("invoices.get_invoice", "invoices.revert_invoice"),
        handler=_revert, properties={"invoice_id": INVOICE_ID}, required=("invoice_id",),
    ),
)
