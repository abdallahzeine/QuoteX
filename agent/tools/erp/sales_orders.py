"""Sales order tools (SPEC 8.3). Contract stub: the declarations are final, the handlers
are not written yet. Follow ``taxes.py``.

Refs: ``record_ref("sales_order", id, order_number)``. Payloads:
``payloads.sales_orders.sales_order_list_payload``, ``sales_order_detail_payload``; the
revert returns the quote (``payloads.quotes.quote_detail_payload``, ref to the quote).
"""

from agent.tools.base import Risk

from ._adapter import DATE_ARG, PAGE_ARG, erp_tool, id_arg, text_arg

ORDER_ID = id_arg("sales order")


def _list(ctx, args):
    """``sales_orders.list_sales_orders(customer=customer_name, status, date_from, date_to,
    page)``; ``page_result(..., kind="sales_order", noun="sales order",
    label=lambda row: row["order_number"])``."""
    raise NotImplementedError


def _get(ctx, args):
    """``sales_orders.get_sales_order(sales_order_id)``; ``sales_order_detail_payload``."""
    raise NotImplementedError


def _create(ctx, args):
    """``sales_orders.create_sales_order_from_quote(quote_id)``; ``sales_order_detail_payload``.
    An already converted quote is a RuleViolation whose details carry ``sales_order``."""
    raise NotImplementedError


def _set_status(ctx, args):
    """``sales_orders.set_sales_order_status(sales_order_id, status)``."""
    raise NotImplementedError


def _revert(ctx, args):
    """``sales_orders.get_sales_order`` for the label, then
    ``sales_orders.revert_sales_order``; content ``{"reverted": {kind, id, label},
    "quote": quote_detail_payload(quote)}``, refs to the order (no url) and the quote."""
    raise NotImplementedError


TOOLS = (
    erp_tool(
        "sales_order_list",
        "List sales orders, newest first, 10 per page, filtered by customer name, status "
        "and creation date range. Returns a page envelope.",
        risk=Risk.READ, uses=("sales_orders.list_sales_orders",), handler=_list,
        properties={"customer_name": text_arg("Text to look for in the customer's name."),
                    "status": {"type": "string", "enum": ["confirmed", "fulfilled"]},
                    "date_from": DATE_ARG, "date_to": DATE_ARG, "page": PAGE_ARG},
        renames={"customer_name": "customer"},
    ),
    erp_tool(
        "sales_order_get",
        "Get one sales order with items, totals, delivery notes and invoice.",
        risk=Risk.READ, uses=("sales_orders.get_sales_order",), handler=_get,
        properties={"sales_order_id": ORDER_ID}, required=("sales_order_id",),
    ),
    erp_tool(
        "sales_order_create",
        "Convert a quote into a sales order. The order copies and locks the quote's prices, "
        "tax rate and items. A quote can be converted once.",
        risk=Risk.WRITE, uses=("sales_orders.create_sales_order_from_quote",),
        handler=_create, properties={"quote_id": id_arg("quote")}, required=("quote_id",),
    ),
    erp_tool(
        "sales_order_set_status",
        "Mark a sales order fulfilled, or back to confirmed.",
        risk=Risk.WRITE, uses=("sales_orders.set_sales_order_status",), handler=_set_status,
        properties={"sales_order_id": ORDER_ID,
                    "status": {"type": "string", "enum": ["fulfilled", "confirmed"]}},
        required=("sales_order_id", "status"),
    ),
    erp_tool(
        "sales_order_revert",
        "Revert a sales order: deletes it together with its delivery notes and invoices, "
        "and unlocks the quote. Irreversible.",
        risk=Risk.DESTRUCTIVE,
        uses=("sales_orders.get_sales_order", "sales_orders.revert_sales_order"),
        handler=_revert, properties={"sales_order_id": ORDER_ID},
        required=("sales_order_id",),
    ),
)
