"""Sales order tools (SPEC 8.3).

Refs: ``record_ref("sales_order", id, order_number)``; the revert returns the quote.
"""

from backend.payloads.quotes import quote_detail_payload
from backend.payloads.sales_orders import sales_order_detail_payload, sales_order_list_payload
from backend.services import sales_orders

from agent.tools.base import ObjectRef, Risk, ToolResult

from ._adapter import (DATE_ARG, PAGE_ARG, erp_tool, id_arg, page_result, record_ref,
                       record_result, text_arg, to_tool_names)

ORDER_ID = id_arg("sales order")


def _ref(order):
    return record_ref("sales_order", order.id, order.order_number)


def _detail(order, summary):
    return record_result(sales_order_detail_payload(order), ref=_ref(order), summary=summary)


def _list(ctx, args):
    page = sales_orders.list_sales_orders(
        customer=args.get("customer_name", "").strip(), status=args.get("status", ""),
        date_from=args.get("date_from"), date_to=args.get("date_to"), page=args.get("page", 1))
    return page_result(page, sales_order_list_payload, kind="sales_order", noun="sales order",
                       label=lambda row: row["order_number"])


def _get(ctx, args):
    order = sales_orders.get_sales_order(args["sales_order_id"])
    return _detail(order, f"Sales order {order.order_number} ({order.status}).")


def _create(ctx, args):
    order = sales_orders.create_sales_order_from_quote(args["quote_id"])
    return _detail(order, f"Created sales order {order.order_number} from quote "
                          f"#{order.quote_id}.")


def _set_status(ctx, args):
    order = sales_orders.set_sales_order_status(args["sales_order_id"], args["status"])
    return _detail(order, f"Sales order {order.order_number} is now {order.status}.")


def _revert(ctx, args):
    order = sales_orders.get_sales_order(args["sales_order_id"])
    quote = sales_orders.revert_sales_order(order.id)
    # The order no longer exists, so its ref has no url.
    order_ref = ObjectRef("sales_order", order.id, order.order_number, "")
    quote_ref = record_ref("quote", quote.id, f"Quote #{quote.id}")
    content = {"reverted": {"kind": "sales_order", "id": order.id, "label": order.order_number},
               "quote": to_tool_names(quote_detail_payload(quote))}
    return ToolResult(content=content, refs=(order_ref, quote_ref),
                      summary=f"Reverted sales order {order.order_number}; quote "
                              f"#{quote.id} can be edited again.")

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
