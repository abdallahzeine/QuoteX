from .common import customer_brief, money


def _date(value):
    return value.isoformat() if value is not None else None


def customer_action_payload(action):
    return {
        "id": action.id,
        "title": action.title,
        "note": action.note or "",
        "done": action.done,
        "due_date": _date(action.due_date),
        "created_at": _date(action.created_at),
        "updated_at": _date(action.updated_at),
    }


def _profile_stats_payload(stats):
    return {
        **stats,
        "quotes": {**stats["quotes"], "total": money(stats["quotes"]["total"])},
        "sales_orders": {**stats["sales_orders"], "total": money(stats["sales_orders"]["total"])},
        "invoices": {
            **stats["invoices"],
            "total": money(stats["invoices"]["total"]),
            "outstanding": money(stats["invoices"]["outstanding"]),
        },
        "outstanding_balance": money(stats["outstanding_balance"]),
        "first_activity": _date(stats["first_activity"]),
        "last_activity": _date(stats["last_activity"]),
    }


def _document_payload(document, number, date):
    return {"id": document.id, "number": number, "date": _date(date), "status": document.status}


def _documents_payload(documents):
    return {
        "quotes": [
            {
                **_document_payload(quote, None, quote.quote_date or quote.created_at),
                "total": money(quote.total()),
            }
            for quote in documents["quotes"]
        ],
        "sales_orders": [
            {
                **_document_payload(order, order.order_number, order.created_at),
                "total": money(order.total()),
            }
            for order in documents["sales_orders"]
        ],
        "delivery_notes": [
            _document_payload(note, note.delivery_number, note.created_at)
            for note in documents["delivery_notes"]
        ],
        "invoices": [
            {
                **_document_payload(invoice, invoice.invoice_number, invoice.created_at),
                "total": money(invoice.total()),
                "paid_at": _date(invoice.paid_at),
            }
            for invoice in documents["invoices"]
        ],
    }


def customer_profile_payload(profile):
    return {
        "customer": customer_brief(profile.customer),
        "stats": _profile_stats_payload(profile.stats),
        "documents": _documents_payload(profile.documents),
        "actions": [customer_action_payload(action) for action in profile.actions],
    }
