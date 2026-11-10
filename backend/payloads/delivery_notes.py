from .common import company_brief, customer_brief, product_document_brief, sales_order_ref


def _delivery_note_item_payload(item):
    return {
        "id": item.id,
        "product": product_document_brief(item.product),
        "quantity": item.quantity,
    }


def delivery_note_list_payload(note):
    source = note.sales_order or note.quote
    return {
        "id": note.id,
        "delivery_number": note.delivery_number,
        "sales_order": sales_order_ref(note.sales_order),
        "quote": {"id": note.quote_id} if note.quote_id is not None else None,
        "customer": customer_brief(source.customer_profile),
        "status": note.status,
        "delivery_date": note.delivery_date.isoformat() if note.delivery_date else None,
        "created_at": note.created_at.isoformat() if note.created_at else None,
    }


def delivery_note_detail_payload(note):
    source = note.sales_order or note.quote
    return {
        **delivery_note_list_payload(note),
        "company": company_brief(source.company_profile),
        "received_by": note.received_by,
        "items": [_delivery_note_item_payload(item) for item in note.items.all()],
        "invoices": [
            {
                "id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "status": invoice.status,
            }
            for invoice in note.invoices.all()
        ],
    }
