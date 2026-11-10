from .common import company_brief, customer_brief, money, product_document_brief, rate, tax_brief


def _invoice_item_payload(item):
    return {
        "id": item.id,
        "product": product_document_brief(item.product),
        "unit_price": money(item.unit_price),
        "quantity": item.quantity,
        "total_price": money(item.total_price),
    }


def _sales_order_brief(order):
    if order is None:
        return None
    return {"id": order.id, "order_number": order.order_number}


def _delivery_note_brief(note):
    if note is None:
        return None
    return {"id": note.id, "delivery_number": note.delivery_number}


def invoice_list_payload(invoice):
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "sales_order": _sales_order_brief(invoice.sales_order),
        "quote": {"id": invoice.quote_id} if invoice.quote_id is not None else None,
        "customer": customer_brief(invoice.customer_profile),
        "status": invoice.status,
        "total": money(invoice.total()),
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
    }


def invoice_detail_payload(invoice):
    return {
        **invoice_list_payload(invoice),
        "delivery_note": _delivery_note_brief(invoice.delivery_note),
        "company": company_brief(invoice.company_profile),
        "tax_profile": tax_brief(invoice.tax_profile),
        "tax_rate": rate(invoice.tax_rate),
        "effective_tax_rate": rate(invoice.get_effective_tax_rate()),
        "effective_tax_rate_percentage": float(invoice.get_effective_tax_rate_percentage()),
        "tax_display_name": invoice.get_tax_display_name(),
        "paid_at": invoice.paid_at.isoformat() if invoice.paid_at else None,
        "payment_method": invoice.payment_method,
        "payment_reference": invoice.payment_reference,
        "items": [_invoice_item_payload(item) for item in invoice.items.all()],
        "subtotal": money(invoice.subtotal()),
        "tax_amount": money(invoice.tax_amount()),
    }
