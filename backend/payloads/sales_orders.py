from .common import company_brief, customer_brief, money, product_document_brief, rate, tax_brief


def sales_order_item_payload(item):
    return {
        "id": item.id,
        "product": product_document_brief(item.product),
        "unit_price": str(item.unit_price),
        "quantity": item.quantity,
        "total_price": str(item.total_price),
    }


def sales_order_list_payload(order):
    return {
        "id": order.id,
        "order_number": order.order_number,
        "quote": {"id": order.quote_id},
        "customer": customer_brief(order.customer_profile),
        "status": order.status,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "total": money(order.total()),
    }


def invoice_brief(order):
    invoice = getattr(order, "invoice", None)
    if invoice is None:
        return None
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "status": invoice.status,
    }


def sales_order_detail_payload(order):
    return {
        "id": order.id,
        "order_number": order.order_number,
        "quote": {
            "id": order.quote_id,
            "quote_date": order.quote.quote_date.isoformat() if order.quote.quote_date else None,
        },
        "customer": customer_brief(order.customer_profile),
        "company": company_brief(order.company_profile),
        "tax_profile": tax_brief(order.tax_profile),
        "tax_rate": rate(order.tax_rate),
        "effective_tax_rate": rate(order.get_effective_tax_rate()),
        "effective_tax_rate_percentage": float(order.get_effective_tax_rate_percentage()),
        "tax_display_name": order.get_tax_display_name(),
        "status": order.status,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "items": [sales_order_item_payload(item) for item in order.items.all()],
        "delivery_notes": [
            {"id": note.id, "delivery_number": note.delivery_number, "status": note.status}
            for note in order.delivery_notes.all()
        ],
        "invoice": invoice_brief(order),
        "subtotal": money(order.subtotal()),
        "tax_amount": money(order.tax_amount()),
        "total": money(order.total()),
    }
