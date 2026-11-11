"""Delivery note tools (SPEC 8.3).

Refs: ``record_ref("delivery_note", id, delivery_number)``.
"""

from backend.payloads.delivery_notes import (delivery_note_detail_payload,
                                             delivery_note_list_payload)
from backend.services import delivery_notes

from agent.tools.base import Risk

from ._adapter import (DATE_ARG, PAGE_ARG, deleted_result, erp_tool, id_arg, page_result,
                       record_ref, record_result, text_arg)

NOTE_ID = id_arg("delivery note")


def _ref(note):
    return record_ref("delivery_note", note.id, note.delivery_number)


def _detail(note, summary):
    return record_result(delivery_note_detail_payload(note), ref=_ref(note), summary=summary)


def _list(ctx, args):
    page = delivery_notes.list_delivery_notes(
        customer=args.get("customer_name", "").strip(), status=args.get("status", ""),
        date_from=args.get("date_from"), date_to=args.get("date_to"), page=args.get("page", 1))
    return page_result(page, delivery_note_list_payload, kind="delivery_note",
                       noun="delivery note", label=lambda row: row["delivery_number"])


def _get(ctx, args):
    note = delivery_notes.get_delivery_note(args["delivery_note_id"])
    return _detail(note, f"Delivery note {note.delivery_number} ({note.status}).")


def _create(ctx, args):
    create = (delivery_notes.create_delivery_note_from_sales_order
              if args["source"] == "sales_order"
              else delivery_notes.create_delivery_note_from_quote)
    note = create(args["source_id"])
    return _detail(note, f"Created delivery note {note.delivery_number} from "
                         f"{args['source'].replace('_', ' ')} {args['source_id']}.")


def _set_status(ctx, args):
    if args["status"] == "delivered":
        note = delivery_notes.mark_delivered(args["delivery_note_id"],
                                             args.get("received_by", ""))
    else:
        note = delivery_notes.mark_undelivered(args["delivery_note_id"])
    return _detail(note, f"Delivery note {note.delivery_number} is now {note.status}.")


def _revert(ctx, args):
    ref = _ref(delivery_notes.get_delivery_note(args["delivery_note_id"]))
    delivery_notes.revert_delivery_note(args["delivery_note_id"])
    return deleted_result(ref, f"Reverted delivery note {ref.label}.")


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
        "Revert a delivery note: deletes it and every invoice linked to it, paid or not. "
        "Those are the invoices made from this delivery note, or from its sales order for "
        "this delivery note. An invoice made from the sales order that names no delivery "
        "note is kept. Irreversible.",
        risk=Risk.DESTRUCTIVE,
        uses=("delivery_notes.get_delivery_note", "delivery_notes.revert_delivery_note"),
        handler=_revert, properties={"delivery_note_id": NOTE_ID},
        required=("delivery_note_id",),
    ),
)
