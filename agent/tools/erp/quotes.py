"""Quote tools (SPEC 8.3). Contract stub: the declarations are final, the handlers are
not written yet. Follow ``taxes.py``.

Wire names (RENAMES, applied at every depth, and back in error details):
``customer_id`` is ``customer``, ``company_id`` is ``company_profile``, ``tax_id`` is
``tax_profile``, ``product_id`` (inside items) is ``product``; the list filter
``customer_name`` is the ``customer`` keyword of ``list_quotes``.
Refs: ``record_ref("quote", id, f"Quote #{id}")``. Payloads:
``payloads.quotes.quote_list_payload``, ``quote_detail_payload``.
"""

from agent.tools.base import Risk

from ._adapter import DATE_ARG, PAGE_ARG, erp_tool, id_arg, text_arg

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
CONTENT = {
    "customer_id": id_arg("customer"),
    "company_id": id_arg("company profile that issues the quote (optional)"),
    "tax_id": id_arg("tax profile (optional; its rate is copied onto the quote)"),
    "items": {"type": "array", "minItems": 1, "items": ITEM},
}


def _list(ctx, args):
    """``quotes.list_quotes(customer=customer_name, date_from, date_to, page)``;
    ``page_result(page, quote_list_payload, kind="quote", noun="quote",
    label=lambda row: f"Quote #{row['id']}")``."""
    raise NotImplementedError


def _get(ctx, args):
    """``quotes.get_quote(quote_id)``; ``quote_detail_payload``."""
    raise NotImplementedError


def _create(ctx, args):
    """``quotes.create_quote(to_wire(args, RENAMES))``; ``quote_detail_payload``; summary
    names the customer and the total."""
    raise NotImplementedError


def _update(ctx, args):
    """``quotes.update_quote(quote_id, to_wire(args, RENAMES, exclude=("quote_id",)))``:
    replaces the whole quote, items included. Refused once converted."""
    raise NotImplementedError


def _set_status(ctx, args):
    """``quotes.set_quote_status(quote_id, status)``; ``quote_detail_payload``."""
    raise NotImplementedError


def _delete(ctx, args):
    """``quotes.delete_quote(quote_id)``; ``deleted_result(record_ref("quote", id,
    f"Quote #{id}"), ...)``. Refused once converted."""
    raise NotImplementedError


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
        "Get one quote with its items, totals and the documents created from it.",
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
        "Replace a quote's customer, company, tax profile and items. Send the complete "
        "quote: items not sent are removed. Refused once the quote has been converted.",
        risk=Risk.WRITE, uses=("quotes.update_quote",), handler=_update,
        properties={"quote_id": QUOTE_ID, **CONTENT},
        required=("quote_id", "customer_id", "items"), renames=RENAMES,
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
