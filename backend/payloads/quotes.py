from .common import company_brief, customer_brief, money, product_brief, rate, tax_brief


def quote_item_payload(item):
    return {
        "id": item.id,
        "product": product_brief(item.product),
        "unit_price": str(item.unit_price),
        "cost_price": str(item.cost_price),
        "quantity": item.quantity,
        "total_price": str(item.total_price),
        "item_cost_total": money(item.item_cost_total),
        "item_profit": money(item.item_profit),
        "item_profit_margin": float(item.item_profit_margin),
    }


def quote_list_payload(quote):
    return {
        "id": quote.id,
        "customer": customer_brief(quote.customer_profile),
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "created_at": quote.created_at.isoformat() if quote.created_at else None,
        "total": money(quote.total()),
        "status": quote.status,
    }


def sales_order_brief(quote):
    sales_order = getattr(quote, "sales_order", None)
    if sales_order is None:
        return None
    return {"id": sales_order.id, "order_number": sales_order.order_number}


def quote_delivery_note_brief(note):
    return {"id": note.id, "delivery_number": note.delivery_number, "status": note.status}


def quote_invoice_brief(invoice):
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "status": invoice.status,
    }


def quote_detail_payload(quote):
    return {
        "id": quote.id,
        "customer": customer_brief(quote.customer_profile),
        "company": company_brief(quote.company_profile),
        "tax_profile": tax_brief(quote.tax_profile),
        "status": quote.status,
        "sales_order": sales_order_brief(quote),
        "delivery_notes": [quote_delivery_note_brief(note) for note in quote.delivery_notes.all()],
        "invoices": [quote_invoice_brief(invoice) for invoice in quote.invoices.all()],
        "tax_rate": rate(quote.tax_rate),
        "effective_tax_rate": rate(quote.get_effective_tax_rate()),
        "effective_tax_rate_percentage": float(quote.get_effective_tax_rate_percentage()),
        "tax_display_name": quote.get_tax_display_name(),
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "created_at": quote.created_at.isoformat() if quote.created_at else None,
        "items": [quote_item_payload(item) for item in quote.items.all()],
        "subtotal": money(quote.subtotal()),
        "tax_amount": money(quote.tax_amount()),
        "total": money(quote.total()),
        "total_cost": money(quote.total_cost()),
        "total_profit": money(quote.total_profit()),
        "profit_margin_percentage": float(quote.profit_margin_percentage()),
    }


def quote_form_options_payload(options):
    return {
        "customers": [customer_brief(customer) for customer in options.customers],
        "companies": [
            {"id": company.id, "name": company.name, "city": company.city or ""}
            for company in options.companies
        ],
        "tax_profiles": [
            {
                "id": tax.id,
                "name": tax.name,
                "rate": rate(tax.rate),
                "percentage": float(tax.get_percentage()),
            }
            for tax in options.tax_profiles
        ],
        "manufacturers": options.manufacturers,
    }
