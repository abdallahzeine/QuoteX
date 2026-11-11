"""Delivery note tools (SPEC 8.3). Contract stub: the declarations are final, the
handlers are not written yet. Follow ``taxes.py``.

Refs: ``record_ref("delivery_note", id, delivery_number)``. Payloads:
``payloads.delivery_notes.delivery_note_list_payload``, ``delivery_note_detail_payload``.
"""

from agent.tools.base import Risk

from ._adapter import DATE_ARG, PAGE_ARG, erp_tool, id_arg, text_arg

NOTE_ID = id_arg("delivery note")


def _list(ctx, args):
    """``delivery_notes.list_delivery_notes(customer=customer_name, status, date_from,
    date_to, page)``; ``page_result(..., kind="delivery_note", noun="delivery note",
    label=lambda row: row["delivery_number"])``."""
    raise NotImplementedError


def _get(ctx, args):
    """``delivery_notes.get_delivery_note(delivery_note_id)``."""
    raise NotImplementedError


def _create(ctx, args):
    """``source`` "sales_order": ``create_delivery_note_from_sales_order(source_id)``;
    "quote": ``create_delivery_note_from_quote(source_id)``; ``delivery_note_detail_payload``."""
    raise NotImplementedError


def _set_status(ctx, args):
    """"delivered": ``mark_delivered(delivery_note_id, received_by)`` (received_by
    defaults to ""); "pending": ``mark_undelivered(delivery_note_id)`` (received_by is
    ignored)."""
    raise NotImplementedError


def _revert(ctx, args):
    """``get_delivery_note`` for the label, then ``revert_delivery_note``;
    ``deleted_result``."""
    raise NotImplementedError


TOOLS = (
    erp_tool(
        "delivery_note_list",
        "List delivery notes, newest first, 10 per page, filtered by customer name, status "
        "and date range. Returns a page envelope.",
        risk=Risk.READ, uses=("delivery_notes.list_delivery_notes",), handler=_list,
        properties={"customer_name": text_arg("Text to look for in the customer's name."),
                    "status": {"type": "string", "enum": ["pending", "delivered"]},
                    "date_from": DATE_ARG, "date_to": DATE_ARG, "page": PAGE_ARG},
        renames={"customer_name": "customer"},
    ),
    erp_tool(
        "delivery_note_get",
        "Get one delivery note with its items.",
        risk=Risk.READ, uses=("delivery_notes.get_delivery_note",), handler=_get,
        properties={"delivery_note_id": NOTE_ID}, required=("delivery_note_id",),
    ),
    erp_tool(
        "delivery_note_create",
        "Create a delivery note from a sales order or directly from a quote.",
        risk=Risk.WRITE,
        uses=("delivery_notes.create_delivery_note_from_sales_order",
              "delivery_notes.create_delivery_note_from_quote"),
        handler=_create,
        properties={"source": {"type": "string", "enum": ["sales_order", "quote"]},
                    "source_id": id_arg("sales order or quote")},
        required=("source", "source_id"),
    ),
    erp_tool(
        "delivery_note_set_status",
        "Mark a delivery note delivered (optionally with who received it), or back to "
        "pending.",
        risk=Risk.WRITE,
        uses=("delivery_notes.mark_delivered", "delivery_notes.mark_undelivered"),
        handler=_set_status,
        properties={"delivery_note_id": NOTE_ID,
                    "status": {"type": "string", "enum": ["delivered", "pending"]},
                    "received_by": text_arg("Name of the person who received the goods.",
                                            max_length=100)},
        required=("delivery_note_id", "status"),
    ),
    erp_tool(
        "delivery_note_revert",
        "Revert a delivery note: deletes it and the invoices created from it. Irreversible.",
        risk=Risk.DESTRUCTIVE,
        uses=("delivery_notes.get_delivery_note", "delivery_notes.revert_delivery_note"),
        handler=_revert, properties={"delivery_note_id": NOTE_ID},
        required=("delivery_note_id",),
    ),
)
