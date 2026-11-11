"""Quote tools (SPEC 8.3).

Wire names (RENAMES, applied at every depth of the input, and back in error details):
``customer_id`` is ``customer``, ``company_id`` is ``company_profile``, ``tax_id`` is
``tax_profile``, ``product_id`` (inside items) is ``product``. Output keeps the payload's
own shape (``customer``, ``company``, ``tax_profile``, ``product``).
"""

from backend.payloads.quotes import quote_detail_payload, quote_list_payload
from backend.services import quotes

from agent.tools.base import Risk

from ._adapter import (DATE_ARG, PAGE_ARG, deleted_result, erp_tool, id_arg, page_result,
                       quote_label, quote_ref, record_result, text_arg, to_wire)

RENAMES = {"customer_id": "customer", "company_id": "company_profile",
           "tax_id": "tax_profile", "product_id": "product"}
QUOTE_ID = id_arg("quote")
MONEY = 'An amount with up to two decimals, as a string, e.g. "125.50".'
ITEM = {
    "type": "object",
    "properties": {
        "product_id": id_arg("product"),
        "quantity": {"type": "integer", "minimum": 1},
        "unit_price": text_arg(f"Selling price per unit. {MONEY}"),
        "cost_price": text_arg(f"Cost per unit; defaults to the product's cost. {MONEY}"),
    },
    "required": ["product_id", "quantity", "unit_price"],
    "additionalProperties": False,
}
# On update the cost is stated too: left out, an item would silently go back to the
# product's current cost.
UPDATE_ITEM = {**ITEM, "required": ["product_id", "quantity", "unit_price", "cost_price"]}
CONTENT = {
    "customer_id": id_arg("customer"),
    "company_id": id_arg("company profile that issues the quote (optional)"),
    "tax_id": id_arg("tax profile (optional; its rate is copied onto the quote)"),
    "items": {"type": "array", "minItems": 1, "items": ITEM},
}
# Update replaces the whole quote, so company and tax are always stated; null means none.
UPDATE_CONTENT = {
    "customer_id": id_arg("customer"),
    "company_id": {"anyOf": [{"type": "integer", "minimum": 1}, {"type": "null"}],
                   "description": "The id of the company profile that issues the quote, or "
                                  "null for none. Send the quote's current company to keep it."},
    "tax_id": {"anyOf": [{"type": "integer", "minimum": 1}, {"type": "null"}],
               "description": "The id of the tax profile, or null for none (tax rate 0). "
                              "Send the quote's current tax profile to keep it."},
    "items": {"type": "array", "minItems": 1, "items": UPDATE_ITEM},
}


def _saved(quote, verb):
    payload = quote_detail_payload(quote)
    label, customer = quote_label(quote.id), payload["customer"]["name"]
    return record_result(payload, ref=quote_ref(quote.id),
                         summary=f"{verb} {label} for {customer}, total {payload['total']}.")


def _list(ctx, args):
    page = quotes.list_quotes(customer=args.get("customer_name", "").strip(),
                              date_from=args.get("date_from"), date_to=args.get("date_to"),
                              page=args.get("page", 1))
    return page_result(page, quote_list_payload, kind="quote", noun="quote",
                       label=lambda row: quote_label(row["id"]))


def _get(ctx, args):
    payload = quote_detail_payload(quotes.get_quote(args["quote_id"]))
    return record_result(payload, ref=quote_ref(payload["id"]),
                         summary=f"{quote_label(payload['id'])} for {payload['customer']['name']}, "
                                 f"total {payload['total']}, status {payload['status']}.")


def _create(ctx, args):
    return _saved(quotes.create_quote(to_wire(args, RENAMES)), "Created")


def _update(ctx, args):
    data = to_wire(args, RENAMES, exclude=("quote_id",))
    return _saved(quotes.update_quote(args["quote_id"], data), "Updated")


def _set_status(ctx, args):
    quote = quotes.set_quote_status(args["quote_id"], args["status"])
    payload = quote_detail_payload(quote)
    return record_result(payload, ref=quote_ref(quote.id),
                         summary=f"{quote_label(quote.id)} is now {quote.status}.")


def _delete(ctx, args):
    quotes.delete_quote(args["quote_id"])
    ref = quote_ref(args["quote_id"])
    return deleted_result(ref, f"Deleted {ref.label}.")


TOOLS = (
    erp_tool(
        "quote_list",
        "List quotes, newest first, 10 per page, optionally filtered by customer name and "
        "quote date range. Returns a page envelope; each result has id, customer, "
        "quote_date, total and status.",
        risk=Risk.READ, uses=("quotes.list_quotes",), handler=_list,
        properties={"customer_name": text_arg("Text to look for in the customer's name."),
                    "date_from": DATE_ARG, "date_to": DATE_ARG, "page": PAGE_ARG},
        renames={"customer_name": "customer"},
    ),
    erp_tool(
        "quote_get",
        "Get one quote with its items, totals and profit. It lists the quote's sales order, "
        "if any, plus the delivery notes and invoices made directly from the quote. "
        "Delivery notes and the invoice made from the sales order are not listed here; use "
        "sales_order_get for those.",
        risk=Risk.READ, uses=("quotes.get_quote",), handler=_get,
        properties={"quote_id": QUOTE_ID}, required=("quote_id",),
    ),
    erp_tool(
        "quote_create",
        "Create a quote for a customer with one or more items. Look up the customer, "
        "products and tax profile ids first.",
        risk=Risk.WRITE, uses=("quotes.create_quote",), handler=_create,
        properties=CONTENT, required=("customer_id", "items"), renames=RENAMES,
    ),
    erp_tool(
        "quote_update",
        "Replace everything on a quote: customer, company, tax profile and items. Call "
        "quote_get first and send back every value you are not changing. Send every line "
        "with product_id, quantity, unit_price and cost_price; lines you leave out are "
        "deleted. company_id and tax_id are required; null means none. The tax rate is "
        "re-copied from the tax profile's current rate, so it can differ from the old rate "
        "if the profile changed. Refused once the quote has been converted.",
        risk=Risk.WRITE, uses=("quotes.update_quote",), handler=_update,
        properties={"quote_id": QUOTE_ID, **UPDATE_CONTENT},
        required=("quote_id", "customer_id", "company_id", "tax_id", "items"),
        renames=RENAMES,
    ),
    erp_tool(
        "quote_set_status",
        "Mark a quote accepted, or back to active.",
        risk=Risk.WRITE, uses=("quotes.set_quote_status",), handler=_set_status,
        properties={"quote_id": QUOTE_ID,
                    "status": {"type": "string", "enum": ["accepted", "active"]}},
        required=("quote_id", "status"),
    ),
    erp_tool(
        "quote_delete",
        "Delete a quote permanently. Refused once it has been converted to other documents.",
        risk=Risk.DESTRUCTIVE, uses=("quotes.delete_quote",), handler=_delete,
        properties={"quote_id": QUOTE_ID}, required=("quote_id",),
    ),
)
