"""Invoice tools (SPEC 8.3).

Refs: ``record_ref("invoice", id, invoice_number)``.
"""

from backend.payloads.invoices import invoice_detail_payload, invoice_list_payload
from backend.services import invoices

from agent.tools.base import Risk, ToolResult

from ._adapter import (DATE_ARG, PAGE_ARG, deleted_result, erp_tool, id_arg, page_result,
                       record_ref, record_result, text_arg)

INVOICE_ID = id_arg("invoice")
PAYMENT_FIELDS = ("payment_method", "payment_reference")


def _ref(invoice):
    return record_ref("invoice", invoice.id, invoice.invoice_number)


def _detail(invoice, summary):
    return record_result(invoice_detail_payload(invoice), ref=_ref(invoice), summary=summary)


def _list(ctx, args):
    page = invoices.list_invoices(
        customer=args.get("customer_name", "").strip(), status=args.get("status", ""),
        date_from=args.get("date_from"), date_to=args.get("date_to"), page=args.get("page", 1))
    return page_result(page, invoice_list_payload, kind="invoice", noun="invoice",
                       label=lambda row: row["invoice_number"])


def _get(ctx, args):
    invoice = invoices.get_invoice(args["invoice_id"])
    return _detail(invoice, f"Invoice {invoice.invoice_number} ({invoice.status}).")


def _create(ctx, args):
    source, source_id = args["source"], args["source_id"]
    if source == "sales_order":
        invoice = invoices.create_invoice_from_sales_order(source_id,
                                                           args.get("delivery_note_id"))
    elif "delivery_note_id" in args:
        return ToolResult.error(
            "delivery_note_id is only allowed with the sales_order source; to invoice a "
            "delivery note use source delivery_note and its id as source_id.")
    elif source == "delivery_note":
        invoice = invoices.create_invoice_from_delivery_note(source_id)
    else:
        invoice = invoices.create_invoice_from_quote(source_id)
    return _detail(invoice, f"Created invoice {invoice.invoice_number} from "
                            f"{source.replace('_', ' ')} {source_id}.")


def _set_payment(ctx, args):
    if args["paid"]:
        given = {field: args[field] for field in PAYMENT_FIELDS if field in args}
        invoice = invoices.mark_invoice_paid(args["invoice_id"], **given)
    else:
        invoice = invoices.mark_invoice_unpaid(args["invoice_id"])
    return _detail(invoice, f"Invoice {invoice.invoice_number} is now {invoice.status}.")


def _revert(ctx, args):
    ref = _ref(invoices.get_invoice(args["invoice_id"]))
    invoices.revert_invoice(args["invoice_id"])
    return deleted_result(ref, f"Reverted invoice {ref.label}.")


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
        "from a delivery note, or directly from a quote. A quote, the sales order made from "
        "it and all delivery notes of either share one invoice: once any of them has been "
        "invoiced, creating another is refused, and the error gives the existing invoice "
        "id.",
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
        "Mark an invoice paid or unpaid. With paid=true the paid date is set to now, and "
        "payment_method and payment_reference are optional: an omitted one keeps its stored "
        "value (normally empty) and an empty string clears it. With paid=false the paid "
        "date, payment method and payment reference are all cleared, and any payment fields "
        "sent are ignored. Refused if the invoice is already in the requested state.",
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
        "Revert (delete) an invoice, even if paid. Irreversible.",
        risk=Risk.DESTRUCTIVE, uses=("invoices.get_invoice", "invoices.revert_invoice"),
        handler=_revert, properties={"invoice_id": INVOICE_ID}, required=("invoice_id",),
    ),
)
